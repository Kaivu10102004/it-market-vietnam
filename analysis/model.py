"""Dự đoán lương từ kỹ năng, kinh nghiệm, vị trí... (bài toán hồi quy có giám sát).

Theo khung (T, P, E) của slide L7:
  T: dự đoán lương trung điểm (triệu VND/tháng) của một tin tuyển dụng IT
  P: MAE, RMSE (triệu đồng) và R² trên dữ liệu chưa thấy
  E: các tin IT có công bố lương (đã qua tiền xử lý)

Chạy độc lập để in toàn bộ kết quả và lưu vào analysis/results/:
    python analysis/model.py
"""
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.linear_model import LassoCV, LinearRegression, RidgeCV
from sklearn.model_selection import (KFold, RepeatedKFold, cross_val_predict, cross_validate,
                                     train_test_split, validation_curve)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from preprocess import DEFAULT_CSV, run_pipeline, strip_accents

warnings.filterwarnings("ignore")
RESULTS_DIR = Path(__file__).resolve().parent / "results"
SEED = 42
CATEGORICAL = ["role", "city", "level"]
NUMERIC = ["experience_years_min"]


# ----------------------------------------------------------------- dữ liệu --
def build_dataset(clean):
    """Tin IT có đủ lương và kinh nghiệm."""
    d = clean[clean.is_it & clean.salary_mid_trieu.notna() & clean.experience_years_min.notna()]
    return d.reset_index(drop=True)


def _identity(x):
    return x  # CountVectorizer nhận list kỹ năng có sẵn, không cần tách từ


def _title_prep(t):
    return strip_accents(t)


def make_pipeline(model, use_title=False, min_skill=8, cats=tuple(CATEGORICAL), use_skills=True):
    """Tiền xử lý + mô hình. Từ vựng kỹ năng chỉ học trên tập huấn luyện của từng lần chia
    (tránh rò rỉ dữ liệu); lương được học trên thang log rồi đổi ngược về triệu đồng."""
    parts = [("num", StandardScaler(), NUMERIC)]
    if use_skills:
        parts.insert(0, ("skills", CountVectorizer(analyzer=_identity, min_df=min_skill, binary=True), "skills"))
    if cats:
        parts.insert(1 if use_skills else 0, ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=5), list(cats)))
    if use_title:
        parts.append(("title", CountVectorizer(preprocessor=_title_prep, ngram_range=(1, 2),
                                               min_df=5, binary=True), "title"))
    return Pipeline([
        ("prep", ColumnTransformer(parts)),
        ("model", TransformedTargetRegressor(model, func=np.log1p, inverse_func=np.expm1)),
    ])


MODEL_LABELS = {
    "median": "Baseline (luôn đoán trung vị)",
    "linear": "Hồi quy tuyến tính",
    "ridge": "Ridge",
    "lasso": "Lasso",
    "rf": "Random Forest",
    "gbr": "Gradient Boosting",
}


def candidate_models():
    return {
        "median": DummyRegressor(strategy="median"),
        "linear": LinearRegression(),
        "ridge": RidgeCV(alphas=np.logspace(-2, 3, 30)),
        "lasso": LassoCV(alphas=np.logspace(-3, 0, 30), max_iter=20000),
        "rf": RandomForestRegressor(300, min_samples_leaf=3, random_state=SEED, n_jobs=-1),
        "gbr": GradientBoostingRegressor(n_estimators=200, max_depth=3, learning_rate=0.05,
                                         subsample=0.8, random_state=SEED),
    }


def metrics(y_true, y_pred):
    err = np.asarray(y_pred) - np.asarray(y_true)
    ss_res, ss_tot = (err ** 2).sum(), ((y_true - np.mean(y_true)) ** 2).sum()
    return {"MAE": float(np.abs(err).mean()), "RMSE": float(np.sqrt((err ** 2).mean())),
            "R²": float(1 - ss_res / ss_tot)}


def split(data, test_size=0.2):
    """Chia train/test một lần, cố định seed. Test chỉ dùng để báo cáo cuối."""
    train, test = train_test_split(data, test_size=test_size, random_state=SEED)
    return train.reset_index(drop=True), test.reset_index(drop=True)


