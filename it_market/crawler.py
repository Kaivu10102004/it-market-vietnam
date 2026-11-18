import json
import os
import time
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .extract import extract_experience, extract_role, normalize_salary, normalize_skills


SEARCH_URL = "https://techjobs.vn/api/v1/jobs"
DETAIL_URL = "https://techjobs.vn/mcp"
REQUEST_INTERVAL = 0.65


def request_json(url, api_key, body=None):
    headers = {"User-Agent": "ITMarketResearch/1.0", "Accept": "application/json"}
    if body is not None:
        headers.update({"Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    request = Request(url, headers=headers, data=json.dumps(body).encode() if body is not None else None)
    if api_key:
        request.add_unredirected_header("Authorization", f"Bearer {api_key}")
    try:
        with urlopen(request, timeout=30) as response:
            if body is not None and response.headers.get_content_type() == "text/event-stream":
                for line in response:
                    if line.startswith(b"data:"):
                        event = json.loads(line[5:])
                        if event.get("id") == body["id"]:
                            return event
                raise ValueError("TechJobs.vn kết thúc luồng phản hồi khi chưa trả kết quả.")
            return json.load(response)
    except HTTPError as error:
        if error.code == 429:
            delay = error.headers.get("Retry-After")
            wait = f" Thử lại sau {delay} giây." if delay and delay.isdigit() else " Thử lại sau."
            raise ValueError(f"TechJobs.vn đã giới hạn số lượt gọi.{wait}") from None
        raise


def search_jobs(api_key, *, page, limit, query, city, days):
    filters = {"q": query, "city": city, "posted_within_days": days}
    parameters = {"page": page, "limit": limit, "response_format": "detailed"}
    parameters.update({key: value for key, value in filters.items() if value})
    result = request_json(f"{SEARCH_URL}?{urlencode(parameters)}", api_key)
    if not isinstance(result.get("jobs"), list) or not isinstance(result.get("total"), int):
        raise ValueError("Phản hồi danh sách của TechJobs.vn thiếu jobs hoặc total.")
    return result


def get_details(job_id, api_key):
    payload = request_json(DETAIL_URL, api_key, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "get_job", "arguments": {"id": job_id}},
    })
    result = payload.get("result", {})
    info = result.get("structuredContent")
    if isinstance(info, dict) and info.get("id") == job_id:
        return info
    reason = result.get("_meta", {}).get("techjobs.vn/reason", "")
    if reason in {"not_found", "not_found_id", "not_found_url"}:
        # Một tin có thể vừa đóng giữa hai lần gọi.
        return None
    message = payload.get("error", {}).get("message")
    if not message:
        message = next((item["text"] for item in result.get("content", []) if item.get("type") == "text"), None)
    raise ValueError(f"Không đọc được chi tiết tin {job_id}. {message or reason or 'Phản hồi thiếu dữ liệu.'}")


def normalize_job(item, detail, role, collected_at, source="TechJobs.vn"):
    salary = detail.get("salary") or item.get("salary") or {}
    if not isinstance(salary, dict):
        salary = {}
    minimum, maximum = normalize_salary(salary)
    experience = detail.get("years_of_experience")
    exp_min, exp_max = extract_experience(experience)
    return {
        "job_id": item["id"], "source": source, "source_url": item["url"],
        "title": item["title"], "role": role, "company": item.get("company"),
        "location": detail.get("location") or item.get("location"),
        "city": detail.get("city") or item.get("city"),
        "seniority": detail.get("seniority") or item.get("seniority"),
        "employment_type": detail.get("employment_type"),
        "workplace_type": detail.get("workplace_type") or item.get("workplace_type"),
        "skills": normalize_skills(detail.get("key_skills") or item.get("skills")),
        "nice_to_have_skills": normalize_skills(detail.get("nice_to_have_skills")),
        "experience_raw": experience, "experience_years_min": exp_min, "experience_years_max": exp_max,
        "salary_min": salary.get("min"), "salary_max": salary.get("max"),
        "salary_currency": salary.get("currency"), "salary_period": salary.get("period"),
        "salary_min_vnd_month": minimum, "salary_max_vnd_month": maximum,
        "posted_at": item.get("posted_at"), "collected_at": collected_at,
    }


def crawl(*, pages, query, city, days, on_page=None, on_job=None, check=None, on_count=None):
    api_key = os.environ.get("TECHJOBS_API_KEY", "").strip()
    if not api_key and pages > 3:
        raise ValueError("TechJobs.vn cho phép tối đa 3 trang mỗi truy vấn khi thiếu TECHJOBS_API_KEY.")
    limit = 50 if api_key else 10
    collected_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    jobs = []
    seen = set()
    retrieved = 0
    total_matches = 0
    for page in range(1, pages + 1):
        if check:
            check()
        if page > 1:
            time.sleep(REQUEST_INTERVAL)
        result = search_jobs(api_key, page=page, limit=limit, query=query, city=city, days=days)
        if page == 1:
            total_matches = result["total"]
        items = result["jobs"]
        retrieved += len(items)
        if on_page:
            on_page(retrieved, total_matches, f"Đã đọc trang {page} ({len(items)} tin)")
        for item in items:
            if check:
                check()
            job_id = item.get("id")
            title = item.get("title") or ""
            if not job_id or not item.get("url") or not title:
                if on_count:
                    on_count("unreadable")
                continue
            if job_id in seen:
                if on_count:
                    on_count("duplicate")
                continue
            seen.add(job_id)
            role = extract_role(title)
            if role is None:
                if on_count:
                    on_count("filtered")
                continue
            time.sleep(REQUEST_INTERVAL)
            try:
                detail = get_details(job_id, api_key)
            except (OSError, ValueError):
                if on_count:
                    on_count("unreadable")
                raise
            if detail is not None:
                row = normalize_job(item, detail, role, collected_at)
                jobs.append(row)
                if on_job:
                    on_job(row)
            elif on_count:
                on_count("unreadable")
        if len(items) < limit or retrieved >= total_matches:
            break
    return jobs, retrieved, total_matches
