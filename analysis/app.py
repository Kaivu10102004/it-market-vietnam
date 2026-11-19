"""Giao diện web local: tiền xử lý + phân tích kỹ năng.

Chạy từ thư mục gốc của project:
    streamlit run analysis/app.py
"""
from collections import Counter
from itertools import combinations

import pandas as pd
import plotly.express as px
import streamlit as st

import model as ml
from preprocess import CLEAN_CSV, DEFAULT_CSV, EXP_ORDER, explode_skills, run_pipeline, to_csv_ready

st.set_page_config(page_title="Thị trường tuyển dụng IT Việt Nam", page_icon="📊", layout="wide")

SKILL_COLUMNS = {"Bắt buộc": "skills", "Ưu tiên (nice to have)": "nice_skills", "Cả hai": "all_skills"}


@st.cache_data(show_spinner="Đang đọc và xử lý dữ liệu...")
def load(file_bytes):
    raw = pd.read_csv(file_bytes if file_bytes is not None else DEFAULT_CSV)
    return raw, *run_pipeline(raw)


# ------------------------------------------------------------- thanh bên --
st.sidebar.title("📊 IT Job Market")
uploaded = st.sidebar.file_uploader("CSV khác (tuỳ chọn)", type="csv",
                                    help="Mặc định dùng data/job-features.csv. Cào thêm xong thì export lại rồi tải lên đây.")
if not uploaded and not DEFAULT_CSV.exists():
    st.error(f"Không thấy {DEFAULT_CSV}. Hãy chạy lệnh từ thư mục gốc của project hoặc tải CSV lên.")
    st.stop()
raw, clean, info = load(uploaded)

page = st.sidebar.radio("Trang", ["1. Tiền xử lý dữ liệu", "2. Kỹ năng được yêu cầu nhiều nhất", "3. Dự đoán lương"])
DATA_KEY = uploaded.name if uploaded else "default"


# ---------------------------------------------------------------- trang 1 --
def page_preprocess():
    st.title("1. Tiền xử lý dữ liệu")
    c = st.columns(4)
    c[0].metric("Dòng thô", f"{len(raw):,}")
    c[1].metric("Sau xử lý", f"{len(clean):,}")
    c[2].metric("Tin IT (có nhóm vị trí)", f"{int(clean.is_it.sum()):,}")
    c[3].metric("Tin có lương", f"{int(clean.salary_mid_trieu.notna().sum()):,}")

    st.subheader("Các bước đã làm")
    st.dataframe(info["steps"], hide_index=True, width="stretch")

    st.subheader("Chất lượng dữ liệu trước / sau")
    q = info["before"].merge(info["after"], on="Trường", suffixes=(" (trước)", " (sau)"))
    st.dataframe(q, hide_index=True, width="stretch",
                 column_config={"Tỷ lệ (trước)": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=1),
                                "Tỷ lệ (sau)": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=1)})
    st.caption("Nửa số tin chưa có nhóm vị trí là tin VietJobs không xác định được vai trò IT "
               "(thiết kế, kinh doanh...). Các trang phân tích mặc định chỉ lấy tin IT.")

    with st.expander("Kỹ năng đã được gộp / tách như thế nào"):
        st.dataframe(info["aliases"], hide_index=True, width="stretch")
        st.caption("Sửa bảng SKILL_ALIASES trong analysis/preprocess.py để gộp thêm.")

    st.subheader("Xem dữ liệu đã xử lý")
    only_it = st.checkbox("Chỉ tin IT", value=True, key="p1_it")
    view = clean[clean.is_it] if only_it else clean
    show = view[["title", "role", "level", "city", "skills", "experience_years_min", "salary_mid_trieu", "source_group"]]
    st.dataframe(show, hide_index=True, width="stretch", height=380)

    b1, b2 = st.columns(2)
    csv_bytes = to_csv_ready(clean).to_csv(index=False).encode("utf-8-sig")
    b1.download_button("⬇ Tải CSV đã xử lý", csv_bytes, "job-clean.csv", "text/csv")
    if b2.button(f"💾 Lưu vào {CLEAN_CSV.relative_to(CLEAN_CSV.parent.parent)}"):
        CLEAN_CSV.write_bytes(csv_bytes)
        st.success("Đã lưu.")


