"""Tiền xử lý data/job-features.csv cho phần phân tích.

Chạy độc lập để xem báo cáo từng bước:
    python analysis/preprocess.py

Mỗi bước có hàm riêng, dễ đọc và dễ sửa. Phần cần tinh chỉnh nhất là
SKILL_ALIASES (gộp các cách viết khác nhau của cùng một kỹ năng),
CITY_KEYWORDS (nhận diện thành phố) và LEVEL_RULES (đoán cấp bậc từ chức danh).
"""
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

import pandas as pd

DEFAULT_CSV = Path(__file__).resolve().parent.parent / "data" / "job-features.csv"
CLEAN_CSV = DEFAULT_CSV.with_name("job-clean.csv")

# ---------------------------------------------------------------- kỹ năng --
# Chỉ gộp các cách viết khác nhau của CÙNG một thứ. Không gộp framework vào
# ngôn ngữ (vd: spring-boot không bị gộp vào java).
SKILL_ALIASES = {
    "reactjs": "react", "react.js": "react",
    "node": "node.js", "nodejs": "node.js",
    "vue": "vue.js", "vuejs": "vue.js",
    "nextjs": "next.js", "expressjs": "express.js",
    "html5": "html",
    "golang": "go",
    "k8s": "kubernetes", "kubernetes-(k8s)": "kubernetes",
    "rest": "rest-api", "restful": "rest-api", "rest-full": "rest-api",
    "api-restful": "rest-api",
    "ms-sql": "sql-server", "sqlserver": "sql-server", "mssql-server": "sql-server",
    "ms-sql-server": "sql-server",
    "plsql": "pl/sql",
    "springboot": "spring-boot", "java-spring-boot": "spring-boot",
    "after-effect": "after-effects", "adobe-after-effect": "after-effects",
    "adobe-after-effects": "after-effects",
    "adobe-premiere": "premiere", "premiere-pro": "premiere",
    ".netcore": ".net-core",
    "ci/cd-tools": "ci/cd", "ci/cd-pipelines": "ci/cd",
    "excel-nâng-cao": "excel",
    "hệ-điều-hành-linux": "linux", "lập-trình-ios": "ios",
    # một ô chứa nhiều kỹ năng -> tách ra
    "agile/scrum": ["agile", "scrum"],
    "html/css": ["html", "css"],
    "c#/.net": ["c#", ".net"], ".net-c#": ["c#", ".net"],
    "gitlab-ci/cd": ["gitlab-ci", "ci/cd"],
}
# Nhãn chung chung đứng trước ngoặc, vd "database-(sql,-nosql)": bỏ nhãn, giữ phần trong ngoặc.
GENERIC_PREFIXES = {"database", "cloud", "containerization", "api", "tin-học-văn-phòng"}
_PAREN = re.compile(r"^(.*?)-?\((.*)\)$")


def _expand_token(token):
    """Một ô kỹ năng thô -> list kỹ năng đã chuẩn hóa."""
    t = str(token).strip().lower()
    if not t:
        return []
    if t in SKILL_ALIASES:
        v = SKILL_ALIASES[t]
        return list(v) if isinstance(v, (list, tuple)) else [v]
    m = _PAREN.match(t)
    if m and "," in m.group(2):
        base, inner = m.groups()
        parts = [] if (not base or base in GENERIC_PREFIXES) else [base]
        for item in inner.split(","):
            item = item.split(":")[-1].strip(" -")
            if item:
                parts.append(item)
        out = []
        for p in parts:
            v = SKILL_ALIASES.get(p, p)
            out += list(v) if isinstance(v, (list, tuple)) else [v]
        return out
    return [t]


def parse_skills(cell):
    """Ô JSON '["python","sql"]' -> list đã chuẩn hóa, bỏ trùng, giữ thứ tự."""
    try:
        raw = json.loads(cell) if isinstance(cell, str) else []
    except json.JSONDecodeError:
        raw = []
    seen, out = set(), []
    for token in raw:
        for s in _expand_token(token):
            if s not in seen:
                seen.add(s)
                out.append(s)
    return out


