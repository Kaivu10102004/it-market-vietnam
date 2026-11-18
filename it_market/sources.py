import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import partial
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit

from . import gemini, vietjobs
from .crawler import REQUEST_INTERVAL, crawl, normalize_job, request_json
from .extract import extract_role, fold, normalize_skills, parse_listed_salary
from .jd import extract_description


GREENHOUSE_BASE = "https://boards-api.greenhouse.io/v1/boards"
LEVER_BASE = "https://api.lever.co/v0/postings"
SMARTRECRUITERS_BASE = "https://api.smartrecruiters.com/v1/companies"
VIETNAM_TIME = timezone(timedelta(hours=7))
CITY_TERMS = {
    "hcm": ("ho chi minh", "saigon", "hcmc"), "hanoi": ("ha noi", "hanoi"), "da-nang": ("da nang",),
    "hai-phong": ("hai phong",), "binh-duong": ("binh duong",), "bac-ninh": ("bac ninh",),
    "remote": ("remote",), "remote-vn": ("remote",), "remote-global": ("worldwide", "remote global"),
}
VIETNAM_LOCATIONS = re.compile(r"\b(?:viet\s?nam|ho chi minh|hcmc|sai gon|saigon|ha noi|hanoi|da nang|"
                               r"hai phong|binh duong|bac ninh|dong nai|can tho|hue)\b")


@dataclass(frozen=True)
class Options:
    pages: int = 3
    query: str = ""
    city: str | None = None
    days: int | None = None
    target: int | None = None

    def __post_init__(self):
        if type(self.pages) is not int or self.pages < 1:
            raise ValueError("Số trang phải là số nguyên lớn hơn hoặc bằng 1.")
        if not isinstance(self.query, str) or len(self.query) > 200:
            raise ValueError("Từ khóa chỉ nhận tối đa 200 ký tự.")
        if self.city is not None and (not isinstance(self.city, str) or self.city not in CITY_TERMS):
            raise ValueError("Địa điểm không hợp lệ.")
        if self.days is not None and (type(self.days) is not int or not 1 <= self.days <= 90):
            raise ValueError("Số ngày phải nằm trong khoảng 1–90.")
        if self.target is not None and (type(self.target) is not int or self.target < 1):
            raise ValueError("Mục tiêu số tin phải là số nguyên lớn hơn hoặc bằng 1.")


@dataclass(frozen=True)
class Source:
    label: str
    description: str
    collect: Callable | None
    feed_env: str | None = None
    posting_domain: str | None = None
    link_file: Path | None = None
    historical: bool = False

    @property
    def collector(self):
        if self.collect:
            return self.collect
        if self.feed_env and os.environ.get(self.feed_env, "").strip():
            return partial(collect_feed, self)
        if self.link_file and self.link_file.is_file() and gemini.configured():
            return partial(collect_gemini, self)
        return None

    @property
    def available(self):
        return self.collector is not None

    @property
    def configuration(self):
        return f"{self.feed_env} hoặc Gemini + {self.link_file}" if self.link_file else self.feed_env


def now():
    return datetime.now(timezone.utc)


def iso_date(value):
    try:
        date_time = datetime.fromisoformat((value or "").replace("Z", "+00:00"))
        return date_time.astimezone(VIETNAM_TIME).date() if date_time.tzinfo else date_time.date()
    except (ValueError, AttributeError):
        return None


def matches_query(query, *fields):
    haystack = fold(" ".join(str(field or "") for field in fields))
    return all(word in haystack for word in fold(query).split())


def matches_location(city, location):
    return not city or any(term in fold(str(location or "")) for term in CITY_TERMS[city])


def matches_date(days, posted_at, collected):
    if days is None:
        return True
    today = collected.astimezone(VIETNAM_TIME).date()
    posted = iso_date(posted_at)
    return posted is not None and today - timedelta(days=days - 1) <= posted <= today


