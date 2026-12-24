import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

from it_market import gemini


DOMAIN = "topcv.vn"
POSTINGS = {str(i): f"https://www.topcv.vn/viec-lam/backend/{i}.html" for i in (1, 2)}


def response(text):
    metadata = [{"retrievedUrl": POSTINGS["1"], "urlRetrievalStatus": "URL_RETRIEVAL_STATUS_SUCCESS"},
                {"retrievedUrl": POSTINGS["2"], "urlRetrievalStatus": "URL_RETRIEVAL_STATUS_ERROR"}]
    candidate = {"urlContextMetadata": {"urlMetadata": metadata},
                 "content": {"parts": [{"thought": True, "text": "ignore"}, {"text": text}]}}
    return {"candidates": [candidate], "usageMetadata": {"totalTokenCount": 42}}


class PostingTest(unittest.TestCase):
    def test_read_bom_comments_duplicates_and_invalid_links(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "urls.txt"
            path.write_text("# sample\n\n" + POSTINGS["1"] + "?ref=abc\n" + POSTINGS["1"]
                            + "\nhttps://www.topcv.vn/viec-lam/search/3.html\n" + POSTINGS["2"],
                            encoding="utf-8-sig")
            self.assertEqual(gemini.read_postings(path, DOMAIN), (POSTINGS, 1, 1))

    def test_accept_only_detail_pages_for_selected_source(self):
        url = "https://vietnamworks.com/backend-4321-jv/#apply"
        self.assertEqual(gemini.canonical_posting(url, "vietnamworks.com"),
                         ("4321", "https://www.vietnamworks.com/backend-4321-jv"))
        for invalid in (None, url, "https://topcv.vn/", "https://topcv.vn/jobs"):
            self.assertIsNone(gemini.canonical_posting(invalid, DOMAIN))

    def test_skip_unverified_ids_and_keep_first_result(self):
        rows = [{"id": 1, "title": "Backend"}, {"id": "1", "title": "Duplicate"},
                {"id": 2}, {"id": 999}, None]
        text = "```json\n" + json.dumps(rows) + "\n```"
        self.assertEqual(gemini.parse_batch(response(text), POSTINGS, DOMAIN), ({"1": rows[0]}, 1, 42))

    def test_same_id_different_url_does_not_count_as_verified(self):
        changed = {"1": POSTINGS["1"].replace("backend", "frontend")}
        self.assertEqual(gemini.parse_batch(response('[{"id": 1}]'), changed, DOMAIN), ({}, 0, 42))
        self.assertEqual(gemini.parse_batch({}, POSTINGS, DOMAIN), ({}, 0, None))

    def test_verified_pages_require_valid_json_list(self):
        for text in ("[{", "{}", "null"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                gemini.parse_batch(response(text), POSTINGS, DOMAIN)


class BatchTest(unittest.TestCase):
    @patch.object(gemini, "urlopen")
    def test_request_contains_all_postings_and_model_specific_settings(self, opened):
        for model, expected in [(gemini.MODEL, {"thinkingBudget": 0}),
                                (gemini.ALTERNATE_MODEL, {"thinkingLevel": "MINIMAL"})]:
            opened.return_value = io.BytesIO(b'{"candidates":[]}')
            self.assertEqual(gemini.request_batch(POSTINGS, model, "fixture"), {"candidates": []})
            payload = json.loads(opened.call_args.args[0].data)
            self.assertEqual(payload["generationConfig"]["thinkingConfig"], expected)
            for identifier, url in POSTINGS.items():
                self.assertIn(f"{identifier} {url}", payload["contents"][0]["parts"][0]["text"])

    @patch.object(gemini, "request_batch")
    def test_fallback_on_unavailable_model(self, request):
        request.side_effect = [HTTPError("", 404, "missing", {}, None), {"ok": True}]
        result = gemini.batch_with_fallback(POSTINGS, gemini.MODEL, "fixture")
        self.assertEqual(result, ({"ok": True}, gemini.ALTERNATE_MODEL))
        self.assertEqual([c.args[1] for c in request.call_args_list], [gemini.MODEL, gemini.ALTERNATE_MODEL])

    @patch.object(gemini, "request_batch")
    def test_quota_or_timeout_does_not_retry(self, request):
        for error, message in [(HTTPError("", 429, "quota", {}, None), "429"), (TimeoutError(), "kết nối")]:
            request.reset_mock()
            request.side_effect = error
            with self.assertRaisesRegex(ValueError, message):
                gemini.batch_with_fallback(POSTINGS, gemini.MODEL, "fixture")
            request.assert_called_once()

    @patch.object(gemini, "request_batch")
    def test_secondary_failure_reports_final_status(self, request):
        request.side_effect = [HTTPError("", code, "failed", {}, None) for code in (403, 503)]
        with self.assertRaisesRegex(ValueError, "503"):
            gemini.batch_with_fallback(POSTINGS, gemini.MODEL, "fixture")
        self.assertEqual(request.call_count, 2)
