from . import vietjobs
from .extract import extract_experience, normalize_skills
from .jd import extract_description


FEATURE_COLUMNS = (
    "job_id", "source", "source_url", "title", "role", "company", "location", "country",
    "skills", "nice_to_have_skills", "skills_basis",
    "experience_raw", "experience_years_min", "experience_years_max",
    "salary_raw", "salary_min", "salary_max", "salary_currency", "salary_period",
    "salary_min_vnd_month", "salary_max_vnd_month",
    "posted_at", "collected_at",
)


def archive_rows(jobs):
    remaining = {str(job["job_id"]): job for job in jobs if job["source"] == vietjobs.LABEL}
    if not remaining or not vietjobs.PATH.is_file():
        return {}
    rows = {}
    for raw in vietjobs.read_snapshot(lambda: None):
        identifier = vietjobs.job_id(raw["job_title"] or "", raw["location"] or "",
                                    raw["description"] or "", raw.get("requirements_text") or "")
        job = remaining.get(identifier)
        if job is None:
            continue
        rows.setdefault(identifier, raw)
        salary = vietjobs.monthly_salary(raw.get("salary")) or {}
        matches_salary = all(job.get("salary_" + field) == salary.get(field)
                             for field in ("min", "max", "currency", "period"))
        if matches_salary and (raw.get("experience_required") or None) == job.get("experience_raw"):
            rows[identifier] = raw
            del remaining[identifier]
            if not remaining:
                break
    return rows


def extract_features(jobs):
    archive = archive_rows(jobs)
    for job in jobs:
        row = {field: job.get(field) for field in FEATURE_COLUMNS}
        row["skills"] = normalize_skills(row["skills"])
        row["nice_to_have_skills"] = normalize_skills(row["nice_to_have_skills"])
        if row["skills"]:
            row["skills_basis"] = "stored"
        if job["source"] == vietjobs.LABEL and (raw := archive.get(str(job["job_id"]))):
            row["country"] = raw["country"]
            row["salary_raw"] = raw.get("salary")
            row["experience_raw"] = raw.get("experience_required") or row["experience_raw"]
            if row["skills"]:
                row["skills_basis"] = "vietjobs_skill_field"
            else:
                requirements = raw.get("requirements_text") or ""
                row["skills"] = extract_description(requirements)["key_skills"]
                if row["skills"]:
                    row["skills_basis"] = "requirements_keywords"
                elif row["role"]:
                    row["skills"] = extract_description(raw["description"])["key_skills"]
                    if row["skills"]:
                        row["skills_basis"] = "description_keywords"
        lower, upper = extract_experience(row["experience_raw"])
        if lower is not None or upper is not None:
            row["experience_years_min"], row["experience_years_max"] = lower, upper
        yield row
