import csv
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from it_market import import_board_jobs as board, import_tinix_jobs as tinix
from it_market.count_tinix_it import summarize
from it_market.features import FEATURE_COLUMNS
from it_market.storage import write_csv


def posting(i, **changes):
    return dict(url=f"https://jobsgo.vn/viec-lam/backend-{i}.html?source=listing", title="Backend Developer",
                company=f"Example {i}", location="Hà Nội", salary="15-20 triệu", experience="2 năm",
                skills="JS|javascript|Java", posted_at="2026-03-01") | changes


def record(i, **changes):
    row = dict(id=i, job_title="Backend Developer", company_name=f"Example {i}", location="Hà Nội",
               year=2026, job_industry="IT phần mềm", requirements="Python, SQL", salary="10-20 triệu",
               experience_level="1 năm")
    return {"row_idx": i, "row": row | changes}


class ImportTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.base = self.root / "base.csv"
        self.out = self.root / "out"
        write_csv(self.base, [], FEATURE_COLUMNS)
        self.args = ["import", "--base", str(self.base), "--holdout", str(self.root / "old.csv"),
                     "--output-dir", str(self.out)]
        self.enterContext(redirect_stdout(io.StringIO()))

    def outputs(self):
        return [board.read_csv(self.out / name, set(FEATURE_COLUMNS))
                for name in ("job-features.csv", "job-board-holdout.csv")]

    def test_board_rejects_salary_leakage_and_invalid_records(self):
        for changes in (dict(title="Backend Developer 30 triệu"), dict(title="Sales"),
                        dict(posted_at="2026-02-30"), dict(url=""), dict(salary="USD 2000"),
                        dict(experience=""), dict(company=""), dict(salary="Từ 10 triệu")):
            with self.subTest(changes=changes):
                row, error = board.convert(posting(1, **changes), "now")
                self.assertIsNone(row)
                self.assertTrue(error)
        self.assertIsNone(board.identify("https://jobsgo.vn/viec-lam/invalid"))
        valid, error = board.convert(posting(1), "now")
        self.assertIsNone(error)
        self.assertEqual(valid["source_url"], "https://jobsgo.vn/viec-lam/backend-1.html")
        self.assertEqual(valid["skills"], ["java", "javascript"])

    def test_holdout_is_disjoint_deterministic_and_stable_on_reimport(self):
        path = self.root / "jobs.csv"
        rows = [posting(i) for i in range(5)] + [posting(9, company="Công ty TNHH Example 1"),
                                                posting(0, company="New name"), posting(10, salary="")]
        holdout_ids = []
        for order in [rows, list(reversed(rows[:5])) + rows[5:]]:
            with path.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=sorted(board.INPUT_FIELDS))
                writer.writeheader()
                writer.writerows(order)
            with patch.object(sys, "argv", self.args + [str(path)]):
                board.main()
            train, test = self.outputs()
            self.assertEqual((len(train), len(test)), (4, 1))
            self.assertEqual({r["job_id"] for r in train + test}, set("01234"))
            holdout_ids.append(test[0]["job_id"])
        self.assertEqual(holdout_ids[0], holdout_ids[1])
        with patch.object(sys, "argv", ["import", str(path), "--base", str(self.out / "job-features.csv"),
                                       "--holdout", str(self.out / "job-board-holdout.csv"),
                                       "--output-dir", str(self.out)]):
            board.main()
        self.assertEqual(self.outputs(), [train, test])

    def test_tinix_rejects_foreign_and_out_of_scope_records(self):
        for changes in (dict(year=2021), dict(location="Hà Nội / Singapore"), dict(job_title="Sales"),
                        dict(company_name=""), dict(job_title="Backend $1500")):
            with self.subTest(changes=changes):
                self.assertIsNone(tinix.convert_tinix(record(1, **changes), "now", enrich=True)[0])

    def test_ambiguous_salary_kept_only_as_raw_text(self):
        row, _ = tinix.convert_tinix(record(1, salary="100 VND", requirements="", job_description="Docker"),
                                     "now", enrich=True)
        self.assertFalse(tinix.valid_salary_sample(row))
        self.assertEqual((row["salary_raw"], row["skills"], row["skills_basis"]),
                         ("100 VND", ["docker"], "description_keywords"))

    def test_qa_requires_software_context(self):
        self.assertIsNone(tinix.contextual_role("QA Engineer", "it phan mem", {}))
        self.assertEqual(tinix.contextual_role("QA Engineer", "", {"requirements": "Selenium"}), "QA / Testing")

    def test_count_overlapping_industry_and_role_only_once(self):
        summary = summarize([record(1), record(2, job_title="Assistant", job_industry="Other")], all_columns=True)
        self.assertEqual(summary["matched_both"], 1)
        self.assertEqual(summary["it_candidate_records"], 1)
        self.assertEqual(summary["additional_signal_records"], 1)

    def run_tinix(self, records, *flags):
        path = self.root / "snapshot.json"
        path.write_text(json.dumps({"rows": records}), encoding="utf-8")
        with patch.object(sys, "argv", self.args + [str(path), *flags]):
            tinix.main()

    def test_unlabeled_and_review_records_stay_out_of_holdout(self):
        rows = [record(i) for i in range(5)] + [record(5, salary=None), record(6, job_title="Assistant"),
                                                record(7, company_name="Ignore"), record(0)]
        self.run_tinix(rows, "--enrich", "--review", "--exclude-pattern", "ignore")
        train, test = self.outputs()
        self.assertEqual((len(train), len(test)), (5, 1))
        self.assertIn("5", {r["job_id"] for r in train})
        review = json.loads((self.out / "review-it-candidates.json").read_text())
        self.assertEqual([r["job_id"] for r in review], ["6"])

    def test_insufficient_target_writes_nothing(self):
        with self.assertRaisesRegex(SystemExit, "Không ghi"):
            self.run_tinix([record(1)], "--target", "2")
        self.assertFalse(self.out.exists())
