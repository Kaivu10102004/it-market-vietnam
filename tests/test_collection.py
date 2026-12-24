import io
import os
import unittest
from datetime import datetime, timezone
from email.message import Message
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from it_market import crawler, runs, sources
from it_market.sources import Options, Source


class CollectorTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, TECHJOBS_API_KEY=""))
        self.enterContext(patch.object(crawler.time, "sleep"))
        self.request = self.enterContext(patch.object(crawler, "request_json"))

    def test_skip_closed_duplicate_non_it_and_incomplete_postings(self):
        job = {"id": "1", "url": "https://example.org/1", "title": "Backend Developer"}
        items = [job, job, {}, dict(job, id="2", title="Sales"), dict(job, id="3")]
        self.request.side_effect = [
            {"jobs": items, "total": 5},
            {"result": {"structuredContent": {"id": "1", "key_skills": ["JS"]}}},
            {"result": {"_meta": {"techjobs.vn/reason": "not_found"}}},
        ]
        counts, saved, pages = [], [], Mock()
        jobs, scanned, total = crawler.crawl(pages=2, query="developer", days=None, city=None,
                                             check=Mock(), on_page=pages, on_count=counts.append, on_job=saved.append)
        self.assertEqual((len(jobs), scanned, total), (1, 5, 5))
        self.assertEqual(saved, jobs)
        self.assertEqual(jobs[0]["skills"], ["javascript"])
        self.assertEqual(counts, ["duplicate", "unreadable", "filtered", "unreadable"])
        pages.assert_called_once()

    def test_bad_responses_do_not_look_like_empty_results(self):
        self.request.return_value = {"jobs": []}
        with self.assertRaisesRegex(ValueError, "total"):
            crawler.crawl(pages=1, query="", days=None, city=None)
        self.request.return_value = {"result": {"structuredContent": {"id": "wrong"}}}
        with self.assertRaisesRegex(ValueError, "chi tiết"):
            crawler.get_details("1", "")

    def test_guest_limit_and_pagination(self):
        options = Options(pages=4)
        with self.assertRaises(ValueError):
            crawler.crawl(pages=4, query="", days=None, city=None)
        self.request.assert_not_called()
        self.request.return_value = {"total": 40, "jobs": [{}] * 10}
        reason = sources.collect_techjobs(options, Mock(), Mock(), Mock(), Mock(), None)
        self.assertIn("3 trang", reason)
        self.assertEqual(self.request.call_count, 3)

    def test_vietnam_date_filter_uses_local_midnight(self):
        collected = datetime(2026, 12, 22, 17, 1, tzinfo=timezone.utc)
        self.assertTrue(sources.matches_date(1, "2026-12-22T17:00:00Z", collected))
        for value in ("2026-12-22T16:59:59Z", "2026-12-24", None):
            self.assertFalse(sources.matches_date(1, value, collected))

    def test_greenhouse_filters_location_role_and_keywords(self):
        item = dict(id=1, title="Backend Developer", location={"name": "Hà Nội, Việt Nam"},
                    absolute_url="https://example.org/1", content="Django")
        rows = [item, dict(item, id=2, location={"name": "Paris"}), dict(item, id=3, content="Java"),
                dict(item, id=4, title="Sales"), dict(item, id=None)]
        saved = []
        with patch.object(sources, "request_json", return_value={"jobs": rows}):
            sources.collect_greenhouse("Example", "slug", Options(city="hanoi", query="django BACKEND"),
                                       Mock(), saved.append, Mock(), Mock(), None)
        self.assertEqual([job["job_id"] for job in saved], [1])

    def test_option_validation(self):
        for kwargs in (dict(days=91), dict(target=True), dict(pages=0), dict(city="none"), dict(query="a"*201)):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                Options(**kwargs)


class TransportTest(unittest.TestCase):
    @patch.object(crawler, "urlopen")
    def test_stream_matches_response_id(self, opened):
        stream = io.BytesIO(b': event\ndata: {"id": 2}\ndata: {"id": 1, "result": "ok"}\n')
        stream.headers = Message()
        stream.headers["Content-Type"] = "text/event-stream"
        opened.return_value = stream
        reply = crawler.request_json(crawler.DETAIL_URL, "", {"id": 1})
        self.assertEqual(reply["result"], "ok")

    @patch.object(crawler, "urlopen")
    def test_retry_delay_in_error(self, opened):
        opened.side_effect = HTTPError(crawler.SEARCH_URL, 429, "wait", {"Retry-After": "30"}, None)
        with self.assertRaisesRegex(ValueError, "30 giây"):
            crawler.request_json(crawler.SEARCH_URL, "")


class RunTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.registry = {"ok": Source("Test", "", self.collect),
                         "broken": Source("Broken", "", Mock(side_effect=OSError("offline"))),
                         "missing": Source("Missing", "", None)}
        self.enterContext(patch.object(runs, "SOURCES", self.registry))

    @staticmethod
    def collect(options, page, save, check, count, history):
        page(3, 3, "test")
        for identifier in (1, 1, 2):
            check()
            save(dict(job_id=identifier, skills=["sql"], nice_to_have_skills=[], salary_min=10, salary_max=None))
        return "done"

    def make_run(self, keys, target=None):
        return runs.CrawlRun(keys, Options(target=target), self.root / "out.csv", history_path=self.root / "db")

    def test_target_stops_later_sources_and_snapshot_is_independent(self):
        run = self.make_run(["ok", "broken"], target=1)
        run.execute()
        state = run.snapshot()
        self.assertEqual((state["jobs"], state["status"], state["target_reached"]), (1, "done", True))
        self.assertEqual(state["sources"]["broken"]["status"], "skipped")
        self.registry["broken"].collect.assert_not_called()
        state["latest"].clear()
        self.assertEqual(len(run.snapshot()["latest"]), 1)

    def test_partial_failure_preserves_csv_and_history(self):
        for expected in ("new", "existing"):
            run = self.make_run(["missing", "broken", "ok"])
            run.execute()
            state = run.snapshot()
            self.assertEqual(state["status"], "partial")
            self.assertTrue(state["download_ready"] and run.output.is_file())
            self.assertEqual(state["sources"]["ok"][expected], 2)
            self.assertEqual(state["sources"]["ok"]["duplicate"], 1)
            self.assertEqual(state["sources"]["missing"]["status"], "unavailable")

    def test_cancel_before_and_during_run(self):
        for early in (True, False):
            run = self.make_run(["ok"])
            if early:
                run.cancel.set()
            else:
                run.on_log = lambda *_: run.cancel.set()
            run.execute()
            self.assertEqual(run.snapshot()["status"], "cancelled")
            self.assertFalse(run.output.exists())

    def test_write_failure_does_not_offer_download(self):
        run = self.make_run(["ok"])
        with patch.object(runs, "write_csv", side_effect=OSError("full")):
            run.execute()
        self.assertEqual(run.snapshot()["status"], "error")
        self.assertFalse(run.snapshot()["download_ready"])
