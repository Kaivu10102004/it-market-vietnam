"""Rà soát danh sách tin TiniX bằng chức danh và nội dung tuyển dụng."""

import argparse
import json
import re
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from .extract import fold
from .features import FEATURE_COLUMNS
from .import_board_jobs import content_key, read_csv, write_merged
from .import_tinix_jobs import (
    EXCLUDED_OCCUPATIONS, NON_SOFTWARE_TITLE, convert_tinix, read_parquet, valid_salary_sample,
)

NON_IT_SUBROLE = re.compile(r"\b(?:key account|account manager|customer service|graphic designer)\b")


# Mỗi nhóm cần đồng thời khớp chức danh và bằng chứng từ nội dung tin.
ROLE_RULES = tuple(
    (role, re.compile(rf"\b(?:{title})\b"), re.compile(rf"\b(?:{evidence})\b"))
    for role, title, evidence in (
        ("QA / Testing",
         r"qa|qc|tester|automation test(?:ing)?|kiem thu",
         r"kiem thu phan mem|software testing|kiem thu ung dung|selenium|cypress|playwright|appium|"
         r"test api|kiem thu api|postman"),
        ("Business Analysis",
         r"business analyst|phan tich nghiep vu|phan tich yeu cau phan mem|it business analyst",
         r"software development|phat trien phan mem|yeu cau phan mem|yeu cau he thong|"
         r"kiem thu phan mem|sql|bpmn|uml|rest(?:ful)? api|tich hop api|jira|user stories"),
        ("Security",
         r"bao mat mang|bao mat he thong|an toan bao mat|soc analyst|pentest(?:er)?|"
         r"ky su [^,]{0,30}bao mat",
         r"firewall|tuong lua|tcp/ip|cybersecurity|siem|soc|quan tri mang|an toan thong tin"),
        ("Data / AI",
         r"khoa hoc du lieu|quan tri du lieu|quan ly co so du lieu|business intelligence|"
         r"phan tich nghiep vu du lieu|ky su(?:/chuyen gia)? ai|ai engineer|gis data technician",
         r"sql|python|postgresql|hadoop|spark|etl|power bi|machine learning|deep learning"),
        ("Enterprise Applications",
         r"ky thuat sap|trien khai (?:he thong )?(?:erp|sap|odoo)|"
         r"(?:erp|sap|odoo) (?:engineer|developer|functional consultant|project manager)",
         r"sap|erp|odoo|abap|sql|phan mem"),
        ("IT Operations",
         r"network engineer|system engineer|senior it engineer|ky su he thong|quan tri mang|"
         r"quan tri it|ky thuat ict|ky thuat it|ky thuat - it|ky thuat \(it\)|"
         r"tich hop he thong|application support engineer|help desk technician|"
         r"ky su cntt|cntt tu dong hoa",
         r"linux|tcp/ip|router|firewall|windows server|active directory|quan tri mang|"
         r"quan tri he thong|kubernetes|java|golang|sql|mes"),
        ("Software Engineering",
         r"ky thuat phan mem|code web|ky su phat trien ung dung|"
         r"solutions? architect|technical lead|tech leader|chuyen gia python|"
         r"lap trinh vien|lap trinh ung dung",
         r"lap trinh|software development|python|java|golang|javascript|typescript|"
         r"backend|frontend|gitlab|github|spring boot|docker"),
        ("IT Project Management",
         r"quan ly du an so hoa|quan ly du an phan mem|project manager \(salesforce",
         r"agile|scrum|jira|salesforce|phat trien phan mem|github|kiem thu phan mem"),
        ("UI / UX",
         r"product designer|thiet ke giao dien|thiet ke trai nghiem nguoi dung",
         r"figma|wireframe|user research|usability test|lo trinh nguoi dung|design system"),
    )
)


def classify_reviewed(raw):
    title = fold(raw.get("job_title") or "")
    if NON_SOFTWARE_TITLE.search(title) or EXCLUDED_OCCUPATIONS.search(title) or NON_IT_SUBROLE.search(title):
        return None
    context = fold(" ".join(raw.get(field) or "" for field in ("requirements", "job_description")))
    for role, title_rule, evidence_rule in ROLE_RULES:
        if title_rule.search(title) and evidence_rule.search(context):
            return role
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--parquet", type=Path, required=True)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--holdout", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--exclude-pattern", action="append", default=[], metavar="REGEX")
    args = parser.parse_args()
    features = args.output_dir / "job-features.csv"
    holdout = args.output_dir / "job-board-holdout.csv"
    if {features.resolve(), holdout.resolve()} & {args.base.resolve(), args.holdout.resolve()}:
        parser.error("Chọn thư mục đầu ra khác hai CSV đầu vào.")
    try:
        excluded = [re.compile(pattern, re.IGNORECASE) for pattern in args.exclude_pattern]
    except re.error as error:
        parser.error(f"Regex loại trừ không hợp lệ: {error}")

    with args.review.open(encoding="utf-8") as stream:
        review_rows = json.load(stream)
    review_by_id = {row["job_id"]: row for row in review_rows}
    base = read_csv(args.base, set(FEATURE_COLUMNS))
    prior_holdout = read_csv(args.holdout, set(FEATURE_COLUMNS))
    existing = base + prior_holdout
    ids = {row["job_id"] for row in existing if row["source"].startswith("TiniX ")}
    keys = {content_key(row) for row in existing}
    anonymous = {(title, city) for title, company, city in keys if not company}
    accepted = []
    skipped = Counter()
    matched_ids = set()
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for record in read_parquet(args.parquet, columns=None):
        raw = record["row"]
        job_id = str(raw["id"])
        if job_id not in review_by_id:
            continue
        matched_ids.add(job_id)
        role = classify_reviewed(raw)
        if not role:
            skipped["chưa đủ căn cứ"] += 1
            continue
        if excluded and any(pattern.search(value) for value in raw.values()
                            if isinstance(value, str) for pattern in excluded):
            skipped["khớp điều kiện loại trừ"] += 1
            continue
        row, reason = convert_tinix(record, timestamp, enrich=True, reviewed_role=role)
        if reason:
            skipped[reason] += 1
            continue
        title, _, city = key = content_key(row)
        if job_id in ids or key in keys or (title, city) in anonymous:
            skipped["trùng"] += 1
            continue
        ids.add(job_id)
        keys.add(key)
        accepted.append(row)

    missing = review_by_id.keys() - matched_ids
    if missing:
        raise SystemExit(f"Không tìm thấy {len(missing)} ID trong bản Parquet, kiểm tra phiên bản nguồn.")

    accepted.sort(key=lambda row: sha256(row["job_id"].encode()).digest())
    labeled = [row for row in accepted if valid_salary_sample(row)]
    new_holdout = labeled[:len(labeled) // 5]
    holdout_ids = {row["job_id"] for row in new_holdout}
    additions = [row for row in accepted if row["job_id"] not in holdout_ids]
    accepted_ids = {row["job_id"] for row in accepted}

    write_merged(features, base, additions)
    write_merged(holdout, prior_holdout, new_holdout)
    write_merged(args.output_dir / "reviewed-it-additions.csv", [], additions)
    with (args.output_dir / "review-it-remaining.json").open("w", encoding="utf-8") as stream:
        json.dump([row for row in review_rows if row["job_id"] not in accepted_ids],
                  stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({
        "reviewed": len(review_rows), "added": len(additions), "new_holdout": len(new_holdout),
        "labeled_additions": len(labeled) - len(new_holdout),
        "roles": dict(Counter(row["role"] for row in additions)), "skipped": dict(skipped),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
