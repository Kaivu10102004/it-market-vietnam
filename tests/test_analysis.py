import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
import cv_analysis
import model
import preprocess as prep
from salary_site import report_charts as charts


def raw_jobs():
    base = dict(job_id=1, title="Junior Developer", source="JobsGO", source_url="https://example.org/1",
                country="Việt Nam", role="Backend", company="A", location="Hà Nội",
                skills='["ReactJS", "SQL"]', nice_to_have_skills='["sql", "git"]',
                experience_years_min=0, salary_min_vnd_month=10_000_000, salary_max_vnd_month=20_000_000,
                posted_at=None)
    return pd.DataFrame([base, dict(base, job_id=2, title=" junior developer ", skills='["sql","react"]'),
                         dict(base, job_id=3, country="Nhật Bản"),
                         dict(base, job_id=4, country=None, company="B", salary_max_vnd_month=None),
                         dict(base, job_id=5, location=None, role=None),
                         dict(base, job_id=6, experience_years_min=None)])


class PipelineTest(unittest.TestCase):
    def test_filter_deduplicate_and_keep_original_url(self):
        raw = raw_jobs()
        clean, info = prep.run_pipeline(raw)
        self.assertEqual(info["steps"]["Số dòng"].tolist(), [6, 5, 5, 4, 4])
        self.assertEqual(clean.job_id.tolist(), [1, 4, 5, 6])
        self.assertEqual(clean.at[0, "all_skills"], ["react", "sql", "git"])
        self.assertEqual(clean.at[0, "source_url"], raw.at[0, "source_url"])
        self.assertEqual(clean.at[0, "salary_mid_trieu"], 15)
        self.assertTrue(pd.isna(clean.at[1, "salary_mid_trieu"]))
        self.assertEqual(model.build_dataset(clean).job_id.tolist(), [1])
        pd.testing.assert_frame_equal(raw, raw_jobs())

    def test_skill_aliases_and_empty_values(self):
        self.assertEqual(prep.parse_skills('["", "database-(sql,, -mysql)", "HTML/CSS", "SQL"]'),
                         ["sql", "mysql", "html", "css"])
        for cell in (None, "not JSON", "[]"):
            self.assertEqual(prep.parse_skills(cell), [])

    def test_location_level_and_experience_boundaries(self):
        self.assertEqual(prep.detect_cities("Thủ Đức, HCM / Cầu Giấy / Đà Nẵng"), ["TP.HCM", "Hà Nội", "Đà Nẵng"])
        self.assertEqual(prep.detect_cities(" "), [])
        self.assertEqual(prep.detect_cities("Huế"), ["Khác"])
        self.assertEqual(prep.guess_level("Senior Team Lead"), "Lead/Manager")
        self.assertEqual([prep.exp_bucket(n) for n in [0, 1.9, 2, 4, None]], prep.EXP_ORDER)

    def test_export_does_not_mutate_lists(self):
        raw = raw_jobs()
        raw.loc[0, "nice_to_have_skills"] = "invalid"
        clean, _ = prep.run_pipeline(raw)
        exported = prep.to_csv_ready(clean)
        self.assertEqual(json.loads(exported.at[0, "cities"]), ["Hà Nội"])
        self.assertEqual(clean.at[0, "nice_skills"], [])
        self.assertEqual(prep.explode_skills(clean.iloc[:1], "skills").skill.tolist(), ["react", "sql"])

    def test_market_cli_normalizes_arguments(self):
        with patch.object(pd, "read_csv", return_value=raw_jobs()), redirect_stdout(io.StringIO()) as out:
            with self.assertRaisesRegex(SystemExit, "Backend"):
                cv_analysis.main(["unknown"])
            cv_analysis.main(["Backend", " React ,SQL"])
        self.assertIn("Độ phủ: 100%", out.getvalue())


