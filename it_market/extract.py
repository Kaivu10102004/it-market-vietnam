import math
import re
import unicodedata


def fold(text):
    text = unicodedata.normalize("NFD", text.casefold()).replace("đ", "d")
    return "".join(char for char in text if not unicodedata.combining(char))


ROLE_PATTERNS = {
    "QA / Testing": r"qa|qc|sdet|tester|testing|test engineer|kiem thu",
    "Data / AI": r"data (?:engineer|analyst|scientist|architect|platform)|analytics engineer|du lieu|business intelligence|bi developer|machine learning|ai engineer|ai developer|tri tue nhan tao|computer vision|llm engineer|algorithm (?:engineer|research)|ml engineer",
    "Security": r"cyber ?security|(?:application|cloud|information|network|product) security|security (?:engineer|analyst|consultant|operations engineer)|penetration test(?:er)?|an ninh mang|an toan thong tin|bao mat|soc analyst",
    "DevOps / Cloud": r"devops|devsecops|sre|site reliability|cloud (?:engineer|architect|developer)|infrastructure engineer|ha tang (?:it|cntt)|dien toan dam may|platform engineer",
    "Mobile": r"mobile|android|ios|flutter|react native|lap trinh di dong",
    "Game Development": r"game (?:developer|engineer|designer|programmer)|unity (?:developer|engineer)|cocos|lap trinh game|thiet ke game",
    "UI / UX": r"ui[ /-]*ux|ux[ /-]*ui|ux designer|ui designer|product designer|ux researcher",
    "Full Stack": r"full[ -]?stack",
    "Backend": r"back[ -]?end|phat trien phu tro|lap trinh may chu",
    "Frontend": r"front[ -]?end|lap trinh giao dien",
    "IT Operations": r"help[ -]?desk|it support|desktop support|(?:staff|nhan vien|chuyen vien|ky thuat vien) (?:it|cntt)|ky thuat may tinh|quan tri (?:he thong|mang)|(?:systems?|network) (?:engineer|administrator)|ky su (?:he thong|mang)|it (?:administrator|operations|engineer|specialist)",
    "Business Analysis": r"business analyst|phan tich nghiep vu|product owner|chu so huu san pham|scrum master",
    "IT Project Management": r"it project manager|technical project manager|quan ly du an (?:it|cntt)",
    "Software Engineering": r"software|developer|programmer|lap trinh|phan mem|embedded|firmware|solution(?:s)? architect|kien truc su giai phap|tech(?:nical)? lead|software architect",
}
ROLE_REGEXES = [(role, re.compile(rf"\b(?:{pattern})\b")) for role, pattern in ROLE_PATTERNS.items()]
NON_IT = re.compile(r"\b(?:kinh doanh|ban hang|telesales|sales|business development|recruit(?:er|ment)|tuyen dung|graphic designer|thiet ke do hoa|motion design|multimedia designer|account manager|pre[ -]?sales)\b")


def extract_role(title):
    text = fold(title)
    if NON_IT.search(text):
        return None
    return next((role for role, pattern in ROLE_REGEXES if pattern.search(text)), None)


SKILL_ALIASES = {
    "reactjs": "react", "react.js": "react", "react-js": "react",
    "nodejs": "node.js", "node-js": "node.js", "nextjs": "next.js", "next-js": "next.js",
    "js": "javascript", "ts": "typescript", "vuejs": "vue.js", "vue-js": "vue.js", "vue": "vue.js",
    "dotnet": ".net", "csharp": "c#", "cpp": "c++", "golang": "go", "k8s": "kubernetes",
    "postgres": "postgresql", "mssql": "sql-server", "powerbi": "power-bi",
    "cicd": "ci/cd", "ci-cd": "ci/cd", "amazon-web-services": "aws", "google-cloud-platform": "gcp",
    "adobe-photoshop": "photoshop", "adobe-illustrator": "illustrator", "adobe-indesign": "indesign",
    "restful-api": "rest-api", "restful-apis": "rest-api", "rest-apis": "rest-api",
}


def normalize_skills(tags):
    if not isinstance(tags, (list, tuple)):
        return []
    labels = (re.sub(r"\s+", "-", tag.strip().casefold()) for tag in tags if isinstance(tag, str) and tag.strip())
    return sorted({SKILL_ALIASES.get(label, label) for label in labels})


NUMBER = r"\d+(?:[.,]\d+)?"
UNIT = r"nam|years?|yrs?|y|thang|months?|mos?|m"
EXPERIENCE = re.compile(
    rf"(?:(toi thieu|it nhat|at least|minimum(?: of)?|tu|from|tren|hon|more than|over|"
    rf"duoi|toi da|up to|less than|[<>]=?)\s*)?"
    rf"({NUMBER})\s*({UNIT})?(?:\s*(?:[-–—~]|den|to)\s*({NUMBER})\s*({UNIT})?)?"
    r"\s*(\+)?(?:\s+(?:kinh nghiem|of experience|experience))?"
)
PLUS_BEFORE_UNIT = re.compile(rf"({NUMBER})\s*\+\s*({UNIT})\b")
NUMBER_WORDS = {word: str(number) for number, word in enumerate(
    ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"), 1
)}
NUMBER_WORD_BEFORE_UNIT = re.compile(rf"\b({'|'.join(NUMBER_WORDS)})\s+(?={UNIT}\b)")
EXPERIENCE_CONTEXT = re.compile(
    r"(?:kinh nghiem|experience|in|building|working|developing|of\s+(?:[a-z-]+\s+){0,6}experience)\b"
)


