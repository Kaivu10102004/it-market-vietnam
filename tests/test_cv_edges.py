import re
import sys
import unittest
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
from cv_advice import fixes_from, skills_to_learn
from cv_analysis import analyze_market
from cv_jobs import recommend_jobs
from cv_reader import RoleSuggester, experience_years, find_skills
from cv_score import presentation_from, skill_score


def postings(skills):
    return pd.DataFrame({
        "role": "Backend", "skills": skills, "experience_years_min": 2,
        "salary_mid_trieu": 20, "title": [f"Dev {i}" for i in range(len(skills))],
        "company": "A", "city": "Hà Nội", "level": "Senior", "source_url": None,
    })


class ReaderEdgeTest(unittest.TestCase):
    def test_calendar_boundaries(self):
        for text, expected in [
            ("2,5 năm kinh nghiệm", 2.5),
            ("01/2026 - 12/2027", 0.5),
            ("01/2027 - 02/2027", None),
            ("2025 - 2023", None),
            ("01/2024 - 06/2024\n01/2025 - 06/2025", 1),
            ("01/2024 - 12/2024\n02/2024 - 03/2024", 1),
        ]:
            with self.subTest(text=text):
                self.assertEqual(experience_years("Experience\n" + text, date(2026, 6, 1)), expected)

    def test_ambiguous_terms_only_count_in_skills_section(self):
        aliases = {"go": "go", "java": "java", "html/css": ["html", "css"]}
        patterns = {s: re.compile(rf"\b{s}\b") for s in aliases}
        text = "Projects\nGo to market, JavaScript\nSkills\nHTML/CSS"
        self.assertEqual(find_skills(text, patterns, aliases), {"html", "css"})
        self.assertEqual(find_skills(text + ", Go", patterns, aliases), {"html", "css", "go"})

    def test_ignore_universal_and_unknown_terms_prioritize_title(self):
        jobs = pd.DataFrame({"role": ["Backend", "Frontend"],
                             "skills": [["git", "java"], ["git", "react"]]})
        model = RoleSuggester(jobs)
        self.assertEqual(model.rank(["git", "unknown"]), [])
        self.assertEqual(model.rank(["java", "java"]), ["Backend"])
        self.assertEqual(model.rank(["java"], "Frontend", top=1), ["Frontend"])


class RankingTest(unittest.TestCase):
    def test_best_fifth_averages_two_jobs_and_ignores_repetition(self):
        jobs = postings([["java", "sql", "git"], ["java", "sql", "docker"]]
                        + [["php", "redis", "mysql"]] * 8)
        for skills in (["java", "sql", "git"], ["java", "sql", "git", "git"]):
            result = skill_score(jobs, "Backend", skills)
            self.assertEqual((result["coverage"], result["points"]), (0.833, 41.7))

    def test_aliases_count_once_and_small_sample_boundary(self):
        jobs = postings([["css3", "css", "react"]] * 30 + [[]])
        report = analyze_market(jobs, "Backend", ["css3"])
        self.assertEqual(report["matched"], ["css"])
        self.assertEqual(report["coverage"], 0.5)
        self.assertFalse(report["small_sample"])
        self.assertTrue(analyze_market(jobs.iloc[1:], "Backend", [])["small_sample"])

    def test_new_matches_cross_threshold_and_exclude_alias(self):
        jobs = postings([["microservices", "java", "docker"]] * 2)
        skills = ["microservice", "java"]
        rows = skills_to_learn(jobs, "Backend", skills)
        self.assertEqual([r["skill"] for r in rows], ["docker"])
        self.assertEqual((rows[0]["new_matches"], rows[0]["gain"]), (2, 16.7))
        self.assertEqual(skills, ["microservice", "java"])

    def test_full_presentation_caps_metrics_and_needs_no_fix(self):
        facts = dict(contact=True, education=True, experience=True, projects=True,
                     skills=True, link=True, metric_lines=12, unlisted=[], short_forms=[])
        self.assertEqual(presentation_from(facts)["points"], 25)
        self.assertEqual(fixes_from(facts), [])

    def test_city_bonus_experience_penalty_and_level_fallback(self):
        jobs = postings([["java", "sql", "git"]] * 3)
        jobs["experience_years_min"] = [2, 2, None]
        jobs.loc[0, "city"] = "Đà Nẵng"
        rows = recommend_jobs(jobs, "Backend", ["java", "sql"], 2, "Hà Nội")
        self.assertEqual([(r["title"], r["score"]) for r in rows],
                         [("Dev 1", 65), ("Dev 0", 55), ("Dev 2", 55)])
        self.assertEqual(rows[-1]["required_years"], 3)
        self.assertEqual(rows[-1]["url"], "")
        self.assertEqual(recommend_jobs(jobs, "Backend", ["php"]), [])
