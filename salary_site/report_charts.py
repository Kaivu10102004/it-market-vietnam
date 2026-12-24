"""Tổng hợp dữ liệu cho các biểu đồ báo cáo."""
from collections import Counter

import pandas as pd

from preprocess import EXP_ORDER

SOURCES = ("VietJobs 2025", "Tool cào 2026", "Vn-IT-Job", "JobsGO / CareerViet / 123job", "TiniX 2022–2026")
SALARY_EDGES = (0, 10, 20, 30, 40, 50, 60, 70)
EXP_LABELS = {
    "0 năm": "0 năm", "<2 năm": "Dưới 2 năm¹",
    "2–3 năm": "Từ 2 đến dưới 4 năm", "4+ năm": "Từ 4 năm",
}


def skill_chart(jobs, role):
    sample = jobs[jobs.role.eq(role)] if role else jobs
    skills = sample[["skills", "source_group"]].explode("skills")
    totals = skills.skills.value_counts().head(8)
    breakdown = Counter(zip(skills.skills, skills.source_group))
    size = len(sample)
    peak = int(totals.max()) if not totals.empty else 1
    rows = []
    for skill, count in totals.items():
        rows.append({
            "label": skill, "count": int(count), "rate": count / size * 100,
            "segments": [{"count": breakdown[skill, source], "width": breakdown[skill, source] / peak * 100}
                         for source in SOURCES],
        })
    return size, rows


def salary_charts(training_data):
    salary = training_data.salary_mid_trieu
    bands = pd.cut(salary, [*SALARY_EDGES, float("inf")], right=False)
    counts = bands.value_counts(sort=False)
    histogram = []
    for interval, count in counts.items():
        label = (f"{int(interval.left)}–<{int(interval.right)}"
                 if interval.right != float("inf") else f"≥{int(interval.left)}")
        histogram.append({"label": label, "value": int(count)})
    grouped = training_data.groupby("exp_bucket", observed=True).salary_mid_trieu.agg(["median", "size"])
    experience = [{"label": EXP_LABELS[bucket], "value": float(grouped.at[bucket, "median"]),
                   "count": int(grouped.at[bucket, "size"])}
                  for bucket in EXP_ORDER if bucket in EXP_LABELS and bucket in grouped.index]
    return histogram, experience


def model_chart(results_dir):
    path = results_dir / "extended" / "test.csv"
    if not path.is_file():
        path = results_dir / "test_title.csv"
    if not path.is_file():
        return []
    results = pd.read_csv(path).rename(columns={"model": "Mô hình"}).sort_values("MAE")
    results["Mô hình"] = results["Mô hình"].replace({"Baseline (luôn đoán trung vị)": "Dự đoán trung vị"})
    return [{"label": label, "value": float(mae), "selected": key == ("stack" if "stack" in results.key.values else "rf")}
            for label, mae, key in zip(results["Mô hình"], results.MAE, results.key)]
