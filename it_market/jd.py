import re
from html import unescape
from html.parser import HTMLParser

from .extract import NUMBER, fold, normalize_skills


# Avoid bare "IT" and "AI", which collide with ordinary Vietnamese words.
IT_SIGNALS = re.compile(
    r"\b(?:it phan (?:mem|cung)|cong nghe thong tin|cntt|ky su it|it support|it helpdesk|"
    r"it manager|it infrastructure|phan mem|lap trinh|quan tri (?:he thong|mang)|"
    r"kiem thu phan mem|software (?:engineer|developer|testing|development|architect)|"
    r"front[- ]?end|back[- ]?end|full[- ]?stack|devops|devsecops|"
    r"data (?:engineer|analyst|scientist|warehouse|pipeline)|phan tich du lieu|"
    r"machine learning|deep learning|tri tue nhan tao|ai engineer|generative ai|"
    r"cyber[ -]?security|an ninh mang|an toan thong tin|cloud (?:engineer|computing)|"
    r"python|javascript|typescript|java|golang|kotlin|flutter|android developer|ios developer|"
    r"node\.?js|react\.?js|next\.?js|spring boot|django|fastapi|php|"
    r"sql|mysql|postgresql|mongodb|redis|docker|kubernetes|terraform|"
    r"linux|github|gitlab|aws|azure|rest(?:ful)? api|ci/cd|tcp/ip)\b"
)



class JobDescription(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in {"p", "li", "div", "br", "h2", "h3", "h4"}:
            self.parts.append("\n")

    def handle_starttag(self, tag, attrs):
        if tag == "br":
            self.parts.append("\n")


TECH_TERMS = (
    "Python", "Java", "JavaScript", "TypeScript", "C#", "C++", ".NET", "PHP", "Ruby", "Rust", "Golang",
    "Kotlin", "Swift", "Dart", "React", "ReactJS", "React Native", "Angular", "Vue.js", "VueJS", "Next.js",
    "Node.js", "NodeJS", "Spring Boot", "Django", "Flask", "FastAPI", "Laravel", "Flutter", "Android", "iOS",
    "SQL", "MySQL", "PostgreSQL", "MongoDB", "Redis", "Elasticsearch", "Kafka", "Spark", "Airflow",
    "Git", "GitHub", "GitLab", "Linux", "Docker", "Kubernetes", "Terraform", "Jenkins", "CI/CD", "AWS",
    "Azure", "GCP", "REST API", "GraphQL", "Microservices", "Selenium", "Playwright", "Cypress", "Postman",
    "JUnit", "Manual Testing", "Test Automation", "Agile", "Scrum", "TensorFlow", "PyTorch", "LLM", "RAG",
    "Machine Learning", "Deep Learning", "Computer Vision", "NLP", "Power BI", "Tableau", "Figma",
)
SKILL_PATTERN = re.compile(
    r"(?<![\w])(?:" + "|".join(re.escape(term) for term in sorted(TECH_TERMS, key=len, reverse=True)) + r")(?![\w+#])",
    re.IGNORECASE,
)
EXPERIENCE_PATTERN = re.compile(
    rf"(?:\b(?:at least|minimum(?: of)?|from|toi thieu|it nhat|tu|up to|toi da)\s+)?"
    rf"\b{NUMBER}(?:\s*[-–—]\s*{NUMBER})?\s*\+?\s*(?:years?|yrs?|months?|nam|thang)\s*\+?"
    r"\s+(?:of\s+(?:[a-z-]+\s+){0,2})?(?:experience|kinh nghiem)\b"
)
SALARY_PATTERN = re.compile(
    r"(?<!\w)(?:base salary|salary|luong)\s*[:：]?\s*(?P<bound>up to|toi da|from|tu)?\s*"
    r"(?P<prefix>vnd|usd|\$)?\s*(?P<low>\d[\d.,]*)(?:\s*[-–—]\s*(?P<high>\d[\d.,]*))?\s*"
    r"(?P<million>million|trieu)?\s*(?P<currency>vnd|usd)?\s*"
    r"(?:/|per\s+|moi\s+)(?P<period>month|year|thang|nam)\b"
)


def description_text(html):
    parser = JobDescription()
    parser.feed(unescape(html or ""))
    return "".join(parser.parts)


def find_salary(text):
    match = SALARY_PATTERN.search(fold(text))
    if not match:
        return None
    fields = match.groupdict()
    currency = fields["currency"] or fields["prefix"] or ("vnd" if fields["million"] == "trieu" else None)
    if not currency or (fields["prefix"] and fields["currency"] and fields["prefix"].replace("$", "usd") != fields["currency"]):
        return None
    scale = 1_000_000 if fields["million"] else 1

    def amount(value):
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", value):
            value = re.sub(r"[.,]", "", value)
        return float(value.replace(",", ".")) * scale

    try:
        low = amount(fields["low"])
        high = amount(fields["high"]) if fields["high"] else low
    except ValueError:
        return None
    if not 0 < low <= high:
        return None
    if fields["bound"] in {"up to", "toi da"}:
        low = None
    if fields["bound"] in {"from", "tu"} and not fields["high"]:
        high = None
    return {"min": low, "max": high, "currency": currency.replace("$", "usd").upper(),
            "period": "month" if fields["period"] in {"month", "thang"} else "year"}


def extract_description(html):
    text = description_text(html)
    experience = EXPERIENCE_PATTERN.search(fold(text))
    # Năm trong mô tả chỉ được dùng khi đi cùng cụm chỉ kinh nghiệm.
    raw = experience.group() if experience else None
    if raw:
        raw = re.sub(r"\bof (?:[a-z-]+ ){1,2}experience\b", "of experience", raw)
    return {"key_skills": normalize_skills(SKILL_PATTERN.findall(text)), "years_of_experience": raw,
            "salary": find_salary(text)}