# -------------------------------------------------------------- thành phố --
def strip_accents(text):
    text = unicodedata.normalize("NFD", str(text).lower().replace("đ", "d"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


CITY_KEYWORDS = {
    "Hà Nội": r"ha noi|hanoi|\bhn\b|cau giay|ha dong|nam tu liem|bac tu liem|thanh xuan|"
              r"dong da|hai ba trung|hoang mai|long bien|ba dinh|hoa lac|tay ho|thach that",
    "TP.HCM": r"ho chi minh|\bhcmc?\b|sai gon|saigon|thu duc|binh thanh|tan binh|tan phu|"
              r"go vap|phu nhuan|binh tan|nha be|quan \d+|district \d+",
    "Đà Nẵng": r"da nang|danang",
}


def detect_cities(location):
    """Trả về list thành phố, theo thứ tự xuất hiện trong chuỗi địa điểm."""
    if not isinstance(location, str) or not location.strip():
        return []
    text = strip_accents(location)
    found = []
    for city, pattern in CITY_KEYWORDS.items():
        m = re.search(pattern, text)
        if m:
            found.append((m.start(), city))
    if not found:
        return ["Khác"]
    return [c for _, c in sorted(found)]


# ------------------------------------------------------------ cấp bậc -----
LEVEL_RULES = [  # thứ tự quan trọng: khớp quy tắc đầu tiên
    ("Intern", r"thuc tap|intern"),
    ("Lead/Manager", r"\blead\b|leader|manager|truong (phong|nhom|bo phan)|giam doc|head of|director|quan ly"),
    ("Senior", r"senior|\bsr\b|chuyen vien chinh|ky su chinh|expert|principal|staff"),
    ("Junior/Fresher", r"junior|\bjr\b|fresher|moi tot nghiep|entry|associate"),
]


def guess_level(title):
    text = strip_accents(title)
    for level, pattern in LEVEL_RULES:
        if re.search(pattern, text):
            return level
    return "Không nêu"


# ------------------------------------------------------------ kinh nghiệm --
EXP_ORDER = ["0 năm", "<2 năm", "2–3 năm", "4+ năm", "Không rõ"]


def exp_bucket(years):
    if pd.isna(years):
        return "Không rõ"
    if years == 0:
        return "0 năm"
    if years < 2:
        return "<2 năm"
    if years < 4:
        return "2–3 năm"
    return "4+ năm"


# ---------------------------------------------------------------- pipeline --
def quality_table(df, columns):
    """Số dòng có dữ liệu của từng trường chính."""
    n = len(df)
    rows = []
    for label, series in columns.items():
        have = int(series.sum())
        rows.append({"Trường": label, "Có dữ liệu": have, "Tỷ lệ": have / n if n else 0})
    return pd.DataFrame(rows)


def run_pipeline(raw):
    """raw: DataFrame đọc từ job-features.csv. Trả về (clean_df, info)."""
    steps = []
    df = raw.copy()
    steps.append({"Bước": "0. Dữ liệu thô", "Số dòng": len(df), "Ghi chú": "Đọc từ CSV"})

    raw_skill_lists = df["skills"].map(lambda c: json.loads(c) if isinstance(c, str) else [])
    before_quality = quality_table(df, {
        "Kỹ năng": raw_skill_lists.map(len) > 0,
        "Kinh nghiệm": df["experience_years_min"].notna(),
        "Lương (đủ 2 cận, VND/tháng)": df["salary_min_vnd_month"].notna() & df["salary_max_vnd_month"].notna(),
        "Nhóm vị trí (role)": df["role"].notna(),
        "Địa điểm": df["location"].notna(),
    })

    # 1. Phạm vi: chỉ giữ Việt Nam (country trống = tin do tool cào, vốn đã lọc Việt Nam)
    outside = df["country"].notna() & (df["country"] != "Việt Nam")
    df = df[~outside].copy()
    steps.append({"Bước": "1. Loại tin ngoài Việt Nam", "Số dòng": len(df),
                  "Ghi chú": f"Loại {int(outside.sum())} dòng (Nhật Bản, Mỹ)"})

    # 2. Chuẩn hóa kỹ năng
    alias_counter = Counter()
    for cell in df["skills"].tolist() + df["nice_to_have_skills"].tolist():
        try:
            tokens = json.loads(cell) if isinstance(cell, str) else []
        except json.JSONDecodeError:
            tokens = []
        for tok in tokens:
            new = _expand_token(tok)
            if new != [str(tok).strip().lower()]:
                alias_counter[(str(tok), " + ".join(new))] += 1
    df["skills"] = df["skills"].map(parse_skills)
    df["nice_skills"] = df["nice_to_have_skills"].map(parse_skills)
    df["all_skills"] = [list(dict.fromkeys(a + b)) for a, b in zip(df["skills"], df["nice_skills"])]
    steps.append({"Bước": "2. Chuẩn hóa kỹ năng", "Số dòng": len(df),
                  "Ghi chú": f"Gộp/tách {sum(alias_counter.values())} lần ghi kỹ năng ({len(alias_counter)} cách viết khác nhau)"})

    # 3. Bỏ tin trùng (cùng chức danh, công ty, địa điểm, kỹ năng, lương, kinh nghiệm)
    key = pd.DataFrame({
        "title": df["title"].astype(str).str.strip().str.lower(),
        "company": df["company"].fillna(""),
        "location": df["location"].fillna("").str.lower(),
        "skills": df["all_skills"].map(lambda l: "|".join(sorted(l))),
        "smin": df["salary_min_vnd_month"], "smax": df["salary_max_vnd_month"],
        "exp": df["experience_years_min"],
    })
    dup = key.duplicated(keep="first")
    df = df[~dup.values].copy()
    steps.append({"Bước": "3. Bỏ tin trùng", "Số dòng": len(df),
                  "Ghi chú": f"Loại {int(dup.sum())} dòng trùng nội dung"})

    # 4. Tạo các cột phục vụ phân tích
    df["cities"] = df["location"].map(detect_cities)
    df["city"] = df["cities"].map(lambda l: l[0] if l else "Không rõ")
    df["level"] = df["title"].map(guess_level)
    df["exp_bucket"] = pd.Categorical(df["experience_years_min"].map(exp_bucket),
                                      categories=EXP_ORDER, ordered=True)
    both = df["salary_min_vnd_month"].notna() & df["salary_max_vnd_month"].notna()
    df["salary_mid_trieu"] = ((df["salary_min_vnd_month"] + df["salary_max_vnd_month"]) / 2 / 1e6).where(both)
    df["is_it"] = df["role"].notna()
    df["source_group"] = "Tool cào 2026"
    df.loc[df["source"].str.startswith("VietJobs", na=False), "source_group"] = "VietJobs 2025"
    df.loc[df["source"].str.endswith("(Vn-IT-Job)", na=False), "source_group"] = "Vn-IT-Job"
    df.loc[df["source"].isin(["JobsGO", "CareerViet", "123job"]), "source_group"] = "JobsGO / CareerViet / 123job"
    df.loc[df["source"].str.startswith("TiniX ", na=False), "source_group"] = "TiniX 2022–2026"
    steps.append({"Bước": "4. Tạo cột mới", "Số dòng": len(df),
                  "Ghi chú": "cities/city, level, exp_bucket, salary_mid_trieu, is_it, source_group"})

    after_quality = quality_table(df, {
        "Kỹ năng": df["skills"].map(len) > 0,
        "Kinh nghiệm": df["experience_years_min"].notna(),
        "Lương (đủ 2 cận, VND/tháng)": df["salary_mid_trieu"].notna(),
        "Nhóm vị trí (role)": df["is_it"],
        "Địa điểm": df["city"] != "Không rõ",
    })

    alias_table = pd.DataFrame(
        [{"Viết trong dữ liệu": a, "Chuẩn hóa thành": b, "Số lần": n} for (a, b), n in alias_counter.items()],
        columns=["Viết trong dữ liệu", "Chuẩn hóa thành", "Số lần"],
    ).sort_values("Số lần", ascending=False).reset_index(drop=True)

    cols = ["job_id", "source", "source_url", "source_group", "title", "role", "is_it", "level", "company", "location",
            "city", "cities", "skills", "nice_skills", "all_skills", "experience_years_min", "exp_bucket",
            "salary_min_vnd_month", "salary_max_vnd_month", "salary_mid_trieu", "posted_at"]
    clean = df[cols].reset_index(drop=True)
    info = {"steps": pd.DataFrame(steps), "before": before_quality, "after": after_quality,
            "aliases": alias_table}
    return clean, info


def to_csv_ready(clean):
    """Danh sách -> chuỗi JSON để lưu CSV."""
    out = clean.copy()
    for col in ("cities", "skills", "nice_skills", "all_skills"):
        out[col] = out[col].map(lambda l: json.dumps(l, ensure_ascii=False))
    return out


# ------------------------------------------------------------- kỹ năng ----
def explode_skills(df, column):
    """Mỗi (tin, kỹ năng) một dòng. Kỹ năng đã bỏ trùng trong từng tin nên mỗi tin chỉ đếm 1 lần."""
    return df.explode(column).dropna(subset=[column]).rename(columns={column: "skill"})


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    clean, info = run_pipeline(pd.read_csv(DEFAULT_CSV))
    print(info["steps"].to_string(index=False))
    print(info["before"], info["after"], sep="\n\n")
    print(info["aliases"].head(15))
    clean_csv = to_csv_ready(clean)
    clean_csv.to_csv(CLEAN_CSV, index=False)
    print(f"\nĐã lưu {len(clean_csv)} dòng vào {CLEAN_CSV}")
