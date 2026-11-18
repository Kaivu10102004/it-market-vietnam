import ast
import csv
import hashlib
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from .extract import NON_IT, extract_role, fold, normalize_skills, parse_listed_salary


LABEL = "VietJobs (lịch sử 2025)"
URL = "https://huggingface.co/datasets/dinhieufam/VietJobs/resolve/ea14051/VietJobs.csv"
PATH = Path("data/datasets/VietJobs-ea14051.csv")
SHA256 = "85862b06fda4e814fe0c1d8622f173d189c92758345f77df16d1232d0c49d477"
IT_CATEGORY = "công_nghệ_thông_tin_kỹ_thuật_số"
IT_TITLE = re.compile(
    r"\b(?:backend|frontend|full[ -]?stack|software (?:developer|engineer)|devops|devsecops"
    r"|data (?:engineer|analyst|scientist)|security engineer|lap trinh|ky su phan mem"
    r"|cong nghe thong tin|embedded|firmware|android|flutter|kiem thu phan mem)\b"
)
EXTRA_ROLES = (
    ("IT Operations", r"\b(?:database administrator|database engineer|nhan vien cong nghe thong tin|it executive"
     r"|it application|quan tri (?:web|dich vu cong nghe thong tin)|network consultant|ky thuat it)\b"),
    ("Software Engineering", r"\b(?:brse|ky su cau noi|linux nhung|nha phat trien (?:python|php|wordpress|javascript|"
     r"reactjs|sitecore|salesforce|blockchain|golang|java|\.net)|ky su blockchain|quy trinh phat trien phan mem)\b"),
    ("QA / Testing", r"\b(?:test lead|nguoi kiem tra (?:tu dong hoa|hieu suat)|nguoi thu nghiem phan mem)\b"),
    ("Security", r"\b(?:pentest|soc tier|quan tri an ninh cntt|rui ro cong nghe thong tin)\b"),
    ("Data / AI", r"\b(?:data science|thuc tap sinh ai|ai leader|mlops)\b"),
    ("Mobile", r"\b(?:ky su di dong|nha phat trien ung dung di dong)\b"),
    ("Game Development", r"\b(?:game animator|game artist|nha phat trien tro choi)\b"),
    ("IT Project Management", r"\b(?:it project manager|technical project manager|quan ly du an cntt)\b"),
    ("Enterprise Applications", r"\b(?:sap (?:fico|abap)|chuyen vien (?:he thong )?erp|odoo erp)\b"),
)
ROLE_RULES = [(role, re.compile(pattern)) for role, pattern in EXTRA_ROLES]


def snapshot_file(check):
    if PATH.is_file():
        return PATH
    PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    checksum = hashlib.sha256()
    try:
        with urlopen(URL, timeout=35) as response, NamedTemporaryFile(dir=PATH.parent, delete=False) as output:
            temporary = Path(output.name)
            while block := response.read(1024 * 1024):
                check()
                checksum.update(block)
                output.write(block)
        if checksum.hexdigest() != SHA256:
            raise ValueError("Tệp VietJobs tải về không khớp bản VietJobs đã công bố.")
        temporary.replace(PATH)
        return PATH
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_snapshot(check):
    with snapshot_file(check).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"job_title", "country", "category", "location", "description"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("Tệp VietJobs thiếu các cột bắt buộc.")
        yield from reader


def classify(title, category):
    text = fold(title)
    if category != IT_CATEGORY and not IT_TITLE.search(text):
        return None
    if NON_IT.search(text):
        return None
    for role, pattern in ROLE_RULES:
        if pattern.search(text):
            return role
    return extract_role(title)


def skills(value):
    if not value:
        return []
    try:
        return normalize_skills(ast.literal_eval(value))
    except (ValueError, SyntaxError):
        return []


def monthly_salary(value):
    salary = parse_listed_salary(value)
    if salary and salary["currency"] == "VND" and salary["period"] is None:
        # The released dataset records VND salaries in millions per month.
        salary["period"] = "month"
    return salary


def job_id(title, location, description, requirements):
    canonical = [" ".join(value.casefold().split()) for value in (title, location, description, requirements)]
    return hashlib.sha256(json.dumps(canonical, ensure_ascii=False).encode()).hexdigest()
