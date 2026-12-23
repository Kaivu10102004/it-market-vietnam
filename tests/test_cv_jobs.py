import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
from cv_jobs import recommend_jobs

JOBS = pd.DataFrame({
    "role": ["Backend"] * 4,
    "title": ["Junior", "Senior", "Junior", "Khác hẳn"],
    "company": ["A", "B", "A", "C"],
    "city": ["Hà Nội"] * 4,
    "level": ["Junior/Fresher", "Senior", "Junior/Fresher", "Không nêu"],
    "source_url": [None] * 4,
    "skills": [["java", "mysql", "docker"]] * 3 + [["php", "laravel", "vue.js"]],
    "experience_years_min": [1.0, None, 1.0, 1.0],
})


class RecommendTest(unittest.TestCase):
    def test_rank_dedup_and_explain(self):
        rows = recommend_jobs(JOBS, "Backend", ["java", "mysql"], years=1, city="Hà Nội")
        self.assertEqual([r["title"] for r in rows], ["Junior", "Senior"])
        self.assertEqual((rows[0]["matched"], rows[0]["missing"]), (["java", "mysql"], ["docker"]))


if __name__ == "__main__":
    unittest.main()
