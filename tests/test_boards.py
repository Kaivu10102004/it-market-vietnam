import csv
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

from it_market import crawl_boards as boards


LIST = "https://jobsgo.vn/viec-lam-it"
DETAIL = "https://jobsgo.vn/viec-lam/backend-123.html"
OTHER = "https://jobsgo.vn/viec-lam/backend-456.html"
ROBOTS = "https://jobsgo.vn/robots.txt"


def listing(**changes):
    job = {
        "@type": "JobPosting", "title": "Backend Developer",
        "hiringOrganization": {"name": "Example"},
        "jobLocation": {"address": {"addressCountry": "VN", "addressLocality": "Hà Nội"}},
        "description": "<p>Python, Docker</p>", "datePosted": "2026-01-02T14:00:00Z",
        "experienceRequirements": {"monthsOfExperience": 18},
        "baseSalary": {"currency": "VND", "value": {"unitText": "MONTH",
                                                    "minValue": 15000000, "maxValue": 20000000}},
    }
    graph = {"@graph": [{"@type": "Organization"}, {**job, **changes}]}
    return '<script type="application/ld+json">' + json.dumps(graph) + '</script>'


class BoardParserTest(unittest.TestCase):
    def test_structured_job_with_mixed_locations(self):
        vn = {"address": {"addressCountry": {"name": "Việt Nam"}, "addressRegion": "Hà Nội"}}
        foreign = {"address": {"addressCountry": "JP", "addressLocality": "Tokyo"}}
        html = '<script type="application/ld+json">bad</script>' + listing(jobLocation=[None, foreign, vn, vn])
        row = boards.parse_job(DETAIL, boards.Page(html))
        self.assertEqual(row, dict(url=DETAIL, title="Backend Developer", company="Example", location="Hà Nội",
                                   experience="18 tháng", skills="docker|python", posted_at="2026-01-02",
                                   salary="15000000 - 20000000 VND/tháng"))

    def test_visible_fields_override_schema_months_and_ignore_styles(self):
        html = ("<style>Lương: 100 triệu</style><script>Salary: 99 USD</script>"
                "<p>Mức lương:</p><span>20 triệu</span><p>Kinh nghiệm: 3 năm</p>"
                + listing(baseSalary=None, datePosted="unknown"))
        row = boards.parse_job(DETAIL, boards.Page(html))
        self.assertEqual((row["salary"], row["experience"], row["posted_at"]), ("20 triệu", "3 năm", ""))

    def test_skip_non_it_missing_employer_and_unknown_location(self):
        for html in ("", listing(title="Sales"), listing(hiringOrganization={}), listing(jobLocation=[])):
            with self.subTest(html=html):
                self.assertIsNone(boards.parse_job(DETAIL, boards.Page(html)))

    def test_salary_bounds_and_units(self):
        for value, expected in [
            (dict(minValue=1200, unitText="MONTH"), "Từ 1200 USD/tháng"),
            (dict(maxValue=24000, unitText="YEAR"), "Đến 24000 USD/năm"),
            (dict(value=12.5, unitText="HOUR"), "12.5 - 12.5 USD/giờ"),
            (dict(value=0, unitText="MONTH"), ""), (dict(value=99, unitText="DAY"), ""), (None, ""),
        ]:
            with self.subTest(value=value):
                self.assertEqual(boards.salary_text({"baseSalary": {"currency": "USD", "value": value}}), expected)

    def test_123job_requires_active_matching_listing(self):
        url = "https://123job.vn/viec-lam/backend-1234567890"
        post = dict(hashSlug="1234567890", isExpired=False, company="A", title="Backend Developer",
                    location="Đà Nẵng", experience="OccupationalExperienceRequirements, 6",
                    requirement="<b>JavaScript</b>")

        def parse(**changes):
            html = "<script>window.__job = " + json.dumps({**post, **changes}) + ";</script>"
            return boards.parse_job(url, boards.Page(html))

        row = parse()
        self.assertEqual((row["experience"], row["skills"]), ("6 tháng", "javascript"))
        for changes in (dict(isExpired=True), dict(hashSlug="other"), dict(location="Tokyo")):
            self.assertIsNone(parse(**changes))

    def test_pagination_preserves_query_without_multiplying_detail_urls(self):
        url = LIST + "?city=hn"
        self.assertEqual(boards.expand_pages([url, url, DETAIL, LIST + "?page=4"], 2),
                         [url, DETAIL, LIST + "?page=4", url + "&page=2"])


