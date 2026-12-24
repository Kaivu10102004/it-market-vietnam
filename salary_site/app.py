"""Website báo cáo và dự đoán lương từ thông tin tuyển dụng."""
import io
import math
import os
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path
from threading import Lock

# dyld reads its fallback search path at startup, before LightGBM loads.
if __name__ == "__main__" and sys.platform == "darwin":
    import sysconfig
    omp = Path(sysconfig.get_path("platlib")) / "sklearn" / ".dylibs"
    search = os.environ.get("DYLD_FALLBACK_LIBRARY_PATH", "/usr/local/lib:/usr/lib")
    if (omp / "libomp.dylib").is_file() and str(omp) not in search.split(":"):
        env = dict(os.environ, DYLD_FALLBACK_LIBRARY_PATH=f"{omp}:{search}")
        os.execve(sys.executable, [sys.executable, *sys.argv], env)

import pandas as pd
from docx import Document
from flask import Flask, Request, jsonify, render_template, request, send_file
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))

from cv_advice import SHORT_FORMS, cv_facts, fixes_from, skills_to_learn
from cv_analysis import analyze_market
from cv_jobs import recommend_jobs
from cv_reader import RoleSuggester, experience_years, find_skills
from cv_score import experience_score, presentation_from, skill_score
from model import SalaryModel, build_dataset
from preprocess import DEFAULT_CSV, SKILL_ALIASES, detect_cities, guess_level, run_pipeline, strip_accents

from report_charts import SOURCES, model_chart, salary_charts, skill_chart

REPORT = ROOT / "Báo cáo IT4930 - Thị trường tuyển dụng IT Việt Nam.pdf"
MAX_FILE = 5 * 1024 * 1024


class MemoryRequest(Request):
    """Giữ tệp tải lên trong RAM. Mặc định Werkzeug ghi tệp trên 500 KB ra đĩa tạm."""

    def _get_file_stream(self, total_content_length, content_type, filename=None, content_length=None):
        return io.BytesIO()


app = Flask(__name__)
app.request_class = MemoryRequest
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE + 64 * 1024
raw_jobs = pd.read_csv(DEFAULT_CSV)
clean, _ = run_pipeline(raw_jobs)
training_data = build_dataset(clean)
salary_by_source = list(training_data.source_group.value_counts().items())
roles = sorted(training_data.role.unique())
it_jobs = clean[clean.is_it]
skill_jobs = clean[clean.is_it & clean.skills.map(len).gt(0)]
skill_roles = sorted(skill_jobs.role.unique())
python_rate = 100 * skill_jobs.skills.map(lambda skills: "python" in skills).sum() / max(1, len(skill_jobs))
source_counts = [int(clean.source_group.eq(source).sum()) for source in SOURCES]
salary_hist, experience_salary = salary_charts(training_data)
model_mae = model_chart(ROOT / "analysis" / "results")


cities = sorted(training_data.city.unique())
levels = sorted(training_data.level.unique())
counts = Counter(skill for skills in training_data.skills for skill in skills)
vocabulary = sorted(skill for skill, count in counts.items() if count >= 8)
# Từ vựng để đọc CV rộng hơn từ vựng của mô hình lương.
cv_counts = Counter(skill for skills in skill_jobs.skills for skill in skills)
cv_vocabulary = {skill for skill, count in cv_counts.items() if count >= 8} | set(vocabulary)
role_suggester = RoleSuggester(skill_jobs)
skill_aliases = {**{skill: skill for skill in cv_vocabulary}, **SKILL_ALIASES}
skill_patterns = {
    skill: re.compile(r"(?<![\w+#.])" + re.escape(strip_accents(skill)).replace(r"\-", r"[-\s]+") + r"(?![\w+#])")
    for skill in skill_aliases
}
skill_aliases_values = {item for value in skill_aliases.values()
                        for item in (value if isinstance(value, list) else [value])}
model = None
voting_model = None
stacking_model = None
VOTING_ENABLED = os.environ.get("IT_MARKET_VOTING") == "1"
model_lock = Lock()

ROLE_HINTS = {
    "Data / AI": r"data scientist|data analyst|data engineer|machine learning|ky su du lieu|phan tich du lieu",
    "Backend": r"back[ -]?end", "Frontend": r"front[ -]?end",
    "Full Stack": r"full[ -]?stack", "DevOps / Cloud": r"devops|cloud engineer|site reliability",
    "QA / Testing": r"\bqa\b|tester|kiem thu", "Mobile": r"mobile developer|ios developer|android developer",
    "Software Engineering": r"software engineer|software developer|lap trinh vien|ky su phan mem",
}