def web_url(value, domain=None):
    if not isinstance(value, str):
        return False
    try:
        parts = urlsplit(value)
        hostname = parts.hostname or ""
        return (
            parts.scheme == "https" and bool(hostname) and not (parts.username or parts.password)
            and (not domain or hostname == domain or hostname.endswith(f".{domain}"))
        )
    except ValueError:
        return False


def collect_techjobs(options, on_page, on_job, check, count, history):
    # The existing CLI keeps its strict page limit. In a multi-source run this limit is per provider.
    has_key = bool(os.environ.get("TECHJOBS_API_KEY", "").strip())
    pages = options.pages if has_key else min(options.pages, 3)
    if pages < options.pages:
        on_page(0, None, "TechJobs.vn giới hạn truy vấn khách ở 3 trang.")
    _, scanned, total = crawl(pages=pages, query=options.query, city=options.city, days=options.days,
                              on_page=on_page, on_job=on_job, check=check, on_count=count)
    if scanned >= total or scanned < pages * (50 if has_key else 10):
        return "Đã hết kết quả truy vấn"
    if not has_key and pages == 3:
        return "Đã đến giới hạn 3 trang của chế độ khách"
    return f"Đã đến giới hạn {pages} trang"


def collect_greenhouse(company, slug, options, on_page, on_job, check, count, history):
    check()
    payload = request_json(f"{GREENHOUSE_BASE}/{slug}/jobs?content=true", None)
    rows = payload.get("jobs")
    if not isinstance(rows, list):
        raise ValueError("Greenhouse không trả danh sách jobs.")
    collected = now()
    locations = [(item, item.get("location", {}).get("name", "")) for item in rows]
    vietnam = [(item, location) for item, location in locations if re.search(r"\bviet\s?nam\b", fold(location))]
    count("filtered", len(rows) - len(vietnam))
    vietnam.sort(key=lambda entry: iso_date(entry[0].get("first_published")) or datetime.min.date(), reverse=True)
    batch = []
    for item, location in vietnam:
        check()
        title = item.get("title") or ""
        published = item.get("first_published")
        role = extract_role(title)
        if not web_url(item.get("absolute_url")) or not item.get("id") or not title:
            count("unreadable")
            continue
        if not role or not matches_location(options.city, location) or not matches_date(options.days, published, collected):
            count("filtered")
            continue
        detail = extract_description(item.get("content"))
        if matches_query(options.query, title, company, role, " ".join(detail["key_skills"])):
            batch.append((item, location, published, role, detail))
        else:
            count("filtered")
    for start in range(0, min(len(batch), options.pages * 10), 10):
        check()
        page = batch[start:start + 10]
        on_page(start + len(page), len(batch), f"Đã đọc nhóm {start // 10 + 1} ({len(page)} tin)")
        for item, location, published, role, detail in page:
            check()
            listing = {"id": item["id"], "title": item["title"], "url": item["absolute_url"],
                       "company": company, "location": location, "posted_at": published}
            on_job(normalize_job(listing, detail, role, collected.isoformat(), company))
    if len(batch) > options.pages * 10:
        return f"Đã đến giới hạn {options.pages * 10} tin phù hợp"
    return f"Đã đọc hết danh sách tuyển dụng {company}"


