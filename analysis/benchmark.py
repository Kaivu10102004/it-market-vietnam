"""Thí nghiệm lương mở rộng. Chạy từ gốc dự án bằng python analysis/benchmark.py."""
import argparse
import hashlib
import json

import numpy as np
import pandas as pd
from joblib import Parallel, delayed, parallel_config
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold, KFold, RepeatedKFold
from sklearn.neural_network import MLPRegressor
from sklearn.svm import SVR

import model as ml
from preprocess import DEFAULT_CSV, run_pipeline, strip_accents

OUT = ml.RESULTS_DIR / 'extended'
Y = 'salary_mid_trieu'
SEED = ml.SEED
LABELS = {**ml.MODEL_LABELS, 'extra': 'Extra Trees', 'svr': 'SVR', 'mlp': 'MLP',
          'xgb': 'XGBoost', 'lgb': 'LightGBM', 'cat': 'CatBoost',
          'tfidf': 'Ridge + TF-IDF', 'tuned': 'LightGBM + Optuna',
          'vote': 'Voting', 'stack': 'Stacking'}
BASE = ('xgb', 'lgb', 'cat', 'tfidf')
WEIGHTS = np.array([.25, .25, .35, .15])


def load_data(path=DEFAULT_CSV):
    return ml.build_dataset(run_pipeline(pd.read_csv(path))[0])


def company_folds(data):
    names = data.company.fillna('').map(strip_accents).str.replace(r'\W+', ' ', regex=True).str.strip()
    known = names.ne('')
    subset = data.loc[known].reset_index(drop=True)
    return subset, list(GroupKFold(5).split(subset, groups=names[known]))


def estimator(key, params=None):
    if key in ml.MODEL_LABELS or key == 'tfidf':
        reg = ml.candidate_models()['ridge' if key == 'tfidf' else key]
        if key == 'rf':
            reg.set_params(n_jobs=1)
        return reg
    if key == 'extra':
        return ExtraTreesRegressor(n_estimators=180, min_samples_leaf=3, max_features=.5,
                                   random_state=SEED, n_jobs=1)
    if key == 'svr':
        return SVR(C=2, epsilon=.15, kernel='rbf')
    if key == 'mlp':
        return MLPRegressor(hidden_layer_sizes=(64, 24), alpha=.1, early_stopping=True,
                            max_iter=180, random_state=SEED)
    if key == 'xgb':
        from xgboost import XGBRegressor
        return XGBRegressor(n_estimators=320, max_depth=5, learning_rate=.055, min_child_weight=6,
                            colsample_bytree=.8, tree_method='hist', random_state=SEED, n_jobs=1)
    if key in ('lgb', 'tuned'):
        from lightgbm import LGBMRegressor
        return LGBMRegressor(**(params if key == 'tuned' else dict(n_estimators=300, num_leaves=20, learning_rate=.05)),
                             random_state=SEED, n_jobs=1, verbosity=-1, deterministic=True,
                             force_col_wise=True)
    if key == 'cat':
        from catboost import CatBoostRegressor
        return CatBoostRegressor(iterations=350, depth=6, learning_rate=.08, random_seed=SEED,
                                 thread_count=1, verbose=False, allow_writing_files=False)
    raise KeyError(key)


def fit_one(key, train, params=None):
    reg = estimator(key, params)
    pipe = ml.make_pipeline(reg, use_title=True)
    if key == 'tfidf':
        pipe.set_params(prep__title=TfidfVectorizer(preprocessor=ml._title_prep,
                                                   ngram_range=(1, 2), min_df=5, sublinear_tf=True))
    return pipe.fit(train, train[Y])


def benchmark_one(key, data, folds, params=None):
    scores = []
    for i, (a, b) in enumerate(folds):
        train, valid = data.iloc[a], data.iloc[b]
        pipe = fit_one(key, train, params)
        pred = pipe.predict(valid)
        scores.append(dict(key=key, fold=i, n=len(b), **ml.metrics(valid[Y].to_numpy(), pred)))
    print(key, round(np.mean([r['MAE'] for r in scores]), 4), flush=True)
    return scores