def extract_text(file):
    raw = file.stream.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE:
        raise ValueError("CV vượt quá 5 MB.")
    ext = Path(file.filename).suffix.lower()
    if ext == ".txt":
        return raw.decode("utf-8-sig")
    if ext == ".pdf":
        pdf = PdfReader(io.BytesIO(raw))
        if pdf.is_encrypted or len(pdf.pages) > 15:
            raise ValueError("Hãy chọn PDF không khóa và tối đa 15 trang.")
        return "\n".join(page.extract_text() or "" for page in pdf.pages)
    if ext == ".docx":
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if sum(item.file_size for item in archive.infolist()) > 30 * 1024 * 1024:
                raise ValueError("Nội dung DOCX quá lớn.")
        doc = Document(io.BytesIO(raw))
        paragraphs = [p.text for p in doc.paragraphs]
        paragraphs.extend(cell.text for table in doc.tables for row in table.rows for cell in row.cells)
        return "\n".join(paragraphs)
    raise ValueError("Chọn tệp PDF, DOCX hoặc TXT.")


def suggest_profile(content):
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    title, role = "", ""
    for line in lines[:30]:
        if len(line) > 90:
            continue
        hint = next((key for key, rule in ROLE_HINTS.items() if re.search(rule, strip_accents(line))), "")
        if hint in roles:
            title, role = line, hint
            break
    skills = find_skills(content, skill_patterns, skill_aliases) & cv_vocabulary
    suggested = [r for r in role_suggester.rank(skills, role, top=len(role_suggester.profiles)) if r in roles][:3]
    role = role or (suggested[0] if suggested else "")
    places = detect_cities(content[:2500])
    return {
        "title": title, "role": role,
        "city": next((place for place in places if place in cities and place != "Khác"), ""),
        "level": guess_level(title),
        "years": experience_years(content),
        "skills": sorted(skills.intersection(vocabulary)),
        "all_skills": sorted(skills),
        "roles": suggested,
    }


@app.template_filter("vi")
def vietnamese_number(value, digits=0):
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


@app.get("/")
def index():
    role = request.args.get("skill_role", "")
    if role not in skill_roles:
        role = ""
    skill_count, top_skills = skill_chart(skill_jobs, role)
    return render_template(
        "index.html", roles=roles, cities=cities, levels=levels, skills=sorted(cv_vocabulary),
        voting_enabled=VOTING_ENABLED, has_report=REPORT.is_file(), skill_role=role, skill_roles=skill_roles,
        skill_count=skill_count, top_skills=top_skills, salary_hist=salary_hist,
        experience_salary=experience_salary, model_mae=model_mae,
        salary_sample=len(training_data), skill_sample=len(skill_jobs),
        salary_by_source=salary_by_source,
        raw_size=len(raw_jobs), python_rate=python_rate, source_counts=source_counts,
        imported_count=source_counts[2], board_count=source_counts[3], tinix_count=source_counts[4],
    )


@app.get("/bao-cao.pdf")
def report():
    if not REPORT.is_file():
        return "Chưa có tệp báo cáo.", 404
    return send_file(REPORT, mimetype="application/pdf", download_name=REPORT.name)


@app.errorhandler(413)
def too_large(_):
    return jsonify(error="CV vượt quá 5 MB."), 413


@app.post("/api/cv")
def read_cv():
    file = request.files.get("cv")
    if not file or not file.filename:
        return jsonify(error="Hãy chọn một tệp CV."), 400
    try:
        content = extract_text(file).strip()
    except (ValueError, UnicodeError) as err:
        return jsonify(error=str(err) if type(err) is ValueError else "Hãy lưu tệp TXT theo mã UTF-8."), 400
    except Exception:
        return jsonify(error="Không đọc được tệp. Hãy kiểm tra định dạng hoặc thử tệp khác."), 422
    if len(content) < 15:
        return jsonify(error="Không tìm thấy văn bản trong tệp. Hãy thử CV có thể bôi đen văn bản hoặc nhập thông tin bên dưới."), 422
    content = content[:100_000]
    return jsonify(**suggest_profile(content), cv=cv_facts(content, skill_patterns, skill_aliases))


