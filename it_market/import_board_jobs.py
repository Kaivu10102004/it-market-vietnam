"""Import reviewed job board records into analysis CSVs."""
import argparse
import csv
import json
import re
from collections import Counter
from datetime import date, datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from .crawler import normalize_job
from .extract import extract_role, fold, normalize_skills, parse_listed_salary
from .features import FEATURE_COLUMNS
from .storage import write_csv

PLATFORMS = {
    "123job.vn": ("123job", r"/viec-lam/[^/]+-([A-Za-z0-9]{10})"),
    "jobsgo.vn": ("JobsGO", r"/viec-lam/.+-(\d+)\.html"),
    "careerviet.vn": ("CareerViet", r"/vi/(?:tim-viec-lam|search-job)/.+\.([a-fA-F0-9]{8})(?:\.html)?"),
}
INPUT_FIELDS = {"url", "title", "company", "location", "salary", "experience", "skills", "posted_at"}
CITIES = {
    "Hà Nội": r"\b(?:ha noi|hanoi)\b",
    "Hồ Chí Minh": r"\b(?:ho chi minh|hcm|saigon|sai gon)\b",
    "Đà Nẵng": r"\b(?:da nang|danang)\b",
}


def read_csv(path, required):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError(f"Tệp {path} thiếu cột: {', '.join(sorted(required - set(reader.fieldnames or ())))}.")
        return list(reader)


def canonical(text):
    return " ".join(re.findall(r"\w+", fold(text or "")))


def content_key(row):
    title = re.sub(r"^(?:tuyen dung|tuyen) ", "", canonical(row["title"]))
    company = re.sub(r"\b(?:cong ty|co phan|trach nhiem huu han|tnhh|ltd|corporation)\b", "", canonical(row["company"]))
    location = canonical(row["location"])
    city = next((name for name, pattern in CITIES.items() if re.search(pattern, location)), location)
    return title, " ".join(company.split()), city


def identify(url):
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    if parts.scheme != "https" or parts.username or parts.password or host not in PLATFORMS:
        return None
    source, pattern = PLATFORMS[host]
    match = re.fullmatch(pattern, parts.path)
    if not match:
        return None
    return source, match[1].upper() if source == "CareerViet" else match[1], urlunsplit(("https", host, parts.path, "", ""))


def convert(raw, collected_at):
    fields = {field: (raw.get(field) or "").strip() for field in INPUT_FIELDS}
    identity = identify(fields["url"])
    if not identity or not all(fields[k] for k in ("title", "company", "location")):
        return None, "thiếu trường hoặc URL không hợp lệ"
    normalized_title = fold(fields["title"])
    role = extract_role(fields["title"])
    if not role or re.search(r"\b(?:digital marketing|marketing digital)\b", normalized_title):
        return None, "chức danh ngoài nhóm IT"
    if fields["posted_at"]:
        try:
            date.fromisoformat(fields["posted_at"])
        except ValueError:
            return None, "ngày đăng không hợp lệ"
    if re.search(r"\d\s*(?:trieu|tr\b|usd\b|vnd\b|m\b)", normalized_title):
        return None, "chức danh tiết lộ lương"
    source, identifier, url = identity
    salary = parse_listed_salary(fields["salary"])
    if salary and not salary["period"]:
        salary["period"] = "month"
    skills = normalize_skills(fields["skills"].split("|"))
    listing = {
        "id": identifier, "url": url, "title": fields["title"], "company": fields["company"],
        "location": fields["location"], "skills": skills, "posted_at": fields["posted_at"],
    }
    job = normalize_job(listing, {"salary": salary, "years_of_experience": fields["experience"]},
                        role, collected_at, source)
    if any(job[field] is None for field in ("salary_min_vnd_month", "salary_max_vnd_month", "experience_years_min")):
        return None, "thiếu hai cận lương VND hoặc kinh nghiệm tối thiểu"
    row = {field: job.get(field) for field in FEATURE_COLUMNS}
    row.update(country="Việt Nam", salary_raw=fields["salary"],
               skills_basis="verified_posting" if skills else None)
    return row, None


def write_merged(output, previous, additions):
    def records():
        for row in previous:
            yield {**row, "skills": json.loads(row["skills"] or "[]"),
                   "nice_to_have_skills": json.loads(row["nice_to_have_skills"] or "[]")}
        yield from additions
    write_csv(output, records(), FEATURE_COLUMNS)


def run(args):
    existing = read_csv(args.base, set(FEATURE_COLUMNS))
    old_holdout = read_csv(args.holdout, set(FEATURE_COLUMNS)) if args.holdout.is_file() else []
    occupied = existing + old_holdout
    ids = {(row["source"], row["job_id"]) for row in occupied}
    ids.update(identity[:2] for row in occupied if (identity := identify(row["source_url"] or "")))
    known = {content_key(row) for row in occupied}
    anonymous = {(title, city) for title, company, city in known if not company}
    accepted, rejected = [], Counter()
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for raw in read_csv(args.input, INPUT_FIELDS):
        job, error = convert(raw, stamp)
        if error:
            rejected[error] += 1
            continue
        identifier = job["source"], job["job_id"]
        title, company, city = key = content_key(job)
        if identifier in ids or key in known or (title, city) in anonymous:
            rejected["trùng"] += 1
            continue
        accepted.append(job)
        ids.add(identifier)
        known.add(key)
    train, holdout = [], []
    for source in sorted({job["source"] for job in accepted}):
        jobs = sorted((job for job in accepted if job["source"] == source),
                      key=lambda job: sha256(job["job_id"].encode()).digest())
        size = max(1, len(jobs) // 5) if len(jobs) >= 2 else 0
        holdout.extend(jobs[:size])
        train.extend(jobs[size:])
        print(f"{source}: {len(jobs) - size} ghép vào dữ liệu, {size} giữ riêng")
    print(f"Tin bỏ qua: {dict(rejected)}")
    write_merged(args.output_dir / "job-features.csv", existing, train)
    write_merged(args.output_dir / "job-board-holdout.csv", old_holdout, holdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="CSV chứa các trường đối chiếu từ từng tin")
    parser.add_argument("--base", type=Path, default=Path("data/job-features.csv"))
    parser.add_argument("--holdout", type=Path, default=Path("data/job-board-holdout.csv"))
    parser.add_argument("--output-dir", type=Path, required=True)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