# ------------------------------------------------------------- thí nghiệm --
def compare_models(train, use_title=False, n_repeats=3):
    """Cross-validation 5-fold lặp lại trên tập train: so sánh các mô hình."""
    cv = RepeatedKFold(n_splits=5, n_repeats=n_repeats, random_state=SEED)
    rows = []
    for key, model in candidate_models().items():
        r = cross_validate(make_pipeline(model, use_title), train, train["salary_mid_trieu"], cv=cv,
                           scoring=("neg_mean_absolute_error", "neg_root_mean_squared_error", "r2"),
                           return_train_score=True)
        rows.append({
            "key": key, "Mô hình": MODEL_LABELS[key],
            "MAE (CV)": -r["test_neg_mean_absolute_error"].mean(),
            "± MAE": r["test_neg_mean_absolute_error"].std(),
            "MAE (train)": -r["train_neg_mean_absolute_error"].mean(),
            "RMSE (CV)": -r["test_neg_root_mean_squared_error"].mean(),
            "R² (CV)": r["test_r2"].mean(), "R² (train)": r["train_r2"].mean(),
        })
    return pd.DataFrame(rows)


def test_evaluation(train, test, use_title=False):
    """Huấn luyện từng mô hình trên train, đo một lần trên test. Trả về (bảng, dự đoán từng mô hình)."""
    rows, preds = [], {}
    for key, model in candidate_models().items():
        pipe = make_pipeline(model, use_title).fit(train, train["salary_mid_trieu"])
        p = pipe.predict(test)
        preds[key] = p
        rows.append({"key": key, "Mô hình": MODEL_LABELS[key], **metrics(test["salary_mid_trieu"].to_numpy(), p)})
    return pd.DataFrame(rows), preds


def overfitting_curves(train, use_title=False):
    """Sai số train vs CV khi tăng độ phức tạp (giống minh họa overfitting ở slide L7)."""
    cv = KFold(5, shuffle=True, random_state=SEED)
    y = train["salary_mid_trieu"]
    out = {}

    alphas = np.logspace(-2, 3, 12)
    pipe = make_pipeline(__import__("sklearn.linear_model", fromlist=["Ridge"]).Ridge(), use_title)
    tr, te = validation_curve(pipe, train, y, param_name="model__regressor__alpha", param_range=alphas,
                              cv=cv, scoring="neg_mean_absolute_error")
    out["ridge"] = pd.DataFrame({"alpha": alphas, "MAE train": -tr.mean(1), "MAE CV": -te.mean(1)})

    depths = [1, 2, 3, 4, 6, 8, 12, 16]
    rf = RandomForestRegressor(150, min_samples_leaf=1, random_state=SEED, n_jobs=-1)
    pipe = make_pipeline(rf, use_title)
    tr, te = validation_curve(pipe, train, y, param_name="model__regressor__max_depth", param_range=depths,
                              cv=cv, scoring="neg_mean_absolute_error")
    out["rf"] = pd.DataFrame({"max_depth": depths, "MAE train": -tr.mean(1), "MAE CV": -te.mean(1)})
    return out


def out_of_fold(data, model_key, use_title=False):
    """Dự đoán out-of-fold cho toàn bộ dữ liệu: mỗi tin được dự đoán bởi mô hình chưa từng thấy nó."""
    pipe = make_pipeline(candidate_models()[model_key], use_title)
    pred = cross_val_predict(pipe, data, data["salary_mid_trieu"], cv=KFold(5, shuffle=True, random_state=SEED))
    return pd.Series(pred, index=data.index, name="pred")


def error_breakdown(data, pred):
    d = data.assign(pred=pred, abs_err=(pred - data["salary_mid_trieu"]).abs())
    by_role = d.groupby("role").agg(n=("abs_err", "size"), MAE=("abs_err", "mean"),
                                    lương_TB=("salary_mid_trieu", "mean")).query("n >= 10")
    by_exp = d.groupby("exp_bucket", observed=True).agg(n=("abs_err", "size"), MAE=("abs_err", "mean"),
                                                         lương_TB=("salary_mid_trieu", "mean"))
    return by_role.sort_values("MAE").reset_index(), by_exp.reset_index()


ABLATION_STEPS = [
    ("Chỉ kinh nghiệm", dict(cats=(), use_skills=False)),
    ("+ nhóm vị trí", dict(cats=("role",), use_skills=False)),
    ("+ kỹ năng", dict(cats=("role",), use_skills=True)),
    ("+ thành phố, cấp bậc", dict(cats=tuple(CATEGORICAL), use_skills=True)),
    ("+ từ trong chức danh", dict(cats=tuple(CATEGORICAL), use_skills=True, use_title=True)),
]