def parse_profile(data, allowed_skills):
    """Kiểm tra hồ sơ người dùng đã xác nhận. Sai thì ValueError kèm lời báo."""
    if not isinstance(data, dict):
        raise ValueError("Thông tin hồ sơ không hợp lệ.")
    try:
        years = float(data.get("years"))
    except (ValueError, TypeError, OverflowError):
        raise ValueError("Điền số năm kinh nghiệm hợp lệ.") from None
    title, role, city, level, skills = (data.get(key) for key in ("title", "role", "city", "level", "skills"))
    if (not isinstance(title, str) or not title.strip() or len(title) > 120
            or role not in roles or city not in cities or level not in levels
            or not math.isfinite(years) or not 0 <= years <= 50
            or not isinstance(skills, list)
            or any(not isinstance(skill, str) or skill not in allowed_skills for skill in skills)):
        raise ValueError("Kiểm tra chức danh, vị trí, thành phố, cấp bậc và kỹ năng.")
    selected = data.get("salary_model", "stack")
    if selected not in ("stack", "rf") and not (VOTING_ENABLED and selected == "vote"):
        raise ValueError("Mô hình lương không khả dụng.")
    return {"salary_model": selected, "title": title.strip(), "role": role, "city": city, "level": level,
            "years": years, "skills": sorted(set(skills))}


def predict_salary(profile):
    global model, voting_model, stacking_model
    with model_lock:
        if profile.get("salary_model", "stack") == "stack":
            if stacking_model is None:
                from benchmark import EnsembleSalaryModel
                stacking_model = EnsembleSalaryModel(training_data, "stack")
            active = stacking_model
        elif profile.get("salary_model") == "vote":
            if voting_model is None:
                from benchmark import EnsembleSalaryModel
                voting_model = EnsembleSalaryModel(training_data)
            active = voting_model
        else:
            if model is None:
                model = SalaryModel(training_data, "rf", use_title=True)
            active = model
    # Mô hình lương chỉ biết từ vựng riêng của nó.
    skills = [skill for skill in profile["skills"] if skill in vocabulary]
    point, low, high = active.predict(profile["role"], profile["city"], profile["level"],
                                     profile["years"], skills, profile["title"])
    return {"estimate": round(float(point), 1), "low": round(float(low), 1), "high": round(float(high), 1)}


def parse_cv_facts(facts):
    """Thông tin mục CV do trình duyệt gửi lại. None nếu người dùng chưa tải CV."""
    if facts is None:
        return None
    flags = ("contact", "education", "experience", "projects", "skills", "link")
    if (not isinstance(facts, dict)
            or any(not isinstance(facts.get(key), bool) for key in flags)
            or type(facts.get("metric_lines")) is not int or not 0 <= facts["metric_lines"] <= 100_000
            or not isinstance(facts.get("unlisted"), list)
            or any(not isinstance(s, str) or s not in skill_aliases_values for s in facts["unlisted"])
            or not isinstance(facts.get("short_forms"), list)
            or any(not isinstance(s, str) or s not in SHORT_FORMS for s in facts["short_forms"])):
        raise ValueError("Thông tin các mục CV không hợp lệ. Hãy tải lại CV.")
    return facts


@app.post("/api/luong")
def estimate():
    try:
        profile = parse_profile(request.get_json(silent=True), vocabulary)
    except ValueError as err:
        return jsonify(error=str(err)), 400
    return jsonify(predict_salary(profile))


@app.post("/api/phan-tich")
def analyze():
    data = request.get_json(silent=True)
    try:
        profile = parse_profile(data, cv_vocabulary)
        facts = parse_cv_facts(data.get("cv"))
    except ValueError as err:
        return jsonify(error=str(err)), 400
    role, years, skills = profile["role"], profile["years"], profile["skills"]
    parts = {
        "skills": skill_score(it_jobs, role, skills),
        "experience": experience_score(it_jobs, role, years),
        # Chưa tải CV thì không chấm được trình bày, và không có điểm tổng.
        "presentation": None if facts is None else presentation_from(facts),
    }
    total = None if facts is None else round(sum(part["points"] for part in parts.values()))
    market = analyze_market(it_jobs, role, skills)
    return jsonify(
        score={"role": role, "total": total, "parts": parts},
        salary=predict_salary(profile), salary_model=profile["salary_model"],
        market={key: market[key] for key in ("jobs", "skill_jobs", "small_sample", "salary")},
        jobs=recommend_jobs(it_jobs, role, skills, years, profile["city"]),
        fixes=None if facts is None else fixes_from(facts),
        learn=skills_to_learn(it_jobs, role, skills),
    )


@app.after_request
def no_store(response):
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8766)
