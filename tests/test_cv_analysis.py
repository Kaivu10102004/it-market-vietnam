import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
from cv_analysis import analyze_market

JOBS = pd.DataFrame({
    "role": ["Backend"] * 3 + ["Frontend"],
    "skills": [["java", "microservice"], ["java"], [], ["react"]],
    "salary_mid_trieu": [20.0, 30.0, None, 15.0],
    "experience_years_min": [1.0, 3.0, 2.0, None],
})


class MarketTest(unittest.TestCase):
    def test_coverage_and_missing(self):
        report = analyze_market(JOBS, "Backend", ["java"])
        self.assertEqual((report["jobs"], report["skill_jobs"]), (3, 2))
        self.assertEqual(report["missing"], ["microservices"])
        self.assertEqual(report["coverage"], 0.667)
        self.assertEqual(report["salary"]["median"], 25.0)

    def test_unknown_role(self):
        report = analyze_market(JOBS, "Security", ["java"])
        self.assertIsNone(report["coverage"])
        self.assertIsNone(report["salary"])


if __name__ == "__main__":
    unittest.main()