def collect_lever(company, slug, options, on_page, on_job, check, count, history):
    if options.days is not None:
        return "Bỏ qua Lever vì API không có ngày đăng"
    collected = now().isoformat()
    size = 25
    for page in range(options.pages):
        check()
        if page:
            time.sleep(REQUEST_INTERVAL)
        query = urlencode({"mode": "json", "skip": page * size, "limit": size})
        items = request_json(f"{LEVER_BASE}/{slug}?{query}", None)
        if not isinstance(items, list):
            raise ValueError("Lever không trả danh sách tin.")
        on_page(page * size + len(items), None, f"Đã đọc trang {page + 1} từ Lever ({len(items)} tin)")
        for item in items:
            check()
            title = item.get("text")
            job_id = item.get("id")
            url = item.get("hostedUrl")
            if not isinstance(title, str) or not title.strip() or not job_id or not web_url(url, "lever.co"):
                count("unreadable")
                continue
            categories = item.get("categories") or {}
            primary = categories.get("location") or ""
            locations = {primary: None}
            locations.update(dict.fromkeys(categories.get("allLocations") or []))
            vietnam = [location for location in locations if VIETNAM_LOCATIONS.search(fold(location))]
            if (item.get("country") or "").casefold() == "vn" and primary and primary not in vietnam:
                vietnam.insert(0, primary)
            workplace = item.get("workplaceType")
            if workplace == "unspecified":
                workplace = None
            role = extract_role(title)
            location = " / ".join(vietnam)
            if not role or not vietnam or not matches_location(options.city, f"{location} {workplace or ''}"):
                count("filtered")
                continue
            sections = [item.get("descriptionBody") or item.get("description") or item.get("descriptionPlain") or ""]
            sections.extend(section.get("content") or "" for section in item.get("lists") or [])
            detail = extract_description("\n".join(sections))
            if not matches_query(options.query, title, company, role, " ".join(detail["key_skills"])):
                count("filtered")
                continue
            detail.update(workplace_type=workplace, employment_type=categories.get("commitment"))
            salary = item.get("salaryRange")
            if isinstance(salary, dict) and isinstance(salary.get("currency"), str):
                amounts = {name: salary[name] for name in ("min", "max")
                           if type(salary.get(name)) in (int, float) and 0 < salary[name] < float("inf")}
                if amounts:
                    period = {"per-year-salary": "year", "per-month-salary": "month",
                              "per-hour-wage": "hour"}.get(salary.get("interval"))
                    detail["salary"] = dict(amounts, currency=salary["currency"].upper(), period=period)
            listing = {"id": job_id, "title": title.strip(), "url": url,
                       "company": company, "location": location}
            on_job(normalize_job(listing, detail, role, collected, company))
        if len(items) < size:
            return f"Đã hết kết quả tuyển dụng {company} trên Lever"
    return f"Đã đến giới hạn {options.pages} trang"


def collect_smartrecruiters(company, company_slug, page_size, options, on_page, on_job, check, count, history):
    company_url = f"{SMARTRECRUITERS_BASE}/{company_slug}/postings"
    collected = now()
    retrieved = 0
    seen = set()
    for page in range(options.pages):
        check()
        if page:
            time.sleep(REQUEST_INTERVAL)
        params = {"country": "vn", "offset": page * page_size, "limit": page_size, "q": options.query}
        result = request_json(f"{company_url}?{urlencode(params)}", None)
        items, total = result.get("content"), result.get("totalFound")
        if not isinstance(items, list) or not isinstance(total, int):
            raise ValueError("SmartRecruiters không trả danh sách content hoặc totalFound.")
        retrieved += len(items)
        on_page(retrieved, total, f"Đã đọc trang {page + 1} ({len(items)} tin)")
        for item in items:
            check()
            title = item.get("name") or ""
            role = extract_role(title)
            location = item.get("location") or {}
            city = location.get("city")
            workplace = "remote" if location.get("remote") else "hybrid" if location.get("hybrid") else None
            published = item.get("releasedDate")
            job_id = item.get("id")
            if not job_id or not title:
                count("unreadable")
                continue
            if job_id in seen:
                count("duplicate")
                continue
            seen.add(job_id)
            if (location.get("country", "").lower() != "vn" or not role
                    or not matches_location(options.city, f"{city or ''} {workplace or ''}")
                    or not matches_date(options.days, published, collected)):
                count("filtered")
                continue
            time.sleep(REQUEST_INTERVAL)
            encoded_id = quote(str(job_id), safe="")
            try:
                posting = request_json(f"{company_url}/{encoded_id}", None)
            except HTTPError as error:
                count("unreadable")
                if error.code == 404:
                    continue
                raise
            except (OSError, ValueError):
                count("unreadable")
                raise
            sections = (posting.get("jobAd") or {}).get("sections") or {}
            text = "\n".join((sections.get(name) or {}).get("text", "") or ""
                             for name in ("qualifications", "jobDescription", "additionalInformation"))
            detail = extract_description(text)
            detail.update(seniority=(item.get("experienceLevel") or {}).get("label"),
                          employment_type=(item.get("typeOfEmployment") or {}).get("label"), workplace_type=workplace)
            link = posting.get("jobAdUrl") or posting.get("postingUrl")
            if not web_url(link):
                link = f"https://jobs.smartrecruiters.com/{company_slug}/{encoded_id}"
            listing = {"id": job_id, "title": title, "url": link, "company": company, "city": city,
                       "location": location.get("fullLocation") or city, "posted_at": published}
            on_job(normalize_job(listing, detail, role, collected.isoformat(), company))
        if len(items) < page_size or retrieved >= total:
            return f"Đã hết kết quả tuyển dụng {company} tại Việt Nam"
    return f"Đã đến giới hạn {options.pages} trang"


