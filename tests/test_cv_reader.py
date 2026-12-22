import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
from cv_reader import experience_years, split_sections

TODAY = date(2026, 12, 1)


class CvReaderTest(unittest.TestCase):
    def years(self, text):
        return experience_years(text, TODAY)

    def test_ranges_skip_education_and_projects(self):
        cv = "HỌC VẤN\n2018 - 2022 Đại học\nKINH NGHIỆM LÀM VIỆC\n01/2023 - 12/2023\nDỰ ÁN\n2019 - 2021"
        self.assertEqual(self.years(cv), 1.0)

    def test_overlap_and_present(self):
        cv = "Work Experience\nJan 2025 - Present\n06/2025 – 12/2025"
        self.assertEqual(self.years(cv), 2.0)

    def test_stated_value_wins(self):
        self.assertEqual(self.years("3+ years of experience\nExperience\n2020 - 2021"), 3.0)

    def test_no_heading_ignores_school_dates(self):
        self.assertIsNone(self.years("Đại học Bách khoa\n2020 - 2024"))

    def test_sections(self):
        self.assertIn("Python", split_sections("Tên\nKỸ NĂNG:\nPython")["skills"])


if __name__ == "__main__":
    unittest.main()