def repeat_folds(data):
    return list(RepeatedKFold(n_splits=5, n_repeats=3, random_state=SEED).split(data))


def parallel(tasks, workers):
    with parallel_config(backend='loky', inner_max_num_threads=1):
        return Parallel(n_jobs=workers)(tasks)


def tune(train, trials=20):
    """Use only the development split. Its CV score is for selection, not final reporting."""
    import optuna
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    splits = list(KFold(5, shuffle=True, random_state=SEED+1).split(train))
    prepared = []
    for a, b in splits:
        prep = ml.make_pipeline(estimator('lgb'), use_title=True)['prep']
        prepared.append((prep.fit_transform(train.iloc[a]), np.log1p(train[Y].iloc[a]),
                         prep.transform(train.iloc[b]), train[Y].iloc[b].to_numpy()))

    def objective(trial):
        params = dict(n_estimators=trial.suggest_int('n_estimators', 150, 550, step=50),
                      learning_rate=trial.suggest_float('learning_rate', .025, .12, log=True),
                      num_leaves=trial.suggest_int('num_leaves', 8, 40),
                      min_child_samples=trial.suggest_int('min_child_samples', 6, 40),
                      reg_lambda=trial.suggest_float('reg_lambda', .01, 10, log=True),
                      colsample_bytree=trial.suggest_float('colsample_bytree', .6, 1.))
        losses = []
        for x, y, v, z in prepared:
            model = estimator('tuned', params).fit(x, y)
            losses.append(np.abs(np.expm1(model.predict(v))-z).mean())
        return np.mean(losses)

    study = optuna.create_study(sampler=optuna.samplers.TPESampler(seed=SEED))
    study.optimize(objective, n_trials=trials)
    return study.best_params, study.trials_dataframe(attrs=('number', 'value', 'params'))


def meta_features(train, valid):
    return np.column_stack([fit_one(key, train).predict(valid) for key in BASE])


def fit_meta(train):
    """Create the Ridge training matrix exclusively from inner out-of-fold predictions."""
    z = np.empty((len(train), len(BASE)))
    for a, b in KFold(3, shuffle=True, random_state=SEED).split(train):
        z[b] = meta_features(train.iloc[a], train.iloc[b])
    reg = Ridge(alpha=10, positive=True).fit(z, train[Y])
    return reg


def ensemble(train, valid):
    reg = fit_meta(train)
    features = meta_features(train, valid)
    return {'vote': features @ WEIGHTS, 'stack': reg.predict(features)}


def ensemble_fold(data, i, a, b):
    valid = data.iloc[b]
    preds = ensemble(data.iloc[a], valid)
    return [dict(key=k, fold=i, n=len(b), **ml.metrics(valid[Y].to_numpy(), v)) for k, v in preds.items()]


def summarize(folds):
    rows = []
    for key, group in folds.groupby('key'):
        rows.append(dict(key=key, model=LABELS[key], folds=len(group), MAE=group.MAE.mean(),
                         sd=group.MAE.std(ddof=0), RMSE=group.RMSE.mean(), R2=group['R²'].mean()))
    return pd.DataFrame(rows).sort_values('MAE')


def predict(key, train, valid, params):
    if key == 'vote':
        return meta_features(train, valid) @ WEIGHTS
    if key == 'stack':
        return ensemble(train, valid)['stack']
    return fit_one(key, train, params).predict(valid)


def validation_scores(train, valid, params, workers):
    # All estimators see identical training and evaluation rows.
    keys = [k for k in LABELS if k not in ("vote", "stack")]
    outputs = parallel((delayed(predict)(k, train, valid, params) for k in keys), workers)
    predictions = dict(zip(keys, outputs))
    predictions.update(ensemble(train, valid))
    return pd.DataFrame([dict(key=k, model=LABELS[k], **ml.metrics(valid[Y].to_numpy(), v))
                         for k, v in predictions.items()])