def collect_feed(source, options, on_page, on_job, check, count, history):
    check()
    url = os.environ.get(source.feed_env, "").strip()
    if not web_url(url):
        raise ValueError(f"{source.feed_env} cần một địa chỉ HTTPS hợp lệ.")
    token = os.environ.get(source.feed_env.removesuffix("_URL") + "_TOKEN", "").strip()
    try:
        payload = request_json(url, token)
    except (OSError, ValueError) as error:
        # An endpoint may carry a signed query string. Keep it out of the progress log.
        status = f" (HTTP {error.code})" if isinstance(error, HTTPError) else ""
        raise ValueError(f"Không đọc được feed {source.label}{status}.") from None
    if isinstance(payload, dict) and isinstance(payload.get("jobs"), list):
        return collect_feed_jobs(source, payload["jobs"], options, on_page, on_job, check, count)
    if isinstance(payload, dict) and isinstance(payload.get("urls"), list):
        postings, invalid, duplicates = gemini.parse_postings(payload["urls"], source.posting_domain)
        return read_gemini_postings(source, postings, invalid, duplicates, options,
                                    on_page, on_job, check, count, history)
    raise ValueError('Feed cần JSON dạng {"jobs": [...]} hoặc {"urls": [...]}.')


def collect_feed_jobs(source, items, options, on_page, on_job, check, count):
    collected = now()
    selected = []
    for item in items:
        check()
        if (not isinstance(item, dict) or not item.get("id")
                or not web_url(item.get("url"), source.posting_domain)
                or not isinstance(item.get("title"), str) or not item["title"].strip()):
            count("unreadable")
            continue
        role = extract_role(item["title"])
        skills = normalize_skills(item.get("skills"))
        if role and matches_location(options.city, item.get("location")) and matches_query(
            options.query, item["title"], item.get("company"), " ".join(skills)
        ) and matches_date(options.days, item.get("posted_at"), collected):
            selected.append((dict(item, skills=skills), role))
        else:
            count("filtered")
    limit = options.pages * 10
    on_page(len(items), len(items), f"Feed trả {len(items)} tin · {len(selected)} tin khớp bộ lọc")
    for item, role in selected[:limit]:
        check()
        on_job(normalize_job(item, item, role, collected.isoformat(), source.label))
    if len(selected) > limit:
        return f"Đã đến giới hạn {limit} tin phù hợp"
    return "Đã đọc hết tin trong feed"


def collect_gemini(source, options, on_page, on_job, check, count, history):
    check()
    postings, invalid, duplicates = gemini.read_postings(source.link_file, source.posting_domain)
    return read_gemini_postings(source, postings, invalid, duplicates, options,
                                on_page, on_job, check, count, history)