class ModelTest(unittest.TestCase):
    def setUp(self):
        self.data = pd.DataFrame({
            "id": range(40), "role": "Backend", "city": "Hà Nội", "level": "Junior",
            "title": "Kỹ sư Backend", "experience_years_min": [0, 1, 2, 3] * 10,
            "exp_bucket": ["0 năm", "<2 năm", "2–3 năm", "2–3 năm"] * 10,
            "skills": [["sql", "git"], ["sql"]] * 20, "salary_mid_trieu": [24., 10., 26., 12.] * 10,
        })

    def test_split_reproducible_without_overlap(self):
        train, test = model.split(self.data)
        self.assertEqual((len(train), len(test)), (32, 8))
        self.assertTrue(set(train.id).isdisjoint(test.id))
        pd.testing.assert_frame_equal(test, model.split(self.data)[1])

    def test_regression_errors_by_hand(self):
        result = model.metrics(np.array([1., 3., 5.]), [1, 4, 4])
        self.assertAlmostEqual(result["MAE"], 2 / 3)
        self.assertAlmostEqual(result["RMSE"], np.sqrt(2 / 3))
        self.assertEqual(result["R²"], 0.75)

    def test_real_random_forest_handles_unseen_categories(self):
        # Keep the real estimator, with fewer trees for fast, deterministic folds.
        forest = model.candidate_models()["rf"].set_params(n_estimators=8, n_jobs=1)
        with patch.object(model, "candidate_models", return_value={"rf": forest}):
            predictor = model.SalaryModel(self.data, "rf", use_title=True)
        point, low, high = predictor.predict("Mobile", "Huế", "Senior", 1, ["unseen"], "iOS")
        self.assertTrue(0 < low <= point <= high)
        self.assertEqual(predictor.skill_vocab, ["git", "sql"])
        self.assertTrue(10 - 1e-9 <= point <= 26 + 1e-9, repr(point))

    def test_baseline_cv_and_holdout_preserve_row_count(self):
        median = model.candidate_models()["median"]
        with patch.object(model, "candidate_models", return_value={"median": median}):
            report = model.run_all(self.data.assign(is_it=True))
        self.assertEqual(report["best"], "median")
        self.assertGreater(report["cv"].at[0, "MAE (CV)"], 0)
        preds = report["test_preds"]["median"]
        self.assertEqual(len(preds), 8)
        self.assertAlmostEqual(report["test_table"].at[0, "MAE"],
                               np.abs(preds - report["test"].salary_mid_trieu).mean())

    def test_error_groups_exclude_rare_roles(self):
        self.data.loc[0, "role"] = "Mobile"
        roles, years = model.error_breakdown(self.data, self.data.salary_mid_trieu + 2)
        self.assertEqual(roles.role.tolist(), ["Backend"])
        self.assertEqual(roles.at[0, "MAE"], 2)
        self.assertEqual(years.n.sum(), 40)

    def test_skill_effects_use_training_counts(self):
        effects = model.skill_effects(self.data)
        git = effects.set_index("Kỹ năng").loc["git"]
        self.assertEqual(git["Số tin"], 20)
        self.assertGreater(git["% chênh lương"], 0)


class ChartTest(unittest.TestCase):
    def test_salary_intervals_are_left_closed(self):
        jobs = pd.DataFrame(dict(salary_mid_trieu=[9, 10, 70, 80], exp_bucket=["0 năm"] * 4))
        hist, exp = charts.salary_charts(jobs)
        self.assertEqual([b["value"] for b in hist], [1, 1, 0, 0, 0, 0, 0, 2])
        self.assertEqual(exp, [dict(label="0 năm", value=40, count=4)])

    def test_skill_totals_match_sources(self):
        jobs, _ = prep.run_pipeline(raw_jobs())
        self.assertEqual(charts.skill_chart(jobs, "Mobile"), (0, []))
        size, rows = charts.skill_chart(jobs, "Backend")
        self.assertEqual(size, 3)
        for row in rows:
            self.assertEqual(sum(s["count"] for s in row["segments"]), row["count"])

    def test_model_chart_sorted_by_error(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertEqual(charts.model_chart(root), [])
            (root / "test_title.csv").write_text("key,Mô hình,MAE\nmedian,Median,5\nrf,Forest,3\n")
            self.assertEqual(charts.model_chart(root)[0], dict(label="Forest", value=3, selected=True))
