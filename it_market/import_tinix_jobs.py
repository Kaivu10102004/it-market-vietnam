"""Import real Vietnamese IT postings from a TiniX snapshot or viewer pages."""
import argparse
import json
import re
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from .crawler import normalize_job
from .extract import extract_role, fold, parse_listed_salary
from .features import FEATURE_COLUMNS
from .import_board_jobs import content_key, read_csv, write_merged
from .jd import extract_description

VIEWER = "https://huggingface.co/datasets/tinixai/vietnamese-job-descriptions/viewer/default/train"


TECH_INDUSTRY = re.compile(r"(?:^it phan (?:mem|cung)|^cong nghe thong tin(?:,|$)|^cntt(?:$|\s*-))")
TECH_TITLE = re.compile(
    r"\b(?:backend|back end|frontend|front end|full stack|fullstack|software|phan mem|"
    r"devops|devsecops|sre|tester|kiem thu|data engineer|data analyst|data scientist|"
    r"ai engineer|machine learning|flutter|android|ios|embedded|firmware|"
    r"cybersecurity|an ninh mang|an toan thong tin|it support|it helpdesk|"
    r"quan tri he thong|ky su mang|developer|programmer|lap trinh)\b"
)
NON_SOFTWARE_TITLE = re.compile(
    r"\b(?:cnc|cad cam|plc|robot operator|van hanh may|digital marketing|marketing digital|"
    r"business development|phat trien thi truong|thuong mai dien tu|content creator|"
    r"test tuyen dung|qa qc san xuat|kcs|kiem thu dien|chuyen vien tu van|quan ly chat luong)\b"
)
VN_PLACE = re.compile(
    r"\b(?:viet nam|vietnam|ha noi|hanoi|hn|ho chi minh|hcmc?|tphcm|sai gon|saigon|da nang|danang|"
    r"hai phong|can tho|hue|thua thien hue|bac ninh|bac giang|ha nam|hung yen|hai duong|"
    r"quang ninh|phu tho|vinh phuc|thai nguyen|thai binh|nam dinh|ninh binh|thanh hoa|"
    r"nghe an|ha tinh|quang binh|quang tri|quang nam|quang ngai|binh dinh|phu yen|"
    r"khanh hoa|ninh thuan|binh thuan|gia lai|dac lac|dak lak|dak nong|kon tum|"
    r"lam dong|binh duong|dong nai|binh phuoc|tay ninh|ba ria|vung tau|long an|"
    r"tien giang|ben tre|tra vinh|vinh long|dong thap|an giang|kien giang|hau giang|"
    r"soc trang|bac lieu|ca mau|lao cai|yen bai|son la|dien bien|lai chau|hoa binh|"
    r"lang son|cao bang|bac kan|tuyen quang|ha giang|cau giay|dong da|thanh xuan|"
    r"ha dong|nam tu liem|bac tu liem|hoang mai|hai ba trung|hoan kiem|long bien|"
    r"thu duc|thu thiem|go vap|binh thanh|tan binh|tan phu|phu nhuan|binh chanh|"
    r"binh tan|nha be|bien hoa|quy nhon|quan (?:1|2|3|4|5|6|7|8|9|10|11|12))\b"
)
FOREIGN_PLACE = re.compile(
    r"\b(?:singapore|nhat ban|japan|thailand|thai lan|han quoc|korea|campuchia|cambodia|"
    r"malaysia|philippines|trung quoc|china|dubai|dai loan|taiwan|myanmar|indonesia)\b"
)


