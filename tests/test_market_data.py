import csv
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from it_market import extract, features, jd, vietjobs
from it_market.history import History, FAILURE_TTL, RESULT_TTL
from it_market.storage import write_csv


class ExtractionTest(unittest.TestCase):
    def test_role_priority_and_non_it_titles(self):
        for title, role in [("Kỹ sư dữ liệu", "Data / AI"), ("React Native Developer", "Mobile"),
                            ("Kiểm thử phần mềm", "QA / Testing"), ("Sales phần mềm", None),
                            ("Nhân viên bán hàng", None)]:
            with self.subTest(title=title):
                self.assertEqual(extract.extract_role(title), role)

    def test_skill_order_aliases_and_noisy_values(self):
        self.assertEqual(extract.normalize_skills([" JS ", None, "javascript", "", "Power BI", "K8s"]),
                         ["javascript", "kubernetes", "power-bi"])
        self.assertEqual(extract.normalize_skills("Java"), [])

    def test_experience_units_and_unknown_bounds(self):
        for raw, expected in [
            (None, (None, None)), ("Không yêu cầu", (0, None)), ("6–18 tháng", (0.5, 1.5)),
            ("1,5 năm", (1.5, 1.5)), ("Dưới 2 năm", (None, 2)), ("3+ years", (3, None)),
            ("at least two years working in IT", (2, None)), ("5-2 years", (None, None)),
            ("2024 graduates", (None, None)), ("3 years warranty", (None, None)),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(extract.extract_experience(raw), expected)

    def test_salary_notation_and_conversion(self):
        for raw, bounds in [
            ("Lương 10,5–15 triệu/tháng", (10_500_000, 15_000_000)),
            ("Tối đa 20.000.000 VND/tháng", (None, 20_000_000)),
            ("Từ 240 triệu/năm", (20_000_000, None)),
            ("$1,500/month", (None, None)), ("100000 VND/giờ", (None, None)),
        ]:
            with self.subTest(raw=raw):
                salary = extract.parse_listed_salary(raw)
                self.assertIsNotNone(salary)
                self.assertEqual(extract.normalize_salary(salary), bounds)

    def test_salary_rejects_ambiguous_or_invalid_numbers(self):
        for raw in ["10-12", "0 VND", "20-10 triệu", "1.2.3 VND", "Thỏa thuận"]:
            self.assertIsNone(extract.parse_listed_salary(raw), raw)
        for low, high in [(True, float("inf")), (20, 10), (0, -1)]:
            self.assertEqual(extract.normalize_salary(dict(currency="VND", period="month", min=low, max=high)),
                             (None, None))

    def test_description_extracts_only_supported_evidence(self):
        result = jd.extract_description("<p>JavaScript &amp; C++<br>React Native</p>"
                                        "<li>2 years of professional experience</li>Lương 15-20 triệu/tháng")
        self.assertEqual(result["key_skills"], ["c++", "javascript", "react-native"])
        self.assertEqual(extract.extract_experience(result["years_of_experience"]), (2, 2))
        self.assertEqual(result["salary"]["min"], 15_000_000)
        self.assertIsNone(jd.extract_description("Founded 5 years ago")["years_of_experience"])

    def test_salary_in_description(self):
        for text in ("salary 200/month", "salary USD 200 VND/month", "salary 20-10 triệu/tháng",
                     "salary 1.2.3 VND/month"):
            self.assertIsNone(jd.find_salary(text))
        self.assertIsNone(jd.find_salary("salary up to $1,200/month")["min"])
        self.assertIsNone(jd.find_salary("salary from 1200 USD/year")["max"])


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.history = self.enterContext(History.open(self.root / "data.sqlite"))

    def test_newest_result_wins_and_source_is_part_of_key(self):
        row = dict(job_id=1, title="Bản mới")
        self.assertTrue(self.history.record("a", row, "2026-02-01"))
        self.assertFalse(self.history.record("a", dict(row, title="Cũ"), "2026-01-01"))
        self.assertTrue(self.history.record("b", row, "2026-02-01"))
        self.assertEqual(list(self.history.jobs()), [row, row])
        self.assertFalse(self.history.record("a", dict(row, title="Updated"), "2026-03-01"))
        self.assertEqual(next(self.history.jobs())["title"], "Updated")

    def test_cache_success_and_failure_expire_at_different_times(self):
        postings = {"1": "first", "2": "second"}
        with patch("it_market.history.time", return_value=100):
            self.history.save_gemini_batch("a", postings, {"1": {"title": "Developer"}})
            self.assertEqual(self.history.gemini_check("a", "2", "second"), (100, None, True))
            self.assertEqual(self.history.gemini_check("a", "1", "changed"), (None, None, False))
        with patch("it_market.history.time", return_value=100 + FAILURE_TTL):
            self.assertEqual(self.history.gemini_check("a", "2", "second"), (100, None, False))
            self.assertEqual(self.history.gemini_check("a", "1", "first")[1]["title"], "Developer")
        with patch("it_market.history.time", return_value=100 + RESULT_TTL):
            self.assertEqual(self.history.gemini_check("a", "1", "first"), (100, None, False))

    def test_failed_export_preserves_previous_csv_and_cleans_temporary_file(self):
        path = self.root / "out" / "jobs.csv"
        row = dict(job_id="1", title="Kỹ sư", skills=["c++"], nice_to_have_skills=[])
        write_csv(path, [row])
        before = path.read_bytes()
        with self.assertRaises(ValueError):
            write_csv(path, [row, dict(row, invalid_field=1)])
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(path.parent.iterdir()), [path])
        saved = next(csv.DictReader(io.StringIO(before.decode("utf-8-sig"))))
        self.assertEqual((saved["title"], json.loads(saved["skills"])), ("Kỹ sư", row["skills"]))

    def test_snapshot_fallback_and_precedence(self):
        path = self.root / "snapshot.csv"
        path.write_text("job_title,country,category,location,description,requirements_text,salary,experience_required\n"
                        "Backend,Việt Nam,IT,HN,Python,Docker,10 triệu,6 tháng\n", encoding="utf-8")
        job = dict(job_id=vietjobs.job_id("backend", "HN", "Python", "Docker"), source=vietjobs.LABEL,
                   role="Backend", salary_currency="VND", salary_period="month",
                   salary_min=10_000_000, salary_max=10_000_000, experience_raw="6 tháng")
        with patch.object(vietjobs, "PATH", path):
            row, stored = features.extract_features([job, dict(job, skills=["JS"])])
        self.assertEqual((row["skills"], row["skills_basis"], row["experience_years_min"]),
                         (["docker"], "requirements_keywords", 0.5))
        self.assertEqual((stored["skills"], stored["skills_basis"]), (["javascript"], "vietjobs_skill_field"))

    def test_vietjobs_category_and_skill_field(self):
        self.assertEqual(vietjobs.classify("MLOps", vietjobs.IT_CATEGORY), "Data / AI")
        self.assertIsNone(vietjobs.classify("Sales phần mềm", vietjobs.IT_CATEGORY))
        self.assertIsNone(vietjobs.classify("Kế toán", "other"))
        self.assertEqual(vietjobs.classify("Backend Developer", "other"), "Backend")
        self.assertEqual(vietjobs.skills("['JS', 'js']"), ["javascript"])
        self.assertEqual(vietjobs.skills("bad input"), [])
        self.assertEqual(vietjobs.skills(None), [])

    def test_snapshot_rejects_missing_columns_and_incomplete_download(self):
        path = self.root / "source.csv"
        with patch.object(vietjobs, "PATH", path), patch.object(vietjobs, "urlopen", return_value=io.BytesIO(b"partial")):
            with self.assertRaisesRegex(ValueError, "không khớp"):
                vietjobs.snapshot_file(lambda: None)
            self.assertFalse(path.exists())
            path.write_text("job_title\nBackend")
            with self.assertRaisesRegex(ValueError, "thiếu"):
                list(vietjobs.read_snapshot(lambda: None))
