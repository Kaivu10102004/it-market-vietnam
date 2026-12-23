import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
from cv_score import experience_score, presentation_score, score_cv, skill_score

JOBS = pd.DataFrame({
    "role": ["Backend"] * 4,
    "skills": [["java", "mysql", "docker"], ["python", "django", "redis"], ["java"], []],
    "experience_years_min": [1.0, 3.0, 2.0, None],
})
CV = """Nguyen Van A - a@example.com
github.com/nva
Kinh nghiệm
03/2024 - nay
Giảm 40% thời gian phản hồi
Kỹ năng
Java, MySQL
"""


class ScoreTest(unittest.TestCase):
    def test_skills_use_best_jobs_and_skip_short_ones(self):
        part = skill_score(JOBS, "Backend", ["java", "mysql", "docker"])
        self.assertEqual((part["jobs"], part["points"]), (2, 50.0))

    def test_experience(self):
        self.assertEqual(experience_score(JOBS, "Backend", 2)["points"], 16.7)
        self.assertEqual(experience_score(JOBS, "Backend", None)["points"], 0.0)

    def test_presentation(self):
        checks = presentation_score(CV)["checks"]
        self.assertEqual((checks["contact"], checks["link"], checks["metrics"]), (3, 4, 1.3))
        self.assertEqual((checks["education"], checks["skills"]), (0, 4))

    def test_dates_are_not_metrics(self):
        self.assertEqual(presentation_score("Dự án\n03/2024 - 05/2025\nPython 3.11")["metric_lines"], 0)

    def test_total_and_empty_role(self):
        self.assertEqual(score_cv(JOBS, "Security", ["java"], 2, "")["total"], 0)


if __name__ == "__main__":
    unittest.main()
