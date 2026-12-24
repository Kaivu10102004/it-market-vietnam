import io
import sys
import unittest
from unittest.mock import patch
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
        cls.enterClassContext(patch.object(site, "stacking_model", FakeModel()))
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

    def test_voting_is_opt_in_and_does_not_change_cv_score(self):
        data = self.profile(cv=self.read_cv()["cv"])
        variant = dict(data, salary_model="vote")
        with patch.object(site, "VOTING_ENABLED", False):
            self.assertEqual(self.client.post("/api/phan-tich", json=variant).status_code, 400)
        with patch.object(site, "VOTING_ENABLED", True), patch.object(site, "voting_model", FakeModel()):
            original = self.client.post("/api/phan-tich", json=data).json
            changed = self.client.post("/api/phan-tich", json=variant).json
            self.assertEqual((original["salary_model"], changed["salary_model"]), ("stack", "vote"))
            self.assertEqual(original["score"], changed["score"])
            self.assertIn('value="vote"', self.client.get("/").get_data(as_text=True))

    def test_stacking_default_and_cache(self):
        with patch.object(site, "stacking_model", None), patch("benchmark.EnsembleSalaryModel") as factory:
            factory.return_value = FakeModel()
            for data in [self.profile(), self.profile(salary_model="stack")]:
                self.assertEqual(self.client.post("/api/phan-tich", json=data).json["salary_model"], "stack")
            factory.assert_called_once_with(site.training_data, "stack")
            self.assertIn('value="stack" selected', self.client.get("/").get_data(as_text=True))

    def test_old_salary_api(self):
        response = self.client.post("/api/luong", json=self.profile())
        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
