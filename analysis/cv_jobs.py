"""Gợi ý tin tương tự với hồ sơ CV. Dữ liệu là tin lịch sử, không khẳng định còn tuyển."""
import pandas as pd

from cv_analysis import canonical
from cv_score import match_jobs

SKILL_WEIGHT, EXPERIENCE_WEIGHT, CITY_WEIGHT = 70, 20, 10
# Số năm ngầm hiểu theo cấp bậc khi tin không ghi yêu cầu.
LEVEL_YEARS = {"Intern": 0, "Junior/Fresher": 0, "Senior": 3, "Lead/Manager": 5}


def _experience_fit(years, required):
    """1 nếu đủ năm, giảm dần và bằng 0 khi thiếu từ 2 năm; 0.5 nếu chưa biết."""
    if years is None or pd.isna(required):
        return 0.5
    return max(0.0, 1 - max(0.0, required - years) / 2)


def _text(value):
    return "" if pd.isna(value) else str(value)


def recommend_jobs(jobs, role, skills, years=None, city="", top=5):
    have = canonical(skills)
    results, seen = [], set()
    for index in match_jobs(jobs, role, skills).index:
        job = jobs.loc[index]
        wanted = canonical(job.skills)
        matched = sorted(wanted & have)
        if not matched:
            continue
        required = job.experience_years_min
        if pd.isna(required):
            required = LEVEL_YEARS.get(job.level, required)
        # Cộng 1 vào mẫu số để tin ghi ít kỹ năng không dễ dàng đứng đầu.
        score = (SKILL_WEIGHT * len(matched) / (len(wanted) + 1)
                 + EXPERIENCE_WEIGHT * _experience_fit(years, required)
                 + CITY_WEIGHT * (0.5 if not city else float(job.city == city)))
        results.append({
            "title": _text(job.title), "company": _text(job.company), "city": _text(job.city),
            "url": _text(job.source_url), "required_years": None if pd.isna(required) else float(required),
            "matched": matched, "missing": sorted(wanted - have), "score": round(score, 1),
        })
    results.sort(key=lambda r: (-r["score"], -len(r["matched"]), r["title"]))
    unique = []
    for row in results:
        key = (row["title"].strip().lower(), row["company"].strip().lower())
        if key not in seen:
            seen.add(key)
            unique.append(row)
    return unique[:top]