# ---------------------------------------------------------------- trang 2 --
def page_skills():
    st.title("2. Kỹ năng được yêu cầu nhiều nhất")

    with st.sidebar:
        st.markdown("### Bộ lọc")
        only_it = st.checkbox("Chỉ tin IT (có nhóm vị trí)", value=True)
        kind = st.radio("Loại kỹ năng", list(SKILL_COLUMNS), index=0)
        roles = sorted(clean.role.dropna().unique())
        sel_roles = st.multiselect("Nhóm vị trí", roles)
        sel_cities = st.multiselect("Thành phố", ["Hà Nội", "TP.HCM", "Đà Nẵng", "Khác"])
        sel_exp = st.multiselect("Kinh nghiệm yêu cầu", EXP_ORDER[:-1])
        sel_src = st.multiselect("Nguồn", sorted(clean.source_group.unique()))
        top_n = st.slider("Số kỹ năng hiển thị", 5, 40, 20)

    col = SKILL_COLUMNS[kind]
    f = clean
    if only_it:
        f = f[f.is_it]
    if sel_roles:
        f = f[f.role.isin(sel_roles)]
    if sel_cities:
        f = f[f.cities.map(lambda l: any(c in sel_cities for c in l))]
    if sel_exp:
        f = f[f.exp_bucket.isin(sel_exp)]
    if sel_src:
        f = f[f.source_group.isin(sel_src)]

    f = f[f[col].map(len) > 0]
    n_jobs = len(f)
    if n_jobs == 0:
        st.warning("Không có tin nào khớp bộ lọc.")
        return
    st.caption(f"Mẫu: **{n_jobs:,}** tin có thông tin kỹ năng. Mỗi kỹ năng chỉ đếm một lần trên mỗi tin; "
               "tỷ lệ = số tin nhắc đến / số tin trong mẫu.")
    if n_jobs < 30:
        st.warning("Mẫu dưới 30 tin, tỷ lệ chưa đáng tin.")

    ex = explode_skills(f, col)
    totals = ex.skill.value_counts()
    top = totals.head(top_n)

    # --- biểu đồ cột
    st.subheader(f"Top {top_n} kỹ năng")
    by_src = (ex[ex.skill.isin(top.index)].groupby(["skill", "source_group"]).size().reset_index(name="Số tin"))
    fig = px.bar(by_src, y="skill", x="Số tin", color="source_group", orientation="h",
                 category_orders={"skill": top.index.tolist()[::-1]},
                 labels={"skill": "", "source_group": "Nguồn"},
                 color_discrete_sequence=["#2563eb", "#f59e0b"])
    fig.update_layout(height=max(380, 24 * top_n), margin=dict(l=0, r=0, t=10, b=0), legend_title_text="")
    st.plotly_chart(fig, width="stretch")
    st.caption("Màu cho thấy kỹ năng đến từ nguồn nào. Nếu một nguồn chiếm gần hết cột, kết quả bị lệch theo nguồn đó "
               "(ví dụ Bosch và Grab chiếm phần lớn tin cào năm 2026).")

    table = pd.DataFrame({"Kỹ năng": top.index, "Số tin": top.values, "Tỷ lệ": top.values / n_jobs})
    with st.expander("Bảng số liệu"):
        st.dataframe(table, hide_index=True, width="stretch",
                     column_config={"Tỷ lệ": st.column_config.ProgressColumn(format="%.1f%%", min_value=0,
                                                                              max_value=float(table["Tỷ lệ"].max()))})
        full = pd.DataFrame({"Kỹ năng": totals.index, "Số tin": totals.values, "Tỷ lệ": totals.values / n_jobs})
        st.download_button("⬇ Tải toàn bộ bảng kỹ năng", full.to_csv(index=False).encode("utf-8-sig"),
                           "skill-counts.csv", "text/csv")

    # --- heatmap theo nhóm vị trí
    st.subheader("Kỹ năng theo nhóm vị trí")
    role_sizes = f.role.value_counts()
    roles_ok = role_sizes[role_sizes >= 20].index
    if len(roles_ok) >= 2:
        heat_skills = top.index[:15]
        sub = ex[ex.skill.isin(heat_skills) & ex.role.isin(roles_ok)]
        pivot = sub.groupby(["role", "skill"]).size().unstack(fill_value=0).reindex(index=roles_ok, columns=heat_skills, fill_value=0)
        pct = pivot.div(role_sizes[roles_ok], axis=0) * 100
        pct.index = [f"{r} (n={role_sizes[r]})" for r in pct.index]
        fig2 = px.imshow(pct, text_auto=".0f", aspect="auto", color_continuous_scale="Blues",
                         labels=dict(color="% tin"))
        fig2.update_layout(height=max(320, 34 * len(pct)), margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig2, width="stretch")
        st.caption("Mỗi ô là % tin trong nhóm vị trí đó nhắc đến kỹ năng. Chỉ hiển thị nhóm có từ 20 tin trở lên.")
    else:
        st.info("Cần ít nhất 2 nhóm vị trí có từ 20 tin để vẽ biểu đồ này.")

    # --- cặp kỹ năng đi cùng nhau
    st.subheader("Kỹ năng hay đi cùng nhau")
    pool = set(totals.head(40).index)
    pairs = Counter()
    for skills in f[col]:
        inter = sorted(set(skills) & pool)
        pairs.update(combinations(inter, 2))
    if pairs:
        top_pairs = pairs.most_common(15)
        pdf = pd.DataFrame({"Cặp": [f"{a} + {b}" for (a, b), _ in top_pairs],
                            "Số tin": [n for _, n in top_pairs]})
        fig3 = px.bar(pdf, y="Cặp", x="Số tin", orientation="h",
                      category_orders={"Cặp": pdf["Cặp"].tolist()[::-1]}, color_discrete_sequence=["#2563eb"])
        fig3.update_layout(height=420, margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig3, width="stretch")
        st.caption("Chỉ xét 40 kỹ năng phổ biến nhất. Cặp nổi lên thường là cặp gồm hai kỹ năng đều rất phổ biến.")


