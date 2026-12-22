"""So hồ sơ CV với thị trường của một nhóm vị trí.

Chạy thử:  python analysis/cv_analysis.py "Backend" java,mysql,docker
"""
import sys
from collections import Counter

from preprocess import DEFAULT_CSV, run_pipeline

# Cách viết trùng nghĩa còn sót trong dữ liệu, gộp ở cả tin tuyển dụng lẫn CV.
SAME = {"css3": "css", "microservice": "microservices", "google-cloud": "gcp"}
SMALL_SAMPLE = 30


def canonical(skills):
    return {SAME.get(s, s) for s in skills}


def quantiles(series):
    """Tứ phân vị kèm số tin làm mẫu; None nếu không có dữ liệu."""
    values = series.dropna()
    if values.empty:
        return None
    p25, p50, p75 = (round(float(v), 1) for v in values.quantile([0.25, 0.5, 0.75]))
    return {"n": len(values), "p25": p25, "median": p50, "p75": p75}


def analyze_market(jobs, role, skills, top=15):
    """jobs: DataFrame đã qua run_pipeline. Tỷ lệ kỹ năng tính trên các tin có ghi kỹ năng."""
    group = jobs[jobs.role == role]
    listed = [canonical(s) for s in group.skills if len(s)]
    counts = Counter(s for job in listed for s in job)
    have = canonical(skills)
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:top]
    table = [{"skill": s, "jobs": n, "share": round(n / len(listed), 3), "have": s in have}
             for s, n in ranked]
    total = sum(row["jobs"] for row in table)
    return {
        "role": role,
        "jobs": len(group),
        "skill_jobs": len(listed),
        "small_sample": len(listed) < SMALL_SAMPLE,
        "top_skills": table,
        "matched": [row["skill"] for row in table if row["have"]],
        "missing": [row["skill"] for row in table if not row["have"]],
        # Độ phủ có trọng số: kỹ năng càng hay được yêu cầu càng nặng.
        "coverage": round(sum(row["jobs"] for row in table if row["have"]) / total, 3) if total else None,
        "salary": quantiles(group.salary_mid_trieu),
        "experience": quantiles(group.experience_years_min),
    }


def main(argv):
    import pandas as pd

    jobs, _ = run_pipeline(pd.read_csv(DEFAULT_CSV))
    jobs = jobs[jobs.is_it]
    roles = sorted(jobs.role.unique())
    if not argv or argv[0] not in roles:
        sys.exit("Cách dùng: cv_analysis.py VỊ_TRÍ kỹ_năng,kỹ_năng\nVị trí: " + ", ".join(roles))
    skills = argv[1].lower().split(",") if len(argv) > 1 else []
    report = analyze_market(jobs, argv[0], [s.strip() for s in skills])
    print(f"{report['role']}: {report['jobs']} tin ({report['skill_jobs']} tin có kỹ năng)")
    for row in report["top_skills"]:
        print(f"  [{'x' if row['have'] else ' '}] {row['skill']:<20} {row['share']:.0%}")
    print("Độ phủ:", f"{report['coverage']:.0%}" if report["coverage"] is not None else "không có dữ liệu")
    print("Lương (triệu/tháng):", report["salary"])
    print("Kinh nghiệm tối thiểu (năm):", report["experience"])


if __name__ == "__main__":
    main(sys.argv[1:])
