"""Collect public job posting fields into a CSV for the analysis importer."""
import argparse
import csv
import gzip
import json
import re
import time
from collections import Counter
from datetime import date
from html.parser import HTMLParser
from io import BytesIO
from itertools import chain
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.parse import parse_qsl, unquote, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

from . import gemini
from .extract import extract_experience, extract_role, fold, normalize_skills
from .import_board_jobs import PLATFORMS, convert, identify, read_csv
from .jd import extract_description

AGENT = "ITMarketResearch"
MAX_BYTES = 8 * 1024 * 1024
COLUMNS = ("url", "title", "company", "location", "salary", "experience", "skills", "posted_at")


def host(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.username or parts.password or parts.port not in (None, 443):
        return None
    return (parts.hostname or "").removeprefix("www.")


class BoardRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if host(newurl) != host(req.full_url):
            return None
        if urlsplit(req.full_url).path == "/robots.txt":
            if urlsplit(newurl).path != "/robots.txt":
                return None
        elif not supported_url(newurl):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    request = Request(url, headers={"User-Agent": AGENT, "Accept": "text/html,text/plain"})
    with build_opener(BoardRedirect()).open(request, timeout=15) as response:
        body = response.read(MAX_BYTES + 1)
        encoding = response.headers.get_content_charset() or "utf-8"
    if body.startswith(b"\x1f\x8b"):
        with gzip.GzipFile(fileobj=BytesIO(body)) as zipped:
            body = zipped.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError("Trang vượt giới hạn kích thước.")
    return body.decode(encoding, errors="replace")


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.html = html
        self.links = []
        self.text = []
        self.scripts = []
        self.script = None
        self.style = False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self.links.append(attrs["href"])
        if tag == "script":
            self.script = [] if attrs.get("type") == "application/ld+json" else False
        if tag == "style":
            self.style = True

    def handle_endtag(self, tag):
        if tag == "script":
            if isinstance(self.script, list):
                self.scripts.append("".join(self.script))
            self.script = None
        if tag == "style":
            self.style = False

    def handle_data(self, data):
        if isinstance(self.script, list):
            self.script.append(data)
        elif self.script is None and not self.style and data.strip():
            self.text.append(" ".join(data.split()))

    def job(self):
        for script in self.scripts:
            try:
                parsed = json.loads(script)
            except ValueError:
                continue
            nodes = parsed if isinstance(parsed, list) else [parsed]
            for item in chain(nodes, parsed.get("@graph") or [] if isinstance(parsed, dict) else []):
                if isinstance(item, dict) and "JobPosting" in ([item["@type"]] if isinstance(item.get("@type"), str) else item.get("@type") or []):
                    return item
        return {}


def field(parts, labels):
    for index, part in enumerate(parts):
        name, sep, value = part.partition(":")
        if fold(name.strip()) not in labels:
            continue
        candidate = value.strip() if sep and value.strip() else (parts[index + 1] if index + 1 < len(parts) else "")
        if candidate:
            return candidate
    return ""


def salary_text(posting):
    salary = posting.get("baseSalary")
    if not isinstance(salary, dict) or salary.get("currency") not in {"VND", "USD"}:
        return ""
    value = salary.get("value")
    if not isinstance(value, dict):
        return ""
    limits = [value.get(key) for key in ("minValue", "maxValue")]
    if not any(isinstance(amount, (int, float)) for amount in limits):
        limits = [value.get("value")] * 2
    low, high = [f"{amount:.2f}".rstrip("0").rstrip(".") if type(amount) in (int, float) and amount > 0 else ""
                 for amount in limits]
    period = {"MONTH": "/tháng", "YEAR": "/năm", "HOUR": "/giờ"}.get(str(value.get("unitText", "")).upper())
    if not period or not (low or high):
        return ""
    amount = f"{low} - {high}" if low and high else f"Từ {low}" if low else f"Đến {high}"
    return f"{amount} {salary['currency']}{period}"


VIETNAM_PLACES = re.compile(
    r"\b(?:ha noi|ho chi minh|hai phong|da nang|can tho|binh duong|dong nai|bac ninh|"
    r"hai duong|hung yen|quang ninh|khanh hoa|thua thien hue|thanh hoa|nghe an|"
    r"binh dinh|lam dong|tay ninh|dong thap|vinh long|viet nam)\b"
)


def active_123job(url, page):
    marker = re.search(r"\bwindow\.__job\s*=\s*(?=\{)", page.html)
    if not marker:
        return None
    try:
        post, _ = json.JSONDecoder().raw_decode(page.html[marker.end():])
    except ValueError:
        return None
    identity = identify(url)
    if not isinstance(post, dict) or post.get("hashSlug") != identity[1] or post.get("isExpired") is not False:
        return None
    return post


def parse_123job(url, page):
    post = active_123job(url, page)
    if not post:
        return None
    title = str(post.get("title") or "").strip()
    company = str(post.get("company") or "").strip()
    location = str(post.get("location") or "").strip()
    if not company or not extract_role(title) or not VIETNAM_PLACES.search(fold(location)):
        return None
    experience = str(post.get("experience") or "").strip()
    months = re.fullmatch(r"OccupationalExperienceRequirements,\s*(\d+)", experience)
    if months:
        experience = f"{months[1]} tháng"
    requirements = Page(str(post.get("requirement") or ""))
    skills = extract_description("\n".join(requirements.text))["key_skills"]
    return {
        "url": url, "title": title, "company": company, "location": location,
        "salary": " ".join(str(post.get("salary") or "").split()),
        "experience": experience, "skills": "|".join(skills), "posted_at": "",
    }


def parse_job(url, page):
    if host(url) == "123job.vn":
        return parse_123job(url, page)
    job = page.job()
    if not job:
        return None
    organization = job.get("hiringOrganization") or {}
    title = str(job.get("title") or "").strip()
    company = str(organization.get("name") or "").strip() if isinstance(organization, dict) else ""
    if not extract_role(title) or not company:
        return None
    places = job.get("jobLocation") or []
    cities = []
    for place in places if isinstance(places, list) else [places]:
        address = place.get("address") if isinstance(place, dict) else None
        if not isinstance(address, dict):
            continue
        country = address.get("addressCountry")
        if isinstance(country, dict):
            country = country.get("name")
        if fold(str(country or "").strip()) not in {"vn", "vnm", "viet nam", "vietnam"}:
            continue
        city = address.get("addressLocality") or address.get("addressRegion")
        if isinstance(city, str) and city.strip() and city not in cities:
            cities.append(city.strip())
    if not cities:
        return None
    experience = field(page.text, {"kinh nghiem", "experience"})
    schema = job.get("experienceRequirements") or {}
    if isinstance(schema, dict):
        months = schema.get("monthsOfExperience")
        if extract_experience(experience) == (None, None) and type(months) in (float, int) and months >= 0:
            experience = f"{months:g} tháng"
    salary = salary_text(job) or field(page.text, {"luong", "muc luong", "salary"})
    posted = str(job.get("datePosted") or "")[:10]
    try:
        posted = date.fromisoformat(posted).isoformat()
    except ValueError:
        posted = ""
    description = Page(str(job.get("description") or ""))
    skills = extract_description("\n".join(description.text))["key_skills"]
    return {
        "url": url, "title": title, "company": company, "location": " · ".join(cities),
        "salary": salary, "experience": experience, "skills": "|".join(skills), "posted_at": posted,
    }


def expand_pages(urls, pages):
    entries = list(dict.fromkeys(urls))
    paged_lists = [url for url in entries if host(url) in {"jobsgo.vn", "123job.vn"} and not identify(url)]
    for page_number in range(2, pages + 1):
        for url in paged_lists:
            parts = urlsplit(url)
            if any(key == "page" for key, _ in parse_qsl(parts.query)):
                continue
            query = urlencode([*parse_qsl(parts.query), ("page", page_number)])
            entries.append(urlunsplit(parts._replace(query=query, fragment="")))
    return list(dict.fromkeys(entries))


def gemini_row(identity, result):
    """Accept only verified postings and preserve the board CSV contract."""
    def field_value(name):
        value = result.get(name)
        return value.strip() if isinstance(value, str) else ""

    title, company, location = map(field_value, ("title", "company", "location"))
    if not (company and extract_role(title) and VIETNAM_PLACES.search(fold(location))):
        return None
    posted = field_value("posted_at")
    if posted:
        try:
            posted = date.fromisoformat(posted).isoformat()
        except ValueError:
            posted = ""
    return dict(url=identity[2], title=title, company=company, location=location,
                salary=field_value("salary_raw"), experience=field_value("experience_raw"),
                skills="|".join(normalize_skills(result.get("skills"))), posted_at=posted)


def crawl(entries, limit, allow_careerviet, salary_only, existing=(), *, gemini_key=None):
    model = gemini.MODEL
    robots = {}
    blocked = set()
    visited = set()
    queue = list(entries)
    rows = []
    counts = Counter()
    attempts = Counter()
    seen_ids = set(existing)
    for url in queue:
        domain = host(url)
        if domain not in PLATFORMS or domain in blocked or url in visited:
            continue
        if domain == "careerviet.vn" and not allow_careerviet:
            counts["CareerViet cần quyền thu tự động"] += 1
            blocked.add(domain)
            continue
        identity = identify(url)
        if not identity and url not in entries:
            continue
        if identity:
            if attempts[domain] >= limit:
                continue
            if identity[:2] in seen_ids:
                counts["đã có hoặc trùng URL"] += 1
                continue
            attempts[domain] += 1
            seen_ids.add(identity[:2])
        visited.add(url)
        try:
            if domain not in robots:
                parser = RobotFileParser()
                parser.parse(fetch(f"https://{domain}/robots.txt").splitlines())
                robots[domain] = parser
            parser = robots[domain]
            if not parser.can_fetch(AGENT, url):
                counts[f"{domain} robots.txt từ chối"] += 1
                continue
            time.sleep(max(1.0, parser.crawl_delay(AGENT) or 0))
            page = Page(fetch(url))
        except HTTPError as error:
            counts[f"{domain} HTTP {error.code}"] += 1
            if error.code in {401, 403, 429} or domain not in robots:
                blocked.add(domain)
            continue
        except (OSError, ValueError, LookupError) as error:
            counts[f"{domain} {type(error).__name__}"] += 1
            if domain not in robots:
                blocked.add(domain)
            continue
        if not identity:
            discovered = [match[2] for link in page.links
                          if host(candidate := urljoin(url, link)) == domain and (match := identify(candidate))]
            counts[f"{domain} trang danh sách đã đọc"] += 1
            queue.extend(dict.fromkeys(discovered))
            continue
        if gemini_key and domain == "123job.vn" and not active_123job(identity[2], page):
            counts["123job thiếu mã khớp hoặc đã đóng"] += 1
            continue
        row = None
        if gemini_key:
            batch = {identity[1]: identity[2]}
            try:
                response, model = gemini.batch_with_fallback(batch, model, gemini_key)
                results, _, _ = gemini.parse_batch(response, batch, domain)
                row = gemini_row(identity, results.get(identity[1], {}))
            except (ValueError, OSError, TypeError, AttributeError) as error:
                counts["lỗi Gemini, chuyển sang HTML"] += 1
                if "HTTP 429" in str(error):
                    gemini_key = None
                    counts["dừng Gemini do hết hạn mức"] += 1
            if row and salary_only and not convert(row, None)[0]:
                row = None
        if row:
            counts["đọc bằng Gemini"] += 1
        else:
            row = parse_job(identity[2], page)
            if row:
                counts["đọc bằng HTML"] += 1
        if not row:
            counts["thiếu tin IT Việt Nam có cấu trúc"] += 1
            continue
        if salary_only and not convert(row, None)[0]:
            counts["không đủ điều kiện nhập mẫu lương"] += 1
            continue
        rows.append(row)
    for domain, count in attempts.items():
        counts[f"{domain} trang chi tiết đã xét"] = count
    return rows, counts


def save(output, rows):
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8-sig", newline="", dir=output.parent, delete=False) as handle:
        path = Path(handle.name)
        try:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
            handle.close()
            path.replace(output)
        finally:
            path.unlink(missing_ok=True)


def supported_url(url):
    domain = host(url)
    if domain not in PLATFORMS:
        return False
    if identify(url):
        return True
    path = urlsplit(url).path
    if domain == "123job.vn":
        return unquote(path).startswith(("/việc-làm-", "/viec-lam-", "/t/"))
    return path.startswith("/viec-lam-") if domain == "jobsgo.vn" else path.startswith("/viec-lam/")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("urls", nargs="*", help="URL trang danh sách hoặc tin tuyển dụng")
    parser.add_argument("--saved", nargs=2, action="append", default=[], metavar=("URL", "HTML"),
                        help="Đọc HTML tin đã lưu trên máy, có thể truyền nhiều lần")
    parser.add_argument("--limit", type=int, default=30, help="Số trang chi tiết tối đa mỗi nguồn")
    parser.add_argument("--pages", type=int, default=1, help="Số trang mỗi danh sách JobsGO hoặc 123job")
    parser.add_argument("--skip-known", type=Path, action="append", default=[], metavar="CSV",
                        help="Bỏ qua ID của tin đã có trong CSV; có thể truyền nhiều lần")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--authorized-careerviet", action="store_true", help="Đã được CareerViet cho phép thu tự động")
    parser.add_argument("--salary-only", action="store_true")
    parser.add_argument("--html-only", action="store_true",
                        help="Chỉ đọc HTML tại chỗ, không gửi URL tin chi tiết đến Gemini")
    args = parser.parse_args()
    if not args.urls and not args.saved:
        parser.error("Cần URL trực tuyến hoặc ít nhất một cặp --saved URL HTML.")
    if not 1 <= args.limit <= 200 or any(not supported_url(url) for url in args.urls):
        parser.error("Nhập URL HTTPS của trang việc làm JobsGO, CareerViet hoặc 123job và giới hạn từ 1 đến 200.")
    if not 1 <= args.pages <= 20:
        parser.error("--pages phải từ 1 đến 20.")
    try:
        known = {identity[:2] for path in args.skip_known for row in read_csv(path, {"source_url"})
                 if (identity := identify(row["source_url"] or ""))}
    except (OSError, ValueError) as error:
        parser.error(str(error))
    key = None
    if args.urls and not args.html_only and gemini.configured():
        try:
            key = gemini.api_key()
        except (OSError, ValueError):
            print("Không đọc được cấu hình Gemini. Dùng HTML.")
    rows, rejected = crawl(expand_pages(args.urls, args.pages), args.limit,
                           args.authorized_careerviet, args.salary_only, known, gemini_key=key)
    for url, file in args.saved:
        identity = identify(url)
        if not identity:
            parser.error(f"URL tin đã lưu không hợp lệ: {url}")
        try:
            snapshot = Path(file)
            if snapshot.stat().st_size > MAX_BYTES:
                raise ValueError("Tệp HTML vượt giới hạn kích thước.")
            row = parse_job(identity[2], Page(snapshot.read_text(encoding="utf-8-sig", errors="replace")))
        except (OSError, ValueError) as error:
            parser.error(f"Không đọc được {file}: {error}")
        if row and (not args.salary_only or convert(row, None)[0]):
            rows.append(row)
        else:
            rejected["HTML lưu không có tin phù hợp"] += 1
    rows = list({identify(row["url"])[:2]: row for row in rows}.values())
    for reason, count in rejected.items():
        print(f"{reason}: {count}")
    if not rows:
        parser.exit(1, "Không thu được tin phù hợp. Tệp đầu ra chưa được ghi.\n")
    save(args.output, rows)
    print(f"Đã xuất {len(rows)} tin vào {args.output}.")


if __name__ == "__main__":
    main()