EXTRA_ROLES = (
    ("IT Operations", r"\b(?:cong nghe thong tin|ky su it|ky thuat it|system admin|it service desk|"
     r"it executive|it network|it intern|thuc tap sinh it|database administrator|"
     r"quan tri website|phan cung may tinh|ky thuat vien may tinh|ky su ha tang cntt|technical support)\b"),
    ("Data / AI", r"\b(?:ai intern|ky su ai|prompt engineer|nlp engineer|data science|phan tich du lieu)\b"),
    ("QA / Testing", r"\b(?:automation test|manual test|sqa|software quality assurance|test automation)\b"),
    ("IT Project Management", r"\b(?:it manager|technical project manager|technical leader|"
     r"truong phong it|giam doc cong nghe thong tin|quan ly du an (?:phan mem|cntt))\b"),
    ("Software Engineering", r"\b(?:brse|ky su cau noi|java engineer|golang engineer|"
     r"php intern|thuc tap sinh php|thuc tap sinh java|thuc tap sinh python|"
     r"net engineer|web engineer|web design|chuyen vien trien khai phan mem)\b"),
    ("Enterprise Applications", r"\b(?:ho tro he thong erp|sap fico|sap abap|odoo consultant|erp consultant)\b"),
    ("Game Development", r"\b(?:game artist|game design|game animator)\b"),
)
EXCLUDED_OCCUPATIONS = re.compile(
    r"\b(?:kinh doanh|ban hang|sales|tu van tuyen sinh|ke toan|nhan su|seo|graphic designer|"
    r"thiet ke do hoa|van phong|bien phien dich|bao tri dien|cong nhan|dich vu khach hang|"
    r"thu ngan|thu kho|thu quy|thu ky|tin dung|thu hoi no|thu mua|vat tu|kien truc cong trinh|"
    r"may mac|content marketing|ielts|automotive technical support|sale)\b"
)


def enriched_role(title, industry):
    normal = fold(title)
    if NON_SOFTWARE_TITLE.search(normal) or EXCLUDED_OCCUPATIONS.search(normal):
        return None
    role = extract_role(re.sub(r"^tuyển dụng\s+", "", title, flags=re.IGNORECASE))
    if role == "QA / Testing" and not (
        "kiểm thử" in title.casefold()
        or re.search(r"\b(?:tester|software testing|manual testing|automation testing|sdet|sqa)\b", normal)
        or "software testing" in industry
    ):
        return None
    if role and (TECH_INDUSTRY.search(industry) or TECH_TITLE.search(normal)):
        return role
    for label, pattern in EXTRA_ROLES:
        if re.search(pattern, normal):
            return label
    return None


def valid_salary_sample(row):
    return all(row.get(key) is not None for key in
               ("salary_min_vnd_month", "salary_max_vnd_month", "experience_years_min"))


def convert_tinix(record, timestamp, enrich=False):
    raw = record["row"]
    year = raw.get("year")
    industry = fold(raw.get("job_industry") or "")
    if not enrich and (raw.get("job_industry") != "IT phần mềm" or year != 2026):
        return None, "ngoài ngành hoặc năm"
    if enrich and year not in range(2022, 2027):
        return None, "ngoài ngành hoặc năm"
    title, company, location = ((raw.get(key) or "").strip()
                                for key in ("job_title", "company_name", "location"))
    normalized_title = fold(title)
    role = enriched_role(title, industry) if enrich else extract_role(title)
    if enrich and not role:
        return None, "ngoài ngành hoặc năm"
    if enrich and (not VN_PLACE.search(fold(location)) or FOREIGN_PLACE.search(fold(location))):
        return None, "địa điểm không xác định tại Việt Nam"
    if not role or not company or not location or fold(location) in {"khac", "remote", "toan quoc"}:
        return None, "thiếu vị trí, công ty hoặc địa điểm"
    if re.search(r"\b(?:digital marketing|marketing digital)\b|\d\s*(?:trieu|tr\b|usd\b|vnd\b|m\b)", normalized_title):
        return None, "chức danh ngoài phạm vi hoặc tiết lộ lương"
    salary = parse_listed_salary(raw.get("salary"))
    if not enrich and (not salary or salary["currency"] != "VND" or salary["min"] is None or salary["max"] is None):
        return None, "thiếu khoảng lương VND"
    if salary and not salary["period"] and salary["currency"] == "VND":
        if enrich and ((salary["min"] is not None and salary["min"] < 500_000)
                       or (salary["max"] is not None and salary["max"] > 200_000_000)):
            # Salary units are ambiguous at these extremes. Keep the original text.
            salary = None
        else:
            salary["period"] = "month"
    requirements = raw.get("requirements") or ""
    skills = extract_description(requirements)["key_skills"]
    skills_basis = "requirements_keywords" if skills else None
    if enrich and not skills:
        skills = extract_description(raw.get("job_description") or "")["key_skills"]
        skills_basis = "description_keywords" if skills else None
    listing = {"id": str(raw["id"]), "title": title, "company": company, "location": location,
               "skills": skills, "url": f"{VIEWER}?p={record['row_idx'] // 100}"}
    job = normalize_job(listing, {"salary": salary, "years_of_experience": raw.get("experience_level")},
                        role, timestamp, f"TiniX {year}")
    if not enrich and not valid_salary_sample(job):
        return None, "thiếu kinh nghiệm hoặc kỳ lương"
    row = {key: job.get(key) for key in FEATURE_COLUMNS}
    row.update(country="Việt Nam", salary_raw=raw.get("salary"), skills_basis=skills_basis)
    return row, None