def quantile_bounds(train, valid, params):
    bounds = []
    for q in (.1, .9):
        reg = estimator('tuned', params).set_params(objective='quantile', alpha=q)
        # Fit directly in millions rather than on the log target.
        pipe = ml.make_pipeline(reg, use_title=True)[:1]
        x = pipe.fit_transform(train)
        bounds.append(reg.fit(x, train[Y]).predict(pipe.transform(valid)))
    return np.sort(np.array(bounds), axis=0)


def interval_metrics(y, bounds):
    lo, hi = bounds
    return dict(coverage=np.mean((lo <= y) & (y <= hi)), width=np.mean(hi-lo),
                below=np.mean(y < lo), above=np.mean(y > hi))


def shap_table(train, valid, params):
    """Explain the tuned LightGBM on the log1p target scale."""
    import shap
    pipe = fit_one('tuned', train, params)
    prep, fitted = pipe['prep'], pipe['model'].regressor_
    sample = valid.sample(min(256, len(valid)), random_state=SEED)
    features = prep.transform(sample)
    if hasattr(features, 'toarray'):
        features = features.toarray()
    values = shap.TreeExplainer(fitted)(features)
    np.testing.assert_allclose(values.values.sum(axis=1) + values.base_values, fitted.predict(features),
                               atol=1e-5)
    return pd.DataFrame({'feature': prep.get_feature_names_out(),
                         'mean_abs_shap': np.mean(np.abs(values.values), axis=0)}
                        ).sort_values('mean_abs_shap', ascending=False).head(30)


def paired_mae_ci(target, candidate, baseline, groups, repeats=5000):
    """Resample employers together to preserve dependence between their listings."""
    delta = np.abs(target - candidate) - np.abs(target - baseline)
    totals = pd.DataFrame({'company': groups, 'delta': delta}).groupby('company').delta.agg(['sum', 'size'])
    rng = np.random.default_rng(SEED)
    values = []
    for start in range(0, repeats, 100):
        take = rng.integers(len(totals), size=(min(100, repeats-start), len(totals)))
        values.extend(totals['sum'].to_numpy()[take].sum(axis=1) / totals['size'].to_numpy()[take].sum(axis=1))
    return np.quantile(values, [.025, .975])


def calibrate(data, winner, params, workers):
    splits = list(KFold(5, shuffle=True, random_state=SEED).split(data))
    outputs = parallel((delayed(predict)(winner, data.iloc[a], data.iloc[b], params)
                        for a, b in splits), workers)
    oof = np.empty(len(data))
    for (_, b), preds in zip(splits, outputs):
        oof[b] = preds
    return np.quantile(data[Y].to_numpy() / oof.clip(min=1), [.1, .9])


def snapshot(data):
    return hashlib.sha256(data.to_csv(index=False).encode()).hexdigest()


class EnsembleSalaryModel:
    """Fit on the current snapshot, including interval calibration with no holdout labels."""

    def __init__(self, data, key="vote"):
        self.models = [fit_one(key, data) for key in BASE]
        self.meta = fit_meta(data) if key == "stack" else None
        path = OUT / ("stack_selection.json" if key == "stack" else "selection.json")
        info = json.loads(path.read_text()) if path.is_file() else {}
        if info.get("winner") == key and info.get("snapshot") == snapshot(data):
            self.low, self.high = info["ratios"]
        else:
            self.low, self.high = calibrate(data, key, None, 1)

    def predict(self, role, city, level, years, skills, title=""):
        row = pd.DataFrame([dict(role=role, city=city, level=level, experience_years_min=years,
                                 skills=skills, title=title)])
        x = np.array([m.predict(row)[0] for m in self.models])
        point = float(x @ WEIGHTS if self.meta is None else self.meta.predict(x[None, :])[0])
        return point, self.low * point, self.high * point