def normalize_gemini_job(source, job_id, url, result, collected):
    title = result["title"].strip()
    role = extract_role(title)
    skills = normalize_skills(result.get("skills"))
    posted_at = result.get("posted_at")
    date = iso_date(posted_at) if isinstance(posted_at, str) else None
    if date is None or date > collected.astimezone(VIETNAM_TIME).date():
        posted_at = None
    listing = {"id": job_id, "url": url, "title": title, "skills": skills, "posted_at": posted_at}
    for field in ("company", "location"):
        value = result.get(field)
        listing[field] = value.strip() if isinstance(value, str) else None
    experience = result.get("experience_raw")
    detail = {"years_of_experience": experience if isinstance(experience, str) else None,
              "salary": parse_listed_salary(result.get("salary_raw"))}
    return normalize_job(listing, detail, role, collected.isoformat(), source.label)


def save_gemini_job(options, row, collected, on_job, count):
    if (not row["role"] or not matches_location(options.city, row["location"])
            or not matches_query(options.query, row["title"], row["company"], " ".join(row["skills"]))
            or not matches_date(options.days, row["posted_at"], collected)):
        count("filtered")
        return
    on_job(row)


def read_gemini_postings(source, postings, invalid, duplicates, options, on_page, on_job, check, count, history):
    count("unreadable", invalid)
    count("duplicate", duplicates)
    if not postings:
        raise ValueError(f"Danh sách không có URL HTTPS chi tiết hợp lệ của {source.posting_domain}.")

    source_id = source.posting_domain
    total = len(postings)
    collected = now()
    pending = []
    cached = 0
    for job_id, url in postings.items():
        check()
        checked_at, result, fresh = history.gemini_check(source_id, job_id, url)
        if not fresh:
            # Unseen URLs are first. Of the URLs to refresh, recheck the oldest first.
            pending.append((checked_at or 0, job_id, url))
            continue
        cached += 1
        if result is None:
            count("unreadable")
        else:
            save_gemini_job(options, result, collected, on_job, count)
    on_page(cached, total, f"{total} URL hợp lệ · {cached} URL dùng kết quả kiểm tra đã lưu")

    pending.sort(key=lambda entry: entry[0])
    limit = options.pages * 10
    selected = pending[:limit]
    if not selected:
        return "Tất cả URL còn trong thời hạn kiểm tra lại"

    key = gemini.api_key()
    model = gemini.MODEL
    total_tokens = 0
    for start in range(0, len(selected), gemini.BATCH_SIZE):
        check()
        batch = {job_id: url for _, job_id, url in selected[start:start + gemini.BATCH_SIZE]}
        on_page(cached + start, total, f"Đang đọc {len(batch)} URL bằng {model}")
        try:
            response, model = gemini.batch_with_fallback(batch, model, key)
            rows, confirmed, tokens = gemini.parse_batch(response, batch, source_id)
        except ValueError:
            count("unreadable", len(batch))
            raise
        valid = {job_id: normalize_gemini_job(source, job_id, batch[job_id], row, collected)
                 for job_id, row in rows.items()
                 if isinstance(row.get("title"), str) and row["title"].strip()}
        history.save_gemini_batch(source_id, batch, valid)
        count("unreadable", len(batch) - len(valid))
        total_tokens += tokens if type(tokens) is int else 0
        for row in valid.values():
            save_gemini_job(options, row, collected, on_job, count)
        on_page(cached + start + len(batch), total,
                f"{model} xác nhận đọc {confirmed}/{len(batch)} URL · {total_tokens} token trong lượt")
    if len(pending) > limit:
        return f"Đã đến giới hạn {limit} URL gửi Gemini · còn {len(pending) - limit} URL chờ"
    return "Đã xử lý hết danh sách URL"


