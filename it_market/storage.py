import csv
import json
from pathlib import Path
from tempfile import NamedTemporaryFile


CSV_COLUMNS = (
    "job_id", "source", "source_url", "title", "role", "company", "location", "city", "seniority",
    "employment_type", "workplace_type", "skills", "nice_to_have_skills", "experience_raw",
    "experience_years_min", "experience_years_max", "salary_min", "salary_max", "salary_currency",
    "salary_period", "salary_min_vnd_month", "salary_max_vnd_month", "posted_at", "collected_at",
)


def write_csv(path, jobs, columns=CSV_COLUMNS):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8-sig", newline="", dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            writer = csv.DictWriter(file, fieldnames=columns)
            writer.writeheader()
            for record in jobs:
                row = record.copy()
                for column in ("skills", "nice_to_have_skills"):
                    row[column] = json.dumps(row[column], ensure_ascii=False)
                writer.writerow(row)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