class BoardCollectionTest(unittest.TestCase):
    def setUp(self):
        self.fetch = self.enterContext(patch.object(boards, "fetch"))
        self.enterContext(patch.object(boards.time, "sleep"))

    def test_discovery_skips_known_ids_and_respects_limit(self):
        html = ''.join(f'<a href="{url}">Job</a>' for url in [DETAIL, DETAIL, OTHER, DETAIL.replace("123", "789")])
        pages = {ROBOTS: "User-agent: *\nAllow: /", LIST: html, OTHER: listing()}
        self.fetch.side_effect = pages.__getitem__
        rows, counts = boards.crawl([LIST], 1, False, True, existing=[("JobsGO", "123")])
        self.assertEqual([row["url"] for row in rows], [OTHER])
        self.assertEqual(counts["đã có hoặc trùng URL"], 1)
        self.assertEqual(self.fetch.call_count, 3)

    def test_disallowed_listing_is_never_requested(self):
        self.fetch.return_value = "User-agent: *\nDisallow: /viec-lam/"
        rows, counts = boards.crawl([DETAIL, OTHER], 2, False, False)
        self.assertEqual(rows, [])
        self.assertEqual(counts["jobsgo.vn robots.txt từ chối"], 2)
        self.fetch.assert_called_once_with(ROBOTS)

    def test_stop_after_rate_limit(self):
        self.fetch.side_effect = ["User-agent: *\nAllow: /", HTTPError(DETAIL, 429, "wait", {}, None)]
        rows, counts = boards.crawl([DETAIL, OTHER], 2, False, False)
        self.assertEqual(rows, [])
        self.assertEqual(counts["jobsgo.vn HTTP 429"], 1)
        self.assertEqual(self.fetch.call_count, 2)

    def test_salary_only_excludes_incomplete_records(self):
        self.fetch.side_effect = ["User-agent: *\nAllow: /", listing(baseSalary=None), ""]
        rows, counts = boards.crawl([DETAIL, OTHER], 2, False, True)
        self.assertEqual(rows, [])
        self.assertEqual(counts["không đủ điều kiện nhập mẫu lương"], 1)
        self.assertEqual(counts["thiếu tin IT Việt Nam có cấu trúc"], 1)

    def test_saved_html_export_preserves_previous_file_on_empty_run(self):
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            path, output = Path(folder) / "job.html", Path(folder) / "jobs.csv"
            args = ["boards", "--saved", DETAIL, str(path), "--output", str(output)]
            with patch.object(sys, "argv", args):
                path.write_text(listing(), encoding="utf-8")
                boards.main()
                saved = output.read_bytes()
                with output.open(encoding="utf-8-sig") as csv_file:
                    self.assertEqual([r["location"] for r in csv.DictReader(csv_file)], ["Hà Nội"])
                path.write_text("")
                with self.assertRaises(SystemExit) as error:
                    boards.main()
                self.assertEqual(error.exception.code, 1)
                self.assertEqual(output.read_bytes(), saved)
                self.fetch.assert_not_called()


class GeminiBoardTest(unittest.TestCase):
    def setUp(self):
        self.fetch = self.enterContext(patch.object(boards, "fetch", return_value=listing()))
        self.enterContext(patch.object(boards.time, "sleep"))
        self.api = self.enterContext(patch.object(boards.gemini, "request_batch"))
        self.job = dict(id="123", title="Python Developer", company="Test", location="Hà Nội",
                        skills=["Python", "Python"], salary_raw="15 - 20 triệu/tháng",
                        experience_raw="2 năm", posted_at="2026-10-10")

    def answer(self, url=DETAIL):
        meta = dict(retrievedUrl=url, urlRetrievalStatus="URL_RETRIEVAL_STATUS_SUCCESS")
        self.api.return_value = {"candidates": [{"urlContextMetadata": {"urlMetadata": [meta]},
            "content": {"parts": [{"text": json.dumps([self.job])}]}}]}

    def test_gemini_first_and_normalized(self):
        self.answer()
        rows, counts = boards.crawl([DETAIL], 1, False, True, gemini_key="mock")
        self.assertEqual(counts["đọc bằng Gemini"], 1)
        self.assertEqual((rows[0]["company"], rows[0]["skills"]), ("Test", "python"))
        self.api.assert_called_once_with({"123": DETAIL}, boards.gemini.MODEL, "mock")

    def test_wrong_url_or_missing_salary_uses_html(self):
        for url in [DETAIL.replace("backend", "other"), DETAIL]:
            self.job["salary_raw"] = None
            self.answer(url)
            rows, counts = boards.crawl([DETAIL], 1, False, True, gemini_key="mock")
            self.assertEqual(rows[0]["company"], "Example")
            self.assertEqual(counts["đọc bằng HTML"], 1)

    def test_quota_stops_requests_without_losing_html(self):
        self.api.side_effect = HTTPError(DETAIL, 429, "quota", {}, None)
        rows, counts = boards.crawl([DETAIL, OTHER], 2, False, False, gemini_key="mock")
        self.assertEqual(len(rows), 2)
        self.assertEqual(self.api.call_count, 1)
        self.assertEqual(counts["dừng Gemini do hết hạn mức"], 1)

    def test_blocked_url_never_sent(self):
        self.fetch.return_value = "User-agent: *\nDisallow: /"
        boards.crawl([DETAIL], 1, False, False, gemini_key="mock")
        self.api.assert_not_called()

    def test_cli_auto_and_html_only(self):
        self.answer()
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), \
                patch.object(boards.gemini, "configured", return_value=True), \
                patch.object(boards.gemini, "api_key", return_value="mock"):
            for flag, company in [([], "Test"), (["--html-only"], "Example")]:
                file = Path(tmp) / "out.csv"
                with patch.object(sys, "argv", ["boards", DETAIL, "--output", str(file), *flag]):
                    boards.main()
                self.assertIn(company, file.read_text(encoding="utf-8-sig"))
        self.assertEqual(self.api.call_count, 1)

    def test_expired_123job_not_sent(self):
        self.fetch.return_value = '<script>window.__job = {"hashSlug":"1234567890","isExpired":true}</script>'
        rows, _ = boards.crawl(["https://123job.vn/viec-lam/backend-1234567890"], 1, False, False, gemini_key="mock")
        self.assertFalse(rows)
        self.api.assert_not_called()

    def test_supported_board_paths(self):
        for url in [DETAIL, "https://careerviet.vn/vi/tim-viec-lam/dev.abcde123.html",
                    "https://123job.vn/viec-lam/backend-1234567890"]:
            self.assertEqual(boards.gemini.canonical_posting(url, boards.host(url)), boards.identify(url)[1:])
        self.assertIsNone(boards.gemini.canonical_posting(LIST, boards.host(LIST)))
