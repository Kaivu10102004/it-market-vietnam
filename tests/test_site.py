import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from docx import Document
from pypdf import PdfWriter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "salary_site"))
import app as site
import cv_score


class SiteTest(unittest.TestCase):
    def setUp(self):
        self.client = site.app.test_client()

    def upload(self, name, raw):
        response = self.client.post("/api/cv", data={"cv": (io.BytesIO(raw), name)})
        self.addCleanup(response.request.input_stream.close)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        return response

    def test_reject_bad_files_with_actionable_errors(self):
        self.assertEqual(self.client.post("/api/cv").status_code, 400)
        for name, raw, status, hint in [
            ("x.csv", b"a,b", 400, "PDF"),
            ("x.txt", b"\xff", 400, "UTF-8"),
            ("x.txt", b"   short  ", 422, "văn bản"),
            ("x.docx", b"broken", 422, "định dạng"),
            ("x.txt", b"x" * (site.MAX_FILE + 1), 400, "5 MB"),
            ("x.txt", b"x" * (site.MAX_FILE + 65536), 413, "5 MB"),
        ]:
            with self.subTest(name=name, size=len(raw)):
                response = self.upload(name, raw)
                self.assertEqual(response.status_code, status)
                self.assertIn(hint, response.json["error"])

    def test_pdf_page_limit_and_no_text(self):
        for pages, expected in [(15, 422), (16, 400)]:
            writer = PdfWriter()
            for _ in range(pages):
                writer.add_blank_page(width=200, height=200)
            buffer = io.BytesIO()
            writer.write(buffer)
            self.assertEqual(self.upload("cv.pdf", buffer.getvalue()).status_code, expected)

    def test_docx_table_and_paragraph_are_both_read(self):
        doc = Document()
        doc.add_paragraph("Junior Backend Developer")
        doc.add_table(1, 1).cell(0, 0).text = "Java, Docker, Hà Nội"
        buffer = io.BytesIO()
        doc.save(buffer)
        result = self.upload("sample.DOCX", buffer.getvalue()).json
        self.assertEqual((result["role"], result["city"]), ("Backend", "Hà Nội"))
        self.assertTrue({"java", "docker"} <= set(result["skills"]))

    def test_utf8_bom_long_intro_and_private_content(self):
        raw = ("x" * 100 + "\nBackend Developer\nprivate@example.org\nSkills\nJava").encode("utf-8-sig")
        response = self.upload("cv.txt", raw)
        self.assertEqual(response.json["title"], "Backend Developer")
        self.assertTrue(response.json["cv"]["contact"])
        self.assertNotIn(b"private@example.org", response.data)

    def test_invalid_facts_rejected_before_prediction(self):
        profile = self.upload("cv.txt", b"Junior Backend Developer\nSkills\nJava").json
        profile.update(city=site.cities[0], years=1)
        facts = profile.pop("cv")
        with patch.object(site, "predict_salary") as predict:
            for key, value in [("metric_lines", True), ("metric_lines", -1), ("metric_lines", 100001),
                               ("link", 1), ("short_forms", ["unknown"]), ("unlisted", [{}])]:
                with self.subTest(key=key, value=value):
                    response = self.client.post("/api/phan-tich", json=dict(profile, cv={**facts, key: value}))
                    self.assertEqual(response.status_code, 400)
                    self.assertIn("CV", response.json["error"])
            predict.assert_not_called()

    def test_salary_validation_and_model_reuse(self):
        profile = dict(salary_model="rf", title=" Backend Developer ", role="Backend", city=site.cities[0],
                       level=site.levels[0], years=0, skills=["java", "java"])
        with patch.object(site, "model", None), patch.object(site, "SalaryModel") as factory:
            for change in [dict(years=y) for y in [None, -1, 51, "NaN", "inf"]] + [
                dict(title=" "), dict(title="a" * 121), dict(skills=["unknown-skill"]), dict(city="")]:
                self.assertEqual(self.client.post("/api/luong", json={**profile, **change}).status_code, 400)
            factory.assert_not_called()
            factory.return_value.predict.return_value = (20.23, 10.19, 30.01)
            for years in (0, 50):
                response = self.client.post("/api/luong", json=dict(profile, years=years))
                self.assertEqual(response.json, dict(estimate=20.2, low=10.2, high=30))
            factory.assert_called_once()
            self.assertEqual(factory.return_value.predict.call_args.args[3:], (50, ["java"], "Backend Developer"))

    def test_report_and_homepage(self):
        for role in ("Backend", "unknown"):
            response = self.client.get("/", query_string={"skill_role": role})
            self.assertEqual(response.status_code, 200)
            self.assertIn("Phân tích hồ sơ", response.get_data(as_text=True))
        with TemporaryDirectory() as folder, patch.object(site, "REPORT", Path(folder) / "sample.pdf"):
            self.assertEqual(self.client.get("/bao-cao.pdf").status_code, 404)
            site.REPORT.write_bytes(b"%PDF-test")
            with self.client.get("/bao-cao.pdf") as response:
                self.assertEqual(response.mimetype, "application/pdf")
                self.assertEqual(response.data, b"%PDF-test")

    def test_score_cli_uses_explicit_years_and_role(self):
        with self.assertRaises(SystemExit):
            cv_score.main([])
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as output:
            path = Path(folder) / "profile.txt"
            path.write_text("Frontend Developer\nSkills\nJava, Docker, SQL", encoding="utf-8")
            with patch.object(sys, "path", sys.path.copy()):
                cv_score.main([str(path), "Backend", "2"])
        self.assertIn("Backend: ", output.getvalue())
        self.assertIn("Số năm kinh nghiệm: 2.0", output.getvalue())
        self.assertIn("Khớp:", output.getvalue())
