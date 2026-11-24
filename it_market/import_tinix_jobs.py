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
from .jd import IT_SIGNALS, extract_description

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


CONTEXTUAL_TITLES = (
    ("IT Operations", r"\b(?:(?:nhan vien|chuyen vien|tro ly|ky thuat vien|ky su) it|"
     r"it (?:assistant manager|administrator|officer|staff|operations)|"
     r"(?:ky thuat vien|ky thuat) (?:may tinh|vi tinh)|quan tri web)\b"),
    ("DevOps / Cloud", r"\b(?:site reliability engineer|cloud (?:architect|engineer)|"
     r"co so ha tang cntt)\b"),
    ("Data / AI", r"\b(?:data architect|business intelligence analyst|ky su cong nghe ai|"
     r"intern ai|ai research engineer)\b"),
    ("QA / Testing", r"\b(?:qa automation|automation qa|qa engineer|automation tester|"
     r"manual tester)\b"),
    ("Security", r"\b(?:cyber[ -]?security|it security|bao mat he thong cntt|"
     r"quan tri mang va bao mat)\b"),
    ("UI / UX", r"\b(?:ui[ /-]*ux|ux[ /-]*ui|ui designer|ux designer)\b"),
    ("Mobile", r"\b(?:mobile architect|mobile applications development)\b"),
    ("Game Development", r"\bgame designer\b"),
    ("IT Project Management", r"\b(?:it project manager|quan ly du an it)\b"),
    ("Software Engineering", r"\b(?:solution architect|cloud solutions architect|"
     r"(?:intern|thuc tap sinh) (?:react[ .]?js|node[ .]?js|golang)|golang engineer)\b"),
    ("Enterprise Applications", r"\b(?:van hanh (?:he thong )?(?:erp|sap)|"
     r"(?:erp|sap) (?:administrator|specialist|consultant))\b"),
)
CONTEXTUAL_TITLE_PATTERNS = tuple(
    (role, re.compile(pattern)) for role, pattern in CONTEXTUAL_TITLES
)
TECHNICAL_CONTEXT = re.compile(
    r"\b(?:cong nghe thong tin|cntt|quan tri (?:he thong|mang)|phan cung may tinh|"
    r"lap trinh|phat trien phan mem|kiem thu phan mem|software testing|selenium|test case|"
    r"python|golang|javascript|typescript|java|kotlin|flutter|sql|mongodb|postgresql|"
    r"docker|kubernetes|linux|gitlab|github|tcp/ip|aws|azure|figma|wireframe|"
    r"unity|unreal engine|game design|sap|erp)\b"
)


def has_it_industry(industry):
    return any(TECH_INDUSTRY.search(label.strip()) for label in industry.split(","))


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


def contextual_role(title, industry, raw):
    """Require a specific technical title plus supporting evidence."""
    normalized = fold(title)
    if NON_SOFTWARE_TITLE.search(normalized) or EXCLUDED_OCCUPATIONS.search(normalized):
        return None
    for role, pattern in CONTEXTUAL_TITLE_PATTERNS:
        if pattern.search(normalized):
            # QA titles also occur in manufacturing, including for employers in IT.
            if role != "QA / Testing" and has_it_industry(industry):
                return role
            if any(TECHNICAL_CONTEXT.search(fold(raw.get(field) or ""))
                   for field in ("requirements", "job_description")):
                return role
    return None


TITLE_PAY = re.compile(
    r"(?:\d\s*(?:trieu|tr\b|usd\b|vnd\b|m\b|million\b|mil\b)|"
    r"[$€₫]\s*\d|\d[\d,.]*\s*[$€₫])"
)


def valid_salary_sample(row):
    return all(row.get(key) is not None for key in
               ("salary_min_vnd_month", "salary_max_vnd_month", "experience_years_min"))


def convert_tinix(record, timestamp, enrich=False, *, use_context=False, reviewed_role=None):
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
    if reviewed_role is not None:
        role = reviewed_role
    if use_context and not role:
        role = contextual_role(title, industry, raw)
    if enrich and not role:
        return None, "chức danh chưa xác định nhóm IT"
    if enrich and (not VN_PLACE.search(fold(location)) or FOREIGN_PLACE.search(fold(location))):
        return None, "địa điểm không xác định tại Việt Nam"
    if not role or not company or not location or fold(location) in {"khac", "remote", "toan quoc"}:
        return None, "thiếu vị trí, công ty hoặc địa điểm"
    if TITLE_PAY.search(normalized_title) or re.search(r"\b(?:digital marketing|marketing digital)\b", normalized_title):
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


def read_parquet(path, columns=PARQUET_COLUMNS):
    try:
        from pyarrow.parquet import ParquetFile
    except ImportError as error:
        raise SystemExit("Cần cài pyarrow để đọc Parquet: python3 -m pip install pyarrow") from error
    table = ParquetFile(path)
    offset = 0
    for batch in table.iter_batches(batch_size=8192, columns=columns):
        for index, row in enumerate(batch.to_pylist(), start=offset):
            yield {"row_idx": index, "row": row}
        offset += batch.num_rows


def records_from_inputs(pages, parquet, *, all_columns=False):
    for page in pages:
        with page.open(encoding="utf-8") as stream:
            yield from json.load(stream)["rows"]
    if parquet:
        if all_columns:
            yield from read_parquet(parquet, columns=None)
        else:
            yield from read_parquet(parquet)


