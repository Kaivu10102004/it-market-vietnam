import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import benchmark as bench


def fixture():
    return pd.DataFrame({
        "job_id": range(50), "source": "fixture", "role": "Backend", "city": "Hà Nội",
        "level": "Junior", "title": "Backend Developer", "skills": [["sql"]] * 50,
        "experience_years_min": np.arange(50) % 4, "company": [f"ABC {i%10}" for i in range(50)],
        bench.Y: 10. + np.arange(50) % 4,
    })


class BenchmarkTest(unittest.TestCase):
    def test_company_groups_normalized_and_unknowns_excluded(self):
        frame = fixture()
        frame.loc[0, "company"] = "Ábc-0"
        frame.loc[1, "company"] = None
        known, splits = bench.company_folds(frame)
        self.assertEqual(len(known), 49)
        for train, test in splits:
            self.assertFalse(set(known.iloc[train].job_id % 10) & set(known.iloc[test].job_id % 10))

    def test_repeated_cv_evaluates_each_row_three_times(self):
        data = fixture()
        splits = bench.repeat_folds(data)
        self.assertEqual(len(splits), 15)
        np.testing.assert_array_equal(np.bincount(np.concatenate([v for _, v in splits])), np.full(50, 3))

    def test_stacking_never_sees_validation_rows(self):
        data = fixture()
        first_seen = []
        def features(train, valid):
            self.assertTrue(set(train.job_id).isdisjoint(valid.job_id))
            self.assertLess(train.job_id.max(), 40)
            first_seen.extend(valid.job_id)
            return np.tile([10., 20., 30., 40.], (len(valid), 1))
        with patch.object(bench, 'meta_features', side_effect=features):
            results = bench.ensemble(data.iloc[:40], data.iloc[40:])
        self.assertCountEqual(first_seen, range(50))
        np.testing.assert_allclose(results['vote'], 24)
        np.testing.assert_allclose(results['stack'], 11.5)

    def test_interval_misses_on_both_sides(self):
        scores = bench.interval_metrics(np.array([1, 2, 3, 4]), np.array([[2]*4, [3]*4]))
        self.assertEqual(scores, dict(coverage=.5, width=1, below=.25, above=.25))

    def test_bootstrap_equal_improvement(self):
        target = np.array([20., 13., 11.])
        ci = bench.paired_mae_ci(target, target-1, target+3, ['A', 'A', 'B'], repeats=123)
        np.testing.assert_allclose(ci, [-2., -2.])

    def test_holdout_overlap_rejected_before_fit(self):
        data = fixture()
        with self.assertRaisesRegex(ValueError, 'Trùng mã'):
            bench.final_evaluation(data, data.iloc[:1], 'vote', {}, 1)

    def test_cv_summary_uses_mean_fold_errors(self):
        data = fixture()
        scores = bench.benchmark_one('median', data, bench.repeat_folds(data)[:2])
        with TemporaryDirectory() as tmp, patch.object(bench, 'OUT', Path(tmp)):
            result = bench.save_cv('tiny', [pd.DataFrame(scores)])
            self.assertEqual(result.iloc[0].folds, 2)
            self.assertAlmostEqual(result.iloc[0].MAE, sum(s['MAE'] for s in scores)/2)
            self.assertTrue((Path(tmp)/'tiny_folds.csv').exists())


@unittest.skipUnless(os.getenv('IT_MARKET_FULL_TESTS') == '1', 'Cần môi trường benchmark')
class ExtendedModelTest(unittest.TestCase):
    def test_voting_live_pipeline_matches_benchmark(self):
        data = fixture()
        model = bench.EnsembleSalaryModel(data)
        pred, low, high = model.predict("Backend", "Hà Nội", "Junior", 1, ["sql"], "Backend Developer")
        ref = bench.predict('vote', data, data.iloc[[1]], None)
        self.assertAlmostEqual(pred, ref[0])
        self.assertTrue(0 < low <= high)

    def test_stacking_prediction_matches_benchmark(self):
        data = fixture()
        model = bench.EnsembleSalaryModel(data, "stack")
        point, low, high = model.predict("Backend", "Hà Nội", "Junior", 1, ["sql"], "Backend Developer")
        self.assertAlmostEqual(point, bench.predict("stack", data, data.iloc[[1]], None)[0])
        self.assertTrue(0 < low <= high)

    def test_tuning_does_not_replace_default_lightgbm(self):
        data = fixture()
        params, trials = bench.tune(data, trials=1)
        self.assertEqual(len(trials), 1)
        self.assertNotEqual(bench.estimator('lgb', params).num_leaves, params['num_leaves'])
        self.assertEqual(bench.estimator('tuned', params).num_leaves, params['num_leaves'])
        low, high = bench.quantile_bounds(data[:40], data[40:], params)
        self.assertTrue(np.all(low <= high))
        self.assertGreater(len(bench.shap_table(data[:40], data[40:], params)), 0)

    def test_small_end_to_end_run_keeps_holdout_out_of_selection(self):
        data = fixture()
        held = data.iloc[:8].copy()
        held.job_id += 100
        original = bench.estimator
        def tiny_model(key, params=None):
            if key == 'rf':
                return original(key).set_params(n_estimators=3)
            return original(key, params)
        with TemporaryDirectory() as tmp, patch.object(bench, 'OUT', Path(tmp)), \
                patch.object(bench, 'load_data', side_effect=[data, held, held]), \
                patch.object(bench, 'estimator', side_effect=tiny_model), \
                patch.object(bench, 'LABELS', {'rf':'RF', 'tuned':'LightGBM', 'vote':'Voting', 'stack':'Stacking'}), \
                patch.object(bench, 'repeat_folds', side_effect=lambda d: list(bench.KFold(2).split(d))), \
                patch.object(sys, 'argv', ['benchmark.py', '--workers', '1', '--trials', '1', '--holdout']):
            bench.main()
            scores = pd.read_csv(Path(tmp) / 'cv.csv')
            final = pd.read_csv(Path(tmp) / 'holdout.csv')
            self.assertEqual(final.key.tolist(), ['rf', scores.iloc[0].key])
            self.assertEqual(pd.read_csv(Path(tmp) / "stack_holdout.csv").key.tolist(), ["rf", "stack"])
            self.assertEqual(final.n.tolist(), [8, 8])
            self.assertEqual(len(pd.read_csv(Path(tmp) / 'company_folds.csv')), 20)
