import re
import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
from cv_advice import quick_fixes, skills_to_learn

SKILLS = ("java", "docker", "kubernetes")
PATTERNS = {s: re.compile(rf"\b{s}\b") for s in SKILLS}
ALIASES = {s: s for s in SKILLS}
JOBS = pd.DataFrame({
    "role": ["Backend"] * 2,
    "skills": [["java", "mysql", "docker"], ["java", "docker", "redis"]],
    "salary_mid_trieu": [None, None],
    "experience_years_min": [None, None],
})


class AdviceTest(unittest.TestCase):
    def test_quick_fixes(self):
        fixes = quick_fixes("Projects\nDocker, k8s\nSkills\nJava", PATTERNS, ALIASES)
        texts = " | ".join(f["text"] for f in fixes)
        self.assertIn("docker", texts)
        self.assertIn('"Kubernetes"', texts)
        self.assertIn("mục Học vấn", texts)

    def test_learning_never_repeats_owned_skill(self):
        rows = skills_to_learn(JOBS, "Backend", ["java"])
        self.assertNotIn("java", [r["skill"] for r in rows])
        docker = rows[0]
        self.assertEqual((docker["skill"], docker["jobs"]), ("docker", 2))
        self.assertGreater(docker["gain"], 0)


if __name__ == "__main__":
    unittest.main()
