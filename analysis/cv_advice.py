"""Gợi ý sửa CV. Điểm tăng được tính bằng cách chấm lại hồ sơ giả định."""
import re

from cv_analysis import analyze_market, canonical
from cv_reader import find_skills, split_sections
from cv_score import match_jobs, presentation_checks, presentation_from, skill_score
from preprocess import strip_accents

GOOD_MATCH = 0.7   # đáp ứng từ 70% kỹ năng thì coi là "khớp" tin
GENERIC = {"api", "devops", "lập-trình", "it", "software"}
SHORT_FORMS = {"k8s": "Kubernetes", "js": "JavaScript", "ts": "TypeScript", "postgres": "PostgreSQL",
               "mongo": "MongoDB", "tf": "Terraform"}
SECTION_NAMES = {"contact": "email hoặc số điện thoại", "education": "mục Học vấn",
                 "experience": "mục Kinh nghiệm", "projects": "mục Dự án", "skills": "mục Kỹ năng",
                 "link": "link GitHub hoặc portfolio"}
PROJECT_IDEAS = [
    ({"docker", "kubernetes", "ci/cd", "aws", "azure", "gcp", "linux", "jenkins", "terraform"},
     "Đóng gói một web nhỏ bằng Docker, tự chạy test và triển khai qua CI/CD."),
    ({"react", "vue.js", "angular", "next.js", "html", "css", "javascript", "typescript"},
     "Làm trang quản lý công việc có đăng nhập, tìm kiếm, phân trang, chạy tốt trên điện thoại."),
    ({"mysql", "postgresql", "sql", "sql-server", "mongodb", "redis", "oracle"},
     "Thiết kế cơ sở dữ liệu cho cửa hàng nhỏ, đo truy vấn trước và sau khi thêm index hoặc cache."),
    ({"java", "spring-boot", "python", "node.js", "c#", ".net", "php", "go", "rest-api", "microservices"},
     "Viết REST API đặt hàng có phân quyền, kiểm thử và tài liệu API."),
]
METRIC_TEMPLATE = "Tối ưu [chức năng], giảm thời gian phản hồi từ [__] ms xuống [__] ms (đo bằng [công cụ])."


def _idea(skill):
    return next((text for group, text in PROJECT_IDEAS if skill in group),
                f"Thêm một tính năng nhỏ dùng {skill} vào dự án đang có.")


def _listed_and_used(content, patterns, aliases):
    """Kỹ năng ghi ở mục Kỹ năng, và kỹ năng nhắc trong Dự án / Kinh nghiệm."""
    sections = split_sections(content)
    listed = find_skills("Skills\n" + sections.get("skills", ""), patterns, aliases)
    described = sections.get("projects", "") + "\n" + sections.get("experience", "")
    return canonical(listed), canonical(find_skills(described, patterns, aliases))


def cv_facts(content, patterns, aliases):
    """Thông tin các mục CV, đủ để gợi ý sửa mà không phải giữ lại văn bản CV."""
    listed, used = _listed_and_used(content, patterns, aliases)
    text = strip_accents(content)
    short_forms = [short for short, full in SHORT_FORMS.items()
                   if re.search(rf"(?<![\w.]){short}(?![\w])", text) and full.lower() not in text]
    return {**presentation_checks(content), "unlisted": sorted(used - listed - GENERIC),
            "short_forms": short_forms}


def fixes_from(facts):
    """Sửa được ngay. gain là số điểm tăng; kỹ năng máy đã đọc được thì không cộng thêm."""
    fixes = []
    unlisted = facts["unlisted"]
    if unlisted:
        fixes.append({"text": "Đưa vào mục Kỹ năng (đã nhắc trong mô tả): " + ", ".join(unlisted), "gain": 0})

    for short in facts["short_forms"]:
        fixes.append({"text": f'Ghi thêm "{SHORT_FORMS[short]}" bên cạnh "{short}".', "gain": 0})

    result = presentation_from(facts)
    full = presentation_from(_FULL_CHECKS)["checks"]
    for key, name in SECTION_NAMES.items():
        if not result["checks"][key]:
            fixes.append({"text": f"Bổ sung {name}.", "gain": full[key]})
    metrics_gain = round(full["metrics"] - result["checks"]["metrics"], 1)
    if metrics_gain > 0:
        fixes.append({"text": "Nêu kết quả có số liệu thật, ví dụ: " + METRIC_TEMPLATE, "gain": metrics_gain})
    return sorted(fixes, key=lambda f: -f["gain"])


def quick_fixes(content, patterns, aliases):
    return fixes_from(cv_facts(content, patterns, aliases))


# Hồ sơ đạt trọn điểm trình bày, dùng làm mốc so sánh.
_FULL_CHECKS = {"contact": True, "education": True, "experience": True, "projects": True,
                "skills": True, "link": True, "metric_lines": 3}


def skills_to_learn(jobs, role, skills, top=5):
    have = canonical(skills)
    before = skill_score(jobs, role, have)["points"]
    matched_before = int((match_jobs(jobs, role, have) >= GOOD_MATCH).sum())
    market = analyze_market(jobs, role, have, top=30)
    rows = []
    for item in market["top_skills"]:
        skill = item["skill"]
        if item["have"] or skill in GENERIC:
            continue
        added = have | {skill}
        rows.append({
            "skill": skill, "jobs": item["jobs"], "idea": _idea(skill),
            "gain": round(skill_score(jobs, role, added)["points"] - before, 1),
            "new_matches": int((match_jobs(jobs, role, added) >= GOOD_MATCH).sum()) - matched_before,
        })
        if len(rows) == top:
            break
    return rows