def feature_ablation(data):
    """Thêm dần từng nhóm đặc trưng, đo CV trên toàn bộ dữ liệu: nhóm nào thực sự giúp ích?"""
    cv = RepeatedKFold(n_splits=5, n_repeats=3, random_state=SEED)
    rows = []
    for label, kw in ABLATION_STEPS:
        row = {"Bộ đặc trưng": label}
        for key in ("lasso", "rf"):
            r = cross_validate(make_pipeline(candidate_models()[key], **kw), data, data["salary_mid_trieu"], cv=cv,
                               scoring=("neg_mean_absolute_error", "r2"))
            row[f"MAE {MODEL_LABELS[key]}"] = -r["test_neg_mean_absolute_error"].mean()
            row[f"R² {MODEL_LABELS[key]}"] = r["test_r2"].mean()
        rows.append(row)
    return pd.DataFrame(rows)


def skill_effects(data, use_title=False, min_count=8):
    """Hệ số Lasso của từng kỹ năng, đổi thành % chênh lương khi giữ nguyên các yếu tố khác.
    Đây là tương quan trong dữ liệu, không phải quan hệ nhân quả."""
    pipe = make_pipeline(LassoCV(alphas=np.logspace(-3, 0, 30), max_iter=20000), use_title, min_count)
    pipe.fit(data, data["salary_mid_trieu"])
    names = pipe.named_steps["prep"].get_feature_names_out()
    coef = pipe.named_steps["model"].regressor_.coef_
    counts = {}
    for lst in data["skills"]:
        for s in lst:
            counts[s] = counts.get(s, 0) + 1
    rows = [{"Kỹ năng": n.split("__", 1)[1], "Hệ số": c, "% chênh lương": np.expm1(c) * 100,
             "Số tin": counts.get(n.split("__", 1)[1], 0)}
            for n, c in zip(names, coef) if n.startswith("skills__") and abs(c) > 1e-6]
    return pd.DataFrame(rows).sort_values("Hệ số", ascending=False).reset_index(drop=True)


class SalaryModel:
    """Mô hình cuối (huấn luyện trên toàn bộ dữ liệu) + khoảng dự đoán 80% từ sai số out-of-fold."""

    def __init__(self, data, model_key, use_title=False):
        self.key, self.use_title = model_key, use_title
        self.pipe = make_pipeline(candidate_models()[model_key], use_title).fit(data, data["salary_mid_trieu"])
        oof = out_of_fold(data, model_key, use_title)
        ratio = data["salary_mid_trieu"] / oof.clip(lower=1)
        self.lo_ratio, self.hi_ratio = ratio.quantile(0.10), ratio.quantile(0.90)
        vocab = self.pipe.named_steps["prep"].named_transformers_["skills"].get_feature_names_out()
        self.skill_vocab = sorted(vocab)

    def predict(self, role, city, level, years, skills, title=""):
        row = pd.DataFrame([{"role": role, "city": city, "level": level, "experience_years_min": float(years),
                             "skills": list(skills), "title": title}])
        p = float(self.pipe.predict(row)[0])
        return p, p * self.lo_ratio, p * self.hi_ratio


# ---------------------------------------------------------------- chạy CLI --
def run_all(clean, use_title=False):
    data = build_dataset(clean)
    train, test = split(data)
    cv_table = compare_models(train, use_title)
    best = cv_table.sort_values("MAE (CV)").iloc[0]["key"]
    test_table, test_preds = test_evaluation(train, test, use_title)
    return {"data": data, "train": train, "test": test, "cv": cv_table, "test_table": test_table,
            "test_preds": test_preds, "best": best}


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    clean, _ = run_pipeline(pd.read_csv(DEFAULT_CSV))
    RESULTS_DIR.mkdir(exist_ok=True)
    for use_title in (False, True):
        tag = "title" if use_title else "base"
        res = run_all(clean, use_title)
        print(f"\n===== use_title={use_title} | n={len(res['data'])} train={len(res['train'])} test={len(res['test'])}")
        print(res["cv"].round(3).to_string(index=False))
        print(res["test_table"].round(3).to_string(index=False))
        print("best by CV:", res["best"])
        res["cv"].to_csv(RESULTS_DIR / f"cv_{tag}.csv", index=False)
        res["test_table"].to_csv(RESULTS_DIR / f"test_{tag}.csv", index=False)
    data = build_dataset(clean)
    abl = feature_ablation(data)
    print("\nAblation (CV trên toàn bộ dữ liệu):")
    print(abl.round(3).to_string(index=False))
    abl.to_csv(RESULTS_DIR / "ablation.csv", index=False)
    print("\nlưu kết quả ở", RESULTS_DIR)