def collect_vietjobs(options, on_page, on_job, check, count, history):
    if options.days is not None:
        return "Bỏ qua VietJobs vì bộ lọc cần ngày đăng chính xác"

    collected = now().isoformat()
    on_page(0, None, "Đang mở bản dữ liệu lịch sử VietJobs")
    seen = set()
    filtered = 0
    for index, row in enumerate(vietjobs.read_snapshot(check), 1):
        check()
        if index % 1000 == 0:
            count("filtered", filtered)
            filtered = 0
            on_page(index, None, f"Đã xét {index} dòng dữ liệu VietJobs")
        title = (row["job_title"] or "").strip()
        location = (row["location"] or "").strip()
        description = row["description"] or ""
        role = vietjobs.classify(title, row["category"])
        if (fold(row["country"] or "").strip() != "viet nam" or not role or not description
                or not location or not matches_location(options.city, location)):
            filtered += 1
            continue
        skills = vietjobs.skills(row.get("technical_skills"))
        if not matches_query(options.query, title, role, " ".join(skills)):
            filtered += 1
            continue
        job_id = vietjobs.job_id(title, location, description, row.get("requirements_text") or "")
        if job_id in seen:
            count("duplicate")
            continue
        seen.add(job_id)
        count("filtered", filtered)
        filtered = 0
        listing = {"id": job_id, "title": title, "location": location, "url": None, "skills": skills}
        detail = {
            "salary": vietjobs.monthly_salary(row.get("salary")),
            "years_of_experience": row.get("experience_required") or None,
            "employment_type": row.get("contract_type") or None,
        }
        on_job(normalize_job(listing, detail, role, collected, vietjobs.LABEL))
    count("filtered", filtered)
    return "Đã đọc hết bộ dữ liệu lịch sử VietJobs"


SOURCES = {
    "techjobs": Source("TechJobs.vn", "Danh sách IT · API công khai", collect_techjobs),
    "opswat": Source("OPSWAT", "Tuyển dụng doanh nghiệp · Greenhouse",
                     partial(collect_greenhouse, "OPSWAT", "opswat")),
    "axon": Source("Axon", "Tuyển dụng doanh nghiệp · Greenhouse",
                   partial(collect_greenhouse, "Axon", "axon")),
    "kms": Source("KMS Technology", "Tuyển dụng doanh nghiệp · SmartRecruiters",
                  partial(collect_smartrecruiters, "KMS Technology", "KMSTechnology1", 10)),
    "bosch": Source("Bosch Group", "Tuyển dụng doanh nghiệp · SmartRecruiters",
                    partial(collect_smartrecruiters, "Bosch Group", "BoschGroup", 25)),
    "grab": Source("Grab", "Tuyển dụng doanh nghiệp · SmartRecruiters",
                   partial(collect_smartrecruiters, "Grab", "Grab", 25)),
    "gameloft": Source("Gameloft", "Tuyển dụng doanh nghiệp · SmartRecruiters",
                       partial(collect_smartrecruiters, "Gameloft", "Gameloft", 10)),
    "carousell": Source("Carousell Group", "Tuyển dụng doanh nghiệp · SmartRecruiters",
                        partial(collect_smartrecruiters, "Carousell Group", "CarousellGroup", 10)),
    "endava": Source("Endava", "Tuyển dụng doanh nghiệp · SmartRecruiters",
                     partial(collect_smartrecruiters, "Endava", "Endava", 10)),
    "renesas": Source("Renesas Electronics", "Tuyển dụng doanh nghiệp · SmartRecruiters",
                      partial(collect_smartrecruiters, "Renesas Electronics", "RenesasElectronics", 10)),
    "keyloop": Source("Keyloop", "Tuyển dụng doanh nghiệp · Lever",
                      partial(collect_lever, "Keyloop", "keyloop")),
    "amanotes": Source("Amanotes", "Tuyển dụng doanh nghiệp · Lever",
                       partial(collect_lever, "Amanotes", "amanotes")),
    "gradion": Source("Gradion", "Tuyển dụng doanh nghiệp · Lever",
                      partial(collect_lever, "Gradion", "gradion")),
    "topcv": Source("TopCV", "Feed hoặc danh sách URL", None,
                    "TOPCV_FEED_URL", "topcv.vn", Path("data/topcv-urls.txt")),
    "vietnamworks": Source("VietnamWorks", "Feed hoặc danh sách URL", None,
                           "VIETNAMWORKS_FEED_URL", "vietnamworks.com", Path("data/vietnamworks-urls.txt")),
    "vietjobs": Source(vietjobs.LABEL, "Bộ dữ liệu nghiên cứu · 07–10/2025", collect_vietjobs, historical=True),
}