def review_candidate(raw, row_index):
    """Keep corroborated IT signals for manual review without assigning a role."""
    title = raw.get("job_title") or ""
    company = raw.get("company_name") or ""
    location = raw.get("location") or ""
    normalized_title = fold(title)
    normalized_location = fold(location)
    if not title.strip() or not company.strip():
        return None
    if NON_SOFTWARE_TITLE.search(normalized_title) or EXCLUDED_OCCUPATIONS.search(normalized_title):
        return None
    if not VN_PLACE.search(normalized_location) or FOREIGN_PLACE.search(normalized_location):
        return None

    industry = raw.get("job_industry") or ""
    terms_by_field = {
        field: sorted(set(IT_SIGNALS.findall(fold(raw.get(field) or ""))))
        for field in ("job_title", "job_description", "requirements")
    }
    has_context = len(set(terms_by_field["job_description"]) | set(terms_by_field["requirements"])) >= 2
    if not has_it_industry(fold(industry)) and not has_context:
        return None

    evidence = {field: terms for field, terms in terms_by_field.items() if terms}
    for field, value in raw.items():
        if field not in terms_by_field and isinstance(value, str):
            terms = sorted(set(IT_SIGNALS.findall(fold(value))))
            if terms:
                evidence[field] = terms
    return {
        "job_id": str(raw["id"]), "title": title, "company": company, "location": location,
        "industry": industry, "year": raw["year"], "source_url": f"{VIEWER}?p={row_index // 100}",
        "evidence": evidence,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages", type=Path, nargs="*", help="Tệp JSON của Dataset Viewer")
    parser.add_argument("--parquet", type=Path, help="Tệp data.parquet của TiniX")
    parser.add_argument("--base", type=Path, default=Path("data/job-features.csv"))
    parser.add_argument("--holdout", type=Path, default=Path("data/job-board-holdout.csv"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--target", type=int, help="Tổng số dòng mục tiêu, bao gồm CSV hiện có")
    parser.add_argument("--enrich", action="store_true",
                        help="Lấy tin IT 2022–2026 ở Việt Nam, kể cả tin thiếu lương hoặc kinh nghiệm")
    parser.add_argument("--exclude-pattern", action="append", default=[], metavar="REGEX",
                        help="Bỏ tin có nội dung khớp regex trong bất kỳ cột nào. Có thể lặp lại.")
    parser.add_argument("--review", action="store_true",
                        help="Ghi nhóm tin có dấu hiệu IT nhưng chưa phân loại được vào tệp rà soát riêng")
    args = parser.parse_args()
    if args.review and not (args.enrich or args.target is not None):
        parser.error("--review cần --enrich hoặc --target")
    try:
        excluded_patterns = [re.compile(pattern, re.IGNORECASE) for pattern in args.exclude_pattern]
    except re.error as error:
        parser.error(f"Regex loại trừ không hợp lệ: {error}")

    enrich = args.enrich or args.target is not None
    outputs = [args.output_dir / name for name in ("job-features.csv", "job-board-holdout.csv")]
    inputs = {path.resolve() for path in (args.base, args.holdout)}
    if (args.enrich or args.review) and any(path.resolve() in inputs for path in outputs):
        parser.error("Cần thư mục xem trước khác thư mục dữ liệu đầu vào")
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
    accepted, review_rows, excluded = [], [], Counter()
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for record in records_from_inputs(
        args.pages, args.parquet, all_columns=args.review or bool(excluded_patterns)
    ):
        raw = record["row"]
        row, reason = convert_tinix(record, stamp, enrich=enrich, use_context=args.enrich)
        candidate = None
        if reason:
            if args.review and reason == "chức danh chưa xác định nhóm IT":
                candidate = review_candidate(raw, record["row_idx"])
            if not candidate:
                excluded[reason] += 1
                continue
        if excluded_patterns and any(
            pattern.search(value) for value in raw.values() if isinstance(value, str)
            for pattern in excluded_patterns
        ):
            excluded["khớp điều kiện loại trừ"] += 1
            continue
        if candidate:
            review_rows.append(candidate)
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
        if args.enrich:
            labeled = [row for row in accepted if valid_salary_sample(row)]
            size = len(labeled) // 5
            new_holdout = labeled[:size]
            holdout_ids = {row["job_id"] for row in new_holdout}
            train = [row for row in accepted if row["job_id"] not in holdout_ids]
        else:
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
    write_merged(outputs[0], base, train)
    write_merged(outputs[1], holdout, new_holdout)
    if args.enrich:
        write_merged(args.output_dir / "tinix-new-it.csv", [], train)
    if args.review:
        distinct = []
        for candidate in review_rows:
            title, _, city = key = content_key(candidate)
            if candidate["job_id"] in ids or key in keys or (title, city) in anonymous:
                continue
            ids.add(candidate["job_id"])
            keys.add(key)
            distinct.append(candidate)
        review_file = args.output_dir / "review-it-candidates.json"
        with review_file.open("w", encoding="utf-8") as stream:
            json.dump(distinct, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        print(f"Tin cần rà soát: {len(distinct)} ({review_file.name}).")
    print(f"TiniX: {len(train)} ghép vào CSV, {len(new_holdout)} giữ riêng. Tổng CSV: {len(base) + len(train)}.")
    print(f"Tin mới đủ điều kiện hồi quy: {sum(valid_salary_sample(row) for row in train)}")
    print(f"Bỏ qua: {dict(excluded)}")


if __name__ == "__main__":
    main()