# ---------------------------------------------------------------- trang 3 --
@st.cache_data(show_spinner=False)
def run_experiments(_clean, key, use_title):
    return ml.run_all(_clean, use_title)


@st.cache_data(show_spinner=False)
def run_curves(_train, key, use_title):
    return ml.overfitting_curves(_train, use_title)


@st.cache_data(show_spinner=False)
def run_breakdown(_data, key, model_key, use_title):
    oof = ml.out_of_fold(_data, model_key, use_title)
    return (*ml.error_breakdown(_data, oof), ml.metrics(_data["salary_mid_trieu"].to_numpy(), oof.to_numpy()))


@st.cache_data(show_spinner=False)
def run_ablation(_data, key):
    return ml.feature_ablation(_data)


@st.cache_data(show_spinner=False)
def run_effects(_data, key, use_title):
    return ml.skill_effects(_data, use_title)


@st.cache_resource(show_spinner=False)
def final_model(_data, key, model_key, use_title):
    return ml.SalaryModel(_data, model_key, use_title)


def page_salary():
    st.title("3. Dự đoán lương")
    st.markdown(
        "**Bài toán (T, P, E):** dự đoán lương trung điểm (triệu VND/tháng) của tin tuyển dụng IT từ kỹ năng, "
        "kinh nghiệm, nhóm vị trí, thành phố và cấp bậc. Đây là bài toán **hồi quy có giám sát**. "
        "Độ đo: MAE, RMSE (triệu đồng) và R² trên dữ liệu chưa thấy.")
    with st.sidebar:
        st.markdown("### Tuỳ chọn mô hình")
        use_title = st.checkbox("Thêm từ trong chức danh làm đặc trưng", value=False,
                                help="Thường cải thiện sai số nhưng dễ overfit hơn, nhất là với hồi quy tuyến tính.")

    data = ml.build_dataset(clean)
    if len(data) < 100:
        st.warning(f"Chỉ có {len(data)} tin IT đủ lương và kinh nghiệm, quá ít để huấn luyện.")
        return
    with st.spinner("Đang chạy thí nghiệm (lần đầu mất vài chục giây, các lần sau dùng bộ nhớ đệm)..."):
        res = run_experiments(clean, DATA_KEY, use_title)
        curves = run_curves(res["train"], DATA_KEY, use_title)
    cv, test_table, best = res["cv"], res["test_table"], res["best"]

    c = st.columns(4)
    c[0].metric("Tin dùng để học", f"{len(data):,}")
    c[1].metric("Train / Test", f"{len(res['train'])} / {len(res['test'])}")
    c[2].metric("Lương trung vị", f"{data.salary_mid_trieu.median():.1f} triệu")
    c[3].metric("Mô hình tốt nhất theo CV", ml.MODEL_LABELS[best])
    st.info("Dữ liệu lương gần như toàn bộ từ VietJobs 2025 (TopCV). Mô hình phản ánh thị trường trong mẫu này, "
            "chưa kiểm chứng trên tin mới. Chia train/test một lần, test chỉ dùng để báo cáo cuối.")

    tabs = st.tabs(["Dữ liệu", "So sánh mô hình", "Overfitting", "Kết quả trên test", "Kỹ năng và lương", "Thử dự đoán"])

    with tabs[0]:
        a, b = st.columns(2)
        fig = px.histogram(data, x="salary_mid_trieu", nbins=30, labels={"salary_mid_trieu": "Lương trung điểm (triệu/tháng)"},
                           color_discrete_sequence=["#2563eb"])
        fig.update_layout(height=340, margin=dict(l=0, r=0, t=30, b=0), title="Phân bố lương")
        a.plotly_chart(fig, width="stretch")
        fig = px.box(data, x="exp_bucket", y="salary_mid_trieu", category_orders={"exp_bucket": EXP_ORDER[:-1]},
                     labels={"exp_bucket": "Kinh nghiệm yêu cầu", "salary_mid_trieu": "Lương (triệu/tháng)"},
                     color_discrete_sequence=["#2563eb"])
        fig.update_layout(height=340, margin=dict(l=0, r=0, t=30, b=0), title="Lương theo kinh nghiệm")
        b.plotly_chart(fig, width="stretch")
        st.caption("Lương lệch phải (một số ít tin lương rất cao), nên mô hình học trên thang log. "
                   "Kinh nghiệm là tín hiệu mạnh nhất.")

    with tabs[1]:
        st.markdown("Cross-validation 5-fold lặp 3 lần trên tập train. **MAE càng thấp càng tốt, R² càng cao càng tốt.**")
        show = cv.drop(columns="key").copy()
        st.dataframe(show.round(3), hide_index=True, width="stretch")
        long = cv.melt(id_vars="Mô hình", value_vars=["MAE (train)", "MAE (CV)"], var_name="Loại", value_name="MAE (triệu)")
        fig = px.bar(long, x="Mô hình", y="MAE (triệu)", color="Loại", barmode="group",
                     color_discrete_sequence=["#94a3b8", "#2563eb"])
        fig.update_layout(height=380, margin=dict(l=0, r=0, t=10, b=0), xaxis_title="")
        st.plotly_chart(fig, width="stretch")
        st.caption("Cột train thấp hơn nhiều cột CV nghĩa là mô hình học thuộc tập huấn luyện (overfitting).")

    with tabs[2]:
        st.markdown("Tăng độ phức tạp của mô hình thì sai số train luôn giảm, còn sai số trên dữ liệu chưa thấy "
                    "giảm rồi tăng lại (hoặc đi ngang).")
        a, b = st.columns(2)
        r = curves["ridge"].melt(id_vars="alpha", var_name="Loại", value_name="MAE")
        fig = px.line(r, x="alpha", y="MAE", color="Loại", log_x=True, markers=True,
                      title="Ridge: tăng regularization (alpha) → mô hình đơn giản hơn",
                      color_discrete_sequence=["#94a3b8", "#2563eb"])
        fig.update_layout(height=360, margin=dict(l=0, r=0, t=40, b=0), legend_title_text="")
        a.plotly_chart(fig, width="stretch")
        r = curves["rf"].melt(id_vars="max_depth", var_name="Loại", value_name="MAE")
        fig = px.line(r, x="max_depth", y="MAE", color="Loại", markers=True,
                      title="Random Forest: tăng độ sâu cây → mô hình phức tạp hơn",
                      color_discrete_sequence=["#94a3b8", "#2563eb"])
        fig.update_layout(height=360, margin=dict(l=0, r=0, t=40, b=0), legend_title_text="")
        b.plotly_chart(fig, width="stretch")
        st.caption("Ridge: alpha quá nhỏ (ít ràng buộc) thì CV tệ hơn, alpha vừa phải tốt nhất. "
                   "Random Forest: sai số train giảm mãi khi cây sâu hơn nhưng CV gần như không cải thiện từ độ sâu khoảng 6.")

    with tabs[3]:
        st.markdown(f"Mô hình được chọn theo CV trên tập train: **{ml.MODEL_LABELS[best]}**. "
                    "Bảng dưới là kết quả của từng mô hình trên tập test (chưa từng dùng khi chọn mô hình).")
        st.dataframe(test_table.drop(columns="key").round(3), hide_index=True, width="stretch")
        st.caption(f"Tập test chỉ có {len(res['test'])} tin nên thứ hạng giữa các mô hình có thể đổi theo cách chia "
                   "(độ lệch chuẩn MAE giữa các fold CV khoảng 0.6–0.9 triệu). Hãy tin bảng CV hơn bảng test khi so sánh mô hình.")
        key = st.selectbox("Xem dự đoán của mô hình", list(ml.MODEL_LABELS), index=list(ml.MODEL_LABELS).index(best),
                           format_func=ml.MODEL_LABELS.get)
        sc = pd.DataFrame({"Thực tế": res["test"]["salary_mid_trieu"], "Dự đoán": res["test_preds"][key],
                           "Vị trí": res["test"]["role"], "Chức danh": res["test"]["title"]})
        top = float(max(sc["Thực tế"].max(), sc["Dự đoán"].max()))
        fig = px.scatter(sc, x="Thực tế", y="Dự đoán", hover_data=["Chức danh", "Vị trí"], color_discrete_sequence=["#2563eb"],
                         labels={"Thực tế": "Lương thực tế (triệu)", "Dự đoán": "Lương dự đoán (triệu)"})
        fig.add_shape(type="line", x0=0, y0=0, x1=top, y1=top, line=dict(dash="dash", color="#94a3b8"))
        fig.update_layout(height=420, margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig, width="stretch")
        st.caption("Điểm càng gần đường chéo càng chính xác.")

        by_role, by_exp, oof_m = run_breakdown(data, DATA_KEY, best, use_title)
        st.markdown("**Sai số theo nhóm** (dự đoán out-of-fold trên toàn bộ dữ liệu, mô hình tốt nhất theo CV). "
                    f"MAE chung {oof_m['MAE']:.2f} triệu, R² {oof_m['R²']:.2f}.")
        a, b = st.columns(2)
        a.dataframe(by_role.round(2), hide_index=True, width="stretch")
        b.dataframe(by_exp.round(2), hide_index=True, width="stretch")
        st.caption("Sai số tuyệt đối lớn hơn ở nhóm lương cao (4+ năm, Data/AI, DevOps). Sai số tương đối "
                   "mới là thứ cần so sánh khi đánh giá nhóm.")

    with tabs[4]:
        eff = run_effects(data, DATA_KEY, use_title)
        st.markdown("Lasso tự loại bỏ kỹ năng không đóng góp. Các kỹ năng còn lại, khi giữ nguyên kinh nghiệm, vị trí, "
                    "thành phố và cấp bậc, đi kèm mức chênh lương như sau.")
        if eff.empty:
            st.info("Lasso không giữ kỹ năng nào: kỹ năng không giải thích thêm được lương so với kinh nghiệm và vị trí.")
        else:
            fig = px.bar(eff, y="Kỹ năng", x="% chênh lương", orientation="h", hover_data=["Số tin"],
                         category_orders={"Kỹ năng": eff["Kỹ năng"].tolist()[::-1]}, color_discrete_sequence=["#2563eb"])
            fig.update_layout(height=max(300, 28 * len(eff)), margin=dict(l=0, r=0, t=10, b=0))
            st.plotly_chart(fig, width="stretch")
        st.markdown("**Mỗi nhóm đặc trưng đóng góp bao nhiêu?** Thêm dần từng nhóm, đo bằng cross-validation trên toàn bộ dữ liệu.")
        with st.spinner("Đang chạy thí nghiệm bỏ/thêm đặc trưng..."):
            abl = run_ablation(data, DATA_KEY)
        st.dataframe(abl.round(3), hide_index=True, width="stretch")
        st.warning("Đây là tương quan trong mẫu, không phải quan hệ nhân quả. Hiệu ứng nhỏ (vài phần trăm) và mẫu hạn chế, "
                   "nên đừng đọc thành 'học AWS thì lương tăng 15%'. Điểm đáng chú ý là kỹ năng giải thích được rất ít "
                   "so với kinh nghiệm và vị trí.")

    with tabs[5]:
        key = st.selectbox("Mô hình dùng để dự đoán", list(ml.MODEL_LABELS)[2:], index=list(ml.MODEL_LABELS)[2:].index(best),
                           format_func=ml.MODEL_LABELS.get, key="final_key")
        with st.spinner("Đang huấn luyện mô hình trên toàn bộ dữ liệu..."):
            fm = final_model(data, DATA_KEY, key, use_title)
        a, b = st.columns(2)
        role = a.selectbox("Nhóm vị trí", sorted(data.role.unique()))
        city = a.selectbox("Thành phố", ["Hà Nội", "TP.HCM", "Đà Nẵng", "Khác"])
        level = a.selectbox("Cấp bậc", ["Không nêu", "Intern", "Junior/Fresher", "Senior", "Lead/Manager"])
        years = b.number_input("Số năm kinh nghiệm yêu cầu", 0.0, 15.0, 2.0, 0.5)
        title = b.text_input("Chức danh (tuỳ chọn)", "Backend Developer") if use_title else ""
        skills = st.multiselect("Kỹ năng", fm.skill_vocab, default=[s for s in ("python", "sql") if s in fm.skill_vocab])
        pred, lo, hi = fm.predict(role, city, level, years, skills, title)
        st.metric("Lương dự đoán", f"{pred:.1f} triệu/tháng")
        st.markdown(f"Khoảng dự đoán 80%: **{lo:.1f} – {hi:.1f} triệu/tháng** (tính từ phân bố sai số out-of-fold).")
        st.caption("Chỉ có các kỹ năng xuất hiện từ 8 tin trở lên trong tập học được đưa vào mô hình. "
                   "Dự đoán là lương trung điểm công bố trong tin tuyển dụng, không phải lương thực nhận.")


if page.startswith("1"):
    page_preprocess()
elif page.startswith("2"):
    page_skills()
else:
    page_salary()