def final_evaluation(data, holdout, winner, params, workers):
    ids = lambda df: set(zip(df.source, df.job_id.astype(str)))
    if ids(data) & ids(holdout):
        raise ValueError('Trùng mã tin giữa tập chính và tập giữ riêng.')
    y = holdout[Y].to_numpy()
    baseline = predict('rf', data, holdout, params)
    candidate = predict(winner, data, holdout, params)
    groups = holdout.company.fillna('').map(strip_accents).str.replace(r'\W+', ' ', regex=True).str.strip()
    low, high = paired_mae_ci(y, candidate, baseline, groups)
    point = pd.DataFrame([dict(key=k, n=len(y), **ml.metrics(y, v))
                          for k, v in [('rf', baseline), (winner, candidate)]])
    ratios = calibrate(data, winner, params, workers)
    bounds = quantile_bounds(data, holdout, params)
    intervals = pd.DataFrame([dict(method=label, **interval_metrics(y, limits)) for label, limits in [
        ('oof_ratio', ratios[:, None]*candidate), ('quantile', bounds)]])
    return point, intervals, dict(winner=winner, delta_mae_ci95=[low, high], ratios=ratios.tolist(),
                                  companies=groups.nunique())


def save_cv(name, rows):
    folds = pd.concat(rows, ignore_index=True).sort_values(['key', 'fold'])
    folds.to_csv(OUT/f'{name}_folds.csv', index=False)
    scores = summarize(folds)
    scores.to_csv(OUT/f'{name}.csv', index=False)
    return scores


def save_final(data, winner, params, workers, prefix=""):
    holdout = load_data(DEFAULT_CSV.with_name('job-board-holdout.csv'))
    point, intervals, details = final_evaluation(data, holdout, winner, params, workers)
    details["snapshot"] = snapshot(data)
    point.to_csv(OUT/f'{prefix}holdout.csv', index=False)
    intervals.to_csv(OUT/f'{prefix}intervals.csv', index=False)
    (OUT/f'{prefix}selection.json').write_text(json.dumps(details, indent=2)+'\n')
    print(point, intervals, details, sep='\n')


def evaluate_folds(name, data, splits, params, workers):
    solo = [k for k in LABELS if k not in ('vote', 'stack')]
    rows = parallel([delayed(benchmark_one)(k, data, splits, params) for k in solo] +
                    [delayed(ensemble_fold)(data, i, a, b) for i, (a, b) in enumerate(splits)], workers)
    return save_cv(name, [pd.DataFrame(batch) for batch in rows])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--trials', type=int, default=20)
    parser.add_argument('--holdout', action='store_true', help='Đánh giá sau khi khóa lựa chọn bằng MAE.')
    args = parser.parse_args()
    if min(args.trials, args.workers) < 1:
        parser.error('Số lượt thử và số tiến trình phải dương.')
    OUT.mkdir(exist_ok=True, parents=True)
    data = load_data()
    train, test = ml.split(data)
    params, trials = tune(train, args.trials)
    trials.to_csv(OUT/'optuna.csv', index=False)
    (OUT/'params.json').write_text(json.dumps(params, indent=2)+'\n')
    cv = evaluate_folds('cv', train, repeat_folds(train), params, args.workers)
    winner = cv.iloc[0].key
    print('Lựa chọn theo MAE kiểm định chéo:', winner)
    known, splits = company_folds(train)
    evaluate_folds('company', known, splits, params, args.workers)
    validation_scores(train, test, params, args.workers).to_csv(OUT/'test.csv', index=False)
    shap_table(train, test, params).to_csv(OUT/'shap.csv', index=False)
    if args.holdout:
        save_final(data, winner, params, args.workers)
        save_final(data, "stack", params, args.workers, "stack_")


if __name__ == '__main__':
    main()