def extract_experience(raw):
    if not isinstance(raw, str):
        return None, None
    text = " ".join(fold(raw).split()).rstrip(".")
    if text in {"khong yeu cau", "khong yeu cau kinh nghiem", "no experience required"}:
        return 0.0, None
    text = NUMBER_WORD_BEFORE_UNIT.sub(lambda match: NUMBER_WORDS[match[1]] + " ", text)
    text = PLUS_BEFORE_UNIT.sub(r"\1 \2+", text)
    match = EXPERIENCE.fullmatch(text)
    if not match:
        match = EXPERIENCE.match(text)
        if not match or not (match[3] or match[5]):
            return None, None
        if not (match[0].strip().endswith(("experience", "kinh nghiem"))
                or EXPERIENCE_CONTEXT.match(text[match.end():].lstrip())):
            return None, None
    prefix, first, first_unit, second, second_unit, plus = match.groups()
    lower = years_in_unit(first, first_unit or second_unit)
    if not math.isfinite(lower):
        return None, None
    if second:
        upper = years_in_unit(second, second_unit or first_unit)
        if not math.isfinite(upper) or lower > upper:
            return None, None
        return lower, None if plus else upper
    if prefix and (prefix in {"duoi", "toi da", "up to", "less than"} or prefix.startswith("<")):
        return None, lower
    return (lower, None) if prefix or plus else (lower, lower)


def years_in_unit(number, unit):
    value = float(number.replace(",", "."))
    return value / 12 if unit in {"thang", "month", "months", "mo", "mos", "m"} else value


def normalize_salary(salary):
    if not isinstance(salary, dict) or str(salary.get("currency")).upper() != "VND":
        return None, None
    divisor = {"month": 1, "year": 12}.get(salary.get("period"))
    if divisor is None:
        return None, None
    low, high = (monthly_amount(salary.get(field), divisor) for field in ("min", "max"))
    return (None, None) if low is not None and high is not None and low > high else (low, high)


def monthly_amount(value, divisor):
    return round(value / divisor, 2) if type(value) in (int, float) and math.isfinite(value) and value > 0 else None


SALARY_AMOUNT = r"\d+(?:[.,]\d+)*"
LISTED_SALARY = re.compile(
    r"(?:luong\s*:?\s*)?(?P<bound>len den|toi da|toi thieu|up to|at least|toi|den|from|tu|≤|≥)?\s*"
    rf"(?P<currency_before>\$|usd|vnd)?\s*(?P<low>{SALARY_AMOUNT})\s*(?P<unit_before>trieu|tr|million)?\s*"
    rf"(?:[-–—]\s*\$?\s*(?P<high>{SALARY_AMOUNT})\s*)?"
    r"(?P<unit>trieu|tr|million)?\s*(?P<currency_after>usd|vnd|d|₫|us\$|\$)?\s*"
    r"(?:(?:/|moi\s+|per\s+)\s*(?P<period>thang|month|nam|year|gio|hour))?\s*(?:gross|net)?"
)


def parse_listed_salary(raw):
    if not isinstance(raw, str) or not (match := LISTED_SALARY.fullmatch(fold(raw).strip())):
        return None
    fields = match.groupdict()
    unit = fields["unit"] or fields["unit_before"]
    currency = fields["currency_after"] or fields["currency_before"]
    if currency is None and unit in {"trieu", "tr"}:
        currency = "vnd"
    if currency is None or (fields["unit_before"] and fields["high"] and not fields["unit"]):
        return None

    def amount(text):
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", text):
            text = re.sub(r"[.,]", "", text)
        return float(text.replace(",", ".")) * (1_000_000 if unit else 1)

    try:
        low = amount(fields["low"])
        high = amount(fields["high"]) if fields["high"] else low
    except ValueError:
        return None
    if not math.isfinite(high) or not 0 < low <= high:
        return None
    bound = fields["bound"]
    if bound in {"len den", "toi da", "up to", "toi", "den", "≤"} and not fields["high"]:
        low = None
    if bound in {"toi thieu", "at least", "from", "tu", "≥"} and not fields["high"]:
        high = None
    period = {"thang": "month", "nam": "year", "gio": "hour"}.get(fields["period"], fields["period"])
    return {"min": low, "max": high, "currency": "USD" if currency in {"usd", "$", "us$"} else "VND", "period": period}