PARQUET_COLUMNS = (
    "id", "job_title", "company_name", "location", "salary", "job_industry",
    "experience_level", "requirements", "job_description", "year",
)


def read_parquet(path):
    try:
        from pyarrow.parquet import ParquetFile
    except ImportError as error:
        raise SystemExit("Cần cài pyarrow để đọc Parquet: python3 -m pip install pyarrow") from error
    table = ParquetFile(path)
    offset = 0
    for batch in table.iter_batches(batch_size=8192, columns=PARQUET_COLUMNS):
        for index, row in enumerate(batch.to_pylist(), start=offset):
            yield {"row_idx": index, "row": row}
        offset += batch.num_rows


def records_from_inputs(pages, parquet):
    for page in pages:
        with page.open(encoding="utf-8") as stream:
            yield from json.load(stream)["rows"]
    if parquet:
        yield from read_parquet(parquet)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages", type=Path, nargs="*", help="Tệp JSON của Dataset Viewer")
    parser.add_argument("--parquet", type=Path, help="Tệp data.parquet của TiniX")
    parser.add_argument("--base", type=Path, default=Path("data/job-features.csv"))
    parser.add_argument("--holdout", type=Path, default=Path("data/job-board-holdout.csv"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--target", type=int, help="Tổng số dòng mục tiêu, bao gồm CSV hiện có")
    args = parser.parse_args()
    if not args.pages and args.parquet is None:
        parser.error("Cần tệp JSON hoặc --parquet.")

    fields = set(FEATURE_COLUMNS)
    base = read_csv(args.base, fields)
    holdout = read_csv(args.holdout, fields) if args.holdout.is_file() else []
    ids = {row["job_id"] for row in base + holdout if row["source"].startswith("TiniX ")}
    keys = {content_key(row) for row in base + holdout}
    anonymous = {(title, city) for title, company, city in keys if not company}
    if args.target is not None and args.target < len(base):
        parser.error("--target phải lớn hơn hoặc bằng số dòng của CSV hiện có.")
    accepted, excluded = [], Counter()
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for record in records_from_inputs(args.pages, args.parquet):
        row, reason = convert_tinix(record, stamp, enrich=args.target is not None)
        if reason:
            excluded[reason] += 1
            continue
        title, _, city = key = content_key(row)
        if row["job_id"] in ids or key in keys or (title, city) in anonymous:
            excluded["trùng"] += 1
            continue
        ids.add(row["job_id"])
        keys.add(key)
        accepted.append(row)
    accepted.sort(key=lambda row: sha256(row["job_id"].encode()).digest())
    if args.target is None:
        size = max(1, len(accepted) // 5) if len(accepted) >= 2 else 0
        new_holdout, train = accepted[:size], accepted[size:]
    else:
        remaining = args.target - len(base)
        labeled = [row for row in accepted if valid_salary_sample(row)]
        other = [row for row in accepted if not valid_salary_sample(row)]
        size = min(len(labeled) // 5, max(0, len(accepted) - remaining)) if remaining else 0
        new_holdout = labeled[:size]
        train = (labeled[size:] + other)[:remaining]
        if len(train) != remaining:
            raise SystemExit(f"Chỉ có {len(train)} tin mới đạt tiêu chí; cần {remaining}. Không ghi CSV chưa đủ.")
    write_merged(args.output_dir / "job-features.csv", base, train)
    write_merged(args.output_dir / "job-board-holdout.csv", holdout, new_holdout)
    print(f"TiniX: {len(train)} ghép vào CSV, {len(new_holdout)} giữ riêng. Tổng CSV: {len(base) + len(train)}.")
    print(f"Tin mới đủ điều kiện hồi quy: {sum(valid_salary_sample(row) for row in train)}")
    print(f"Bỏ qua: {dict(excluded)}")


if __name__ == "__main__":
    main()
