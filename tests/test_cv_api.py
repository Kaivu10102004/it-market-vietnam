import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "salary_site"))
import app as site

class FakeModel:
    """Thay Random Forest để test chạy nhanh; chỉ nhận kỹ năng mô hình thật biết."""

    def predict(self, role, city, level, years, skills, title):
        assert set(skills) <= set(site.vocabulary)
        return 20.0, 15.0, 25.0


CV = """a@b.vn
Kinh nghiệm
Backend Developer 2023 - 2025
Xây API bằng Java và Docker
Kỹ năng
Java, MySQL
"""


class AnalyzeApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        site.model = FakeModel()
        cls.client = site.app.test_client()

    def read_cv(self):
        data = {"cv": (io.BytesIO(CV.encode()), "cv.txt")}
        return self.client.post("/api/cv", data=data).get_json()

    def profile(self, **changes):
        return {"title": "Backend Developer", "role": "Backend", "city": site.cities[0],
                "level": site.levels[0], "years": 2, "skills": ["java", "mysql"], **changes}

    def test_full_analysis(self):
        facts = self.read_cv()["cv"]
        response = self.client.post("/api/phan-tich", json=self.profile(cv=facts))
        body = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        parts = body["score"]["parts"]
        self.assertEqual(body["score"]["total"], round(sum(p["points"] for p in parts.values())))
        self.assertTrue(body["jobs"])
        self.assertFalse({"java", "mysql"} & {row["skill"] for row in body["learn"]})
        self.assertIn("estimate", body["salary"])

    def test_without_cv_has_no_total(self):
        body = self.client.post("/api/phan-tich", json=self.profile()).get_json()
        self.assertIsNone(body["score"]["total"])
        self.assertIsNone(body["fixes"])

    def test_bad_input(self):
        for bad in (self.profile(skills=[{}]), self.profile(cv={"contact": 1}), self.profile(role="x"), []):
            self.assertEqual(self.client.post("/api/phan-tich", json=bad).status_code, 400)

    def test_old_salary_api(self):
        response = self.client.post("/api/luong", json=self.profile())
        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
