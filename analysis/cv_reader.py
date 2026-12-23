"""Đọc cấu trúc CV: chia mục, tính số năm kinh nghiệm, gợi ý nhóm vị trí."""
import math
import re
from collections import Counter
from datetime import date

from preprocess import strip_accents

HEADINGS = {
    "experience": r"(work(ing)? |professional |employment )?(experiences?|history)|kinh nghiem( lam viec)?|qua trinh (lam viec|cong tac)",
    "education": r"education(al background)?|academic background|hoc van|trinh do hoc van|qua trinh hoc tap",
    "projects": r"(personal |academic |side |featured )?projects?|du an( ca nhan| tieu bieu| da lam)?",
    "skills": r"(technical |professional |core )?skills?( set)?|tech(nical)? stack|(cac )?ky nang( chuyen mon| ky thuat)?",
    "other": r"certificat(es|ions?)|chung chi|awards?|giai thuong|activities|hoat dong|objective|career objective|muc tieu( nghe nghiep)?|"
             r"summary|profile|about me|gioi thieu|contact|lien he|interests?|so thich|references?|nguoi tham chieu|languages?|ngoai ngu",
}
# Từ dễ trùng với văn bản thường: chỉ nhận khi nằm trong mục kỹ năng.
AMBIGUOUS = {"r", "go", "c", "express", "spring", "word", "rest", "swift", "dart", "ai", "api"}

_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_DATE = (r"(?:(?:\d{1,2}[/.-])?(?:thang\s*)?\d{1,2}\s*[/.-]\s*(?:19|20)\d\d"
         r"|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s*(?:19|20)\d\d"
         r"|(?:19|20)\d\d)")
_RANGE = re.compile(rf"(?<![\d/])({_DATE})\s*(?:-|–|—|~|to\b|den\b)\s*({_DATE}|nay\b|hien tai|hien nay|present|now\b|current)")
_SCHOOL = re.compile(r"dai hoc|university|college|cao dang|hoc vien|truong thpt|bachelor|cu nhan|\bgpa\b")


def split_sections(content):
    """Trả về {tên mục: văn bản}. Phần trước tiêu đề đầu tiên là 'header'."""
    sections, current = {"header": []}, "header"
    for line in content.splitlines():
        head = re.sub(r"^[\W\d_]+|[\W_]+$", "", strip_accents(line))
        # Tiêu đề ghép như "Học vấn & Chứng chỉ" được xếp theo vế đầu.
        first = re.split(r"\s*[/&|]\s*", head)[0]
        name = next((k for k, rule in HEADINGS.items() if re.fullmatch(rule, first)), None)
        if name:
            current = name
            sections.setdefault(current, [])
        else:
            sections[current].append(line)
    return {name: "\n".join(lines) for name, lines in sections.items()}


def _month_index(token, today):
    """Chuỗi ngày -> (chỉ số tháng, có ghi tháng hay không)."""
    if not re.search(r"\d", token):
        return today.year * 12 + today.month - 1, True
    year = int(re.findall(r"(?:19|20)\d\d", token)[-1])
    word = re.match(r"[a-z]{3}", token)
    if word and word[0] in _MONTHS:
        return year * 12 + _MONTHS.index(word[0]), True
    numbers = re.findall(r"\d+", token)
    if len(numbers) > 1 and 1 <= int(numbers[-2]) <= 12:
        return year * 12 + int(numbers[-2]) - 1, True
    return year * 12, False


def experience_years(content, today=None):
    """Số năm kinh nghiệm: ưu tiên con số CV tự ghi, nếu không thì cộng các mốc thời gian
    (gộp khoảng chồng nhau, bỏ mục học vấn và dự án). Không xác định được thì None."""
    today = today or date.today()
    text = strip_accents(content)
    stated = re.search(r"(\d{1,2}(?:[.,]\d+)?)\s*\+?\s*(?:nam|years?)\s+(?:of\s+)?(?:[a-z]+\s+)?(?:kinh nghiem|experience)", text)
    if stated and float(stated[1].replace(",", ".")) <= 50:
        return float(stated[1].replace(",", "."))

    sections = split_sections(content)
    if "experience" in sections:
        lines = strip_accents(sections["experience"]).splitlines()
    else:
        lines = strip_accents("\n".join(v for k, v in sections.items()
                                        if k not in ("education", "projects"))).splitlines()
        # Không có tiêu đề rõ: bỏ mốc nằm cùng hoặc ngay sau dòng nhắc tới trường học.
        lines = [line for i, line in enumerate(lines) if not _SCHOOL.search(" ".join(lines[max(0, i - 1):i + 1]))]

    spans, now = [], today.year * 12 + today.month - 1
    for start_text, end_text in _RANGE.findall("\n".join(lines)):
        (start, has_month), (end, end_has_month) = _month_index(start_text, today), _month_index(end_text, today)
        end = min(end + 1 if has_month and end_has_month else end, now + 1)
        if start <= now and end > start:
            spans.append((start, end))
    months, reached = 0, 0
    for start, end in sorted(spans):
        months += max(0, end - max(start, reached))
        reached = max(reached, end)
    return round(months / 12, 1) if spans and months <= 600 else None


def find_skills(content, patterns, aliases):
    """patterns: {từ cần tìm: regex trên văn bản không dấu}; aliases: {từ: kỹ năng chuẩn}."""
    whole = strip_accents(content)
    listed = strip_accents(split_sections(content).get("skills", ""))
    found = set()
    for term, pattern in patterns.items():
        if pattern.search(listed if term in AMBIGUOUS else whole):
            value = aliases[term]
            found.update(value if isinstance(value, list) else [value])
    return found


class RoleSuggester:
    """So bộ kỹ năng của CV với hồ sơ kỹ năng từng nhóm vị trí (cosine, trọng số IDF)."""

    def __init__(self, jobs):
        total = Counter(s for skills in jobs.skills for s in set(skills))
        self.idf = {s: math.log(len(jobs) / n) for s, n in total.items()}
        self.profiles = {}
        for role, group in jobs.groupby("role"):
            counts = Counter(s for skills in group.skills for s in set(skills))
            vector = {s: n / len(group) * self.idf[s] for s, n in counts.items()}
            norm = math.sqrt(sum(v * v for v in vector.values())) or 1
            self.profiles[role] = {s: v / norm for s, v in vector.items()}

    def rank(self, skills, title_role="", top=3):
        known = [s for s in set(skills) if s in self.idf]
        norm = math.sqrt(sum(self.idf[s] ** 2 for s in known)) or 1
        scores = {role: sum(self.idf[s] * profile.get(s, 0) for s in known) / norm
                  for role, profile in self.profiles.items()}
        order = sorted(scores, key=lambda r: (r != title_role, -scores[r]))
        return [r for r in order if r == title_role or scores[r] > 0][:top]
