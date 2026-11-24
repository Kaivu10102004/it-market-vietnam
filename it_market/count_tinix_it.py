"""Đếm tin liên quan đến IT trong tệp TiniX Parquet hoặc JSON từ Dataset Viewer."""

import argparse
import json
from collections import Counter
from pathlib import Path

from .extract import fold
from .import_tinix_jobs import enriched_role, has_it_industry, read_parquet, records_from_inputs
from .jd import IT_SIGNALS




def matching_columns(row, title, industry, role, labeled_it, column_counts):
    """Record how many rows show an IT signal in each column."""
    matched = False
    for column, value in row.items():
        column_counts.setdefault(column, 0)
        if column == "job_title":
            signal = role or IT_SIGNALS.search(title)
        elif column == "job_industry":
            signal = labeled_it or IT_SIGNALS.search(industry)
        else:
            signal = isinstance(value, str) and IT_SIGNALS.search(fold(value))
        if signal:
            column_counts[column] += 1
            matched = True
    return matched


def summarize(records, all_columns=False):
    """Count source industry labels and recognized roles separately."""
    total = industry_count = role_count = overlap = all_column_count = 0
    roles = Counter()
    column_counts = Counter()
    for record in records:
        row = record["row"]
        title = row.get("job_title") or ""
        industry = fold(row.get("job_industry") or "")
        labeled_it = has_it_industry(industry)
        role = enriched_role(title, industry)
        total += 1
        industry_count += labeled_it
        if role:
            roles[role] += 1
            role_count += 1
            overlap += labeled_it
        if all_columns and matching_columns(row, fold(title), industry, role, labeled_it, column_counts):
            all_column_count += 1

    candidate_count = industry_count + role_count - overlap
    summary = {
        "total_records": total,
        "it_industry_records": industry_count,
        "recognized_it_roles": role_count,
        "matched_both": overlap,
        "it_candidate_records": candidate_count,
        "role_counts": dict(roles.most_common()),
    }
    if all_columns:
        summary.update(
            columns_scanned=len(column_counts),
            rows_with_any_it_signal=all_column_count,
            additional_signal_records=all_column_count - candidate_count,
            rows_with_it_signal_by_column=dict(column_counts),
        )
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Tệp TiniX .parquet hoặc Dataset Viewer .json")
    parser.add_argument(
        "--all-columns", action="store_true",
        help="Quét từ khóa IT trong mọi cột và đếm số dòng có tín hiệu theo từng cột.",
    )
    args = parser.parse_args()
    if not args.input.is_file():
        parser.error(f"Không tìm thấy tệp: {args.input}")
    suffix = args.input.suffix.lower()
    if suffix == ".json":
        records = records_from_inputs([args.input], None)
    elif suffix == ".parquet":
        records = read_parquet(args.input, columns=None) if args.all_columns else read_parquet(args.input)
    else:
        parser.error("Chỉ hỗ trợ tệp .parquet hoặc .json.")
    print(json.dumps(summarize(records, all_columns=args.all_columns), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
