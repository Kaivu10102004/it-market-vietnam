"""Chấm điểm CV trên thang 100: kỹ năng 50, kinh nghiệm 25, trình bày 25.

Chạy thử:  python analysis/cv_score.py CV.pdf
           python analysis/cv_score.py CV.pdf "Backend" 2   (ép vị trí và số năm)
"""
import re
import sys

from cv_analysis import SMALL_SAMPLE, canonical
from cv_reader import split_sections
from preprocess import strip_accents

MIN_SKILLS = 3      # tin ghi quá ít kỹ năng dễ khớp 100% dù không nói lên gì
TOP_SHARE = 0.2     # lấy trung bình nhóm tin khớp nhất
SECTION_POINTS = {"education": 3, "experience": 4, "projects": 3, "skills": 4}
CONTACT_POINTS, LINK_POINTS, METRIC_POINTS = 3, 4, 4
METRIC_LINES = 3    # số dòng thành tích có số liệu để đạt trọn điểm

_CONTACT = re.compile(r"[\w.+-]+@[\w-]+\.\w+|(?<!\d)(?:\+84|0)(?:[ .-]?\d){9}(?!\d)")
_LINK = re.compile(r"(?:github|gitlab)\.(?:com|io)/[\w-]+|[\w-]+\.(?:github|gitlab)\.io|behance\.net/\w+|"
                   r"portfolio\s*:?\s*(?:https?://|www\.)\S+")
# Số kèm đơn vị đo kết quả; ngày tháng và số phiên bản không được tính.
_METRIC = re.compile(r"\d+(?:[.,]\d+)*\s*\+?\s*(?:%|(?:x|k|ms|users?|nguoi dung|requests?|rps|khach hang|"
                     r"giay|seconds?|trieu|ty|records?|ban ghi|transactions?|giao dich|downloads?|luot)\b)")


def match_jobs(jobs, role, skills):
    """Tỷ lệ kỹ năng CV đáp ứng ở từng tin của vị trí, xếp giảm dần (bước 4 dùng lại)."""
    have = canonical(skills)
    wanted = jobs[jobs.role == role].skills.map(canonical)
    wanted = wanted[wanted.map(len) >= MIN_SKILLS]
    return wanted.map(lambda s: len(s & have) / len(s)).astype(float).sort_values(ascending=False)


def skill_score(jobs, role, skills):
    ratios = match_jobs(jobs, role, skills)
    if ratios.empty:
        return {"points": 0.0, "max": 50, "jobs": 0, "small_sample": True, "coverage": None}
    coverage = float(ratios.head(max(1, round(len(ratios) * TOP_SHARE))).mean())
    return {"points": round(50 * coverage, 1), "max": 50, "jobs": len(ratios),
            "small_sample": len(ratios) < SMALL_SAMPLE, "coverage": round(coverage, 3)}


def experience_score(jobs, role, years):
    """Điểm = tỷ lệ tin cùng vị trí có yêu cầu tối thiểu không vượt số năm của CV."""
    required = jobs[jobs.role == role].experience_years_min.dropna()
    share = None if years is None or required.empty else float((required <= years).mean())
    return {"points": round(25 * share, 1) if share is not None else 0.0, "max": 25, "jobs": len(required),
            "small_sample": len(required) < SMALL_SAMPLE, "years": years,
            "share_met": None if share is None else round(share, 3)}


def presentation_checks(content):
    """Những gì cần giữ lại từ văn bản CV để chấm trình bày (không chứa nội dung CV)."""
    sections = split_sections(content)
    text = strip_accents(content)
    results = "\n".join(strip_accents(sections.get(k, "")) for k in ("experience", "projects"))
    metric_lines = sum(1 for line in results.splitlines() if _METRIC.search(line))

    found = {"contact": bool(_CONTACT.search(text)), "link": bool(_LINK.search(text)),
             "metric_lines": metric_lines}
    found.update({name: bool(sections.get(name, "").strip()) for name in SECTION_POINTS})
    return found


def presentation_from(found):
    """Chấm điểm trình bày từ kết quả của presentation_checks."""
    metric_lines = found["metric_lines"]
    checks = {"contact": CONTACT_POINTS if found["contact"] else 0}
    checks.update({name: points if found[name] else 0 for name, points in SECTION_POINTS.items()})
    checks["link"] = LINK_POINTS if found["link"] else 0
    checks["metrics"] = round(METRIC_POINTS * min(metric_lines, METRIC_LINES) / METRIC_LINES, 1)
    return {"points": round(sum(checks.values()), 1), "max": 25,
            "checks": checks, "metric_lines": metric_lines}


def presentation_score(content):
    return presentation_from(presentation_checks(content))


def score_cv(jobs, role, skills, years, content):
    """jobs: DataFrame đã qua run_pipeline; content: văn bản CV."""
    parts = {
        "skills": skill_score(jobs, role, skills),
        "experience": experience_score(jobs, role, years),
        "presentation": presentation_score(content),
    }
    return {"role": role, "total": round(sum(p["points"] for p in parts.values())), "parts": parts}


def main(argv):
    import io
    from pathlib import Path
    from types import SimpleNamespace

    if not argv:
        sys.exit('Cách dùng: cv_score.py CV.pdf|docx|txt ["VỊ_TRÍ"] [số_năm]')
    # Dùng đúng bộ đọc CV của website.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "salary_site"))
    import app

    file = SimpleNamespace(filename=argv[0], stream=io.BytesIO(Path(argv[0]).read_bytes()))
    content = app.extract_text(file)
    profile = app.suggest_profile(content)
    role = argv[1] if len(argv) > 1 else profile["role"]
    years = float(argv[2]) if len(argv) > 2 else profile["years"]
    report = score_cv(app.clean[app.clean.is_it], role, profile["all_skills"], years, content)

    print("Kỹ năng đọc được:", ", ".join(profile["all_skills"]) or "không có")
    print("Số năm kinh nghiệm:", "không đọc được" if years is None else years)
    print(f"{report['role']}: {report['total']}/100")
    for name, part in report["parts"].items():
        print(f"  {name:<13} {part['points']}/{part['max']}  {part}")

    from cv_jobs import recommend_jobs  # nhập tại đây để tránh nhập vòng
    city = profile["city"]
    print("\nTin tương tự (dữ liệu lịch sử, chưa chắc còn tuyển):")
    for n, job in enumerate(recommend_jobs(app.clean[app.clean.is_it], role, profile["all_skills"], years, city), 1):
        need = "không nêu" if job["required_years"] is None else f"{job['required_years']:g}+ năm"
        print(f"{n}. {job['title']} - {job['company'] or 'không rõ công ty'} ({job['city']}, {need})")
        print("   Khớp:", ", ".join(job["matched"]))
        print("   Thiếu:", ", ".join(job["missing"]) or "không")
        if job["url"]:
            print("  ", job["url"])

    from cv_advice import quick_fixes, skills_to_learn
    print("\nSửa được ngay:")
    for fix in quick_fixes(content, app.skill_patterns, app.skill_aliases):
        note = f"+{fix['gain']:g} điểm" if fix["gain"] else "không đổi điểm"
        print(f"- [{note}] {fix['text']}")
    print("\nCần học hoặc làm thêm (chỉ ghi vào CV khi bạn thật sự có):")
    for row in skills_to_learn(app.clean[app.clean.is_it], role, profile["all_skills"]):
        print(f"- {row['skill']}: {row['jobs']} tin yêu cầu, +{row['gain']:g} điểm, "
              f"khớp thêm {row['new_matches']} tin")
        print("  Luyện:", row["idea"])


if __name__ == "__main__":
    main(sys.argv[1:])
