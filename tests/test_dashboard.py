import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from unittest.mock import Mock, patch

from it_market import dashboard
from it_market.sources import Source


class DashboardTest(unittest.TestCase):
    def setUp(self):
        # Exercise the real HTTP handlers with an in-memory connection and no worker.
        self.server = dashboard.Dashboard.__new__(dashboard.Dashboard)
        self.server.server_port = 8765
        self.server.run_lock = Lock()
        self.server.run = None
        self.thread = self.enterContext(patch.object(dashboard, "Thread"))
        self.enterContext(patch.object(dashboard.DashboardHandler, "log_message"))
        self.enterContext(patch.dict(dashboard.SOURCES, {"fixture": Source("Test", "", Mock())}, clear=True))

    def request(self, path, payload=None):
        conn = Mock()
        data = b"" if payload is None else json.dumps(payload).encode()
        method = "POST" if data else "GET"
        headers = (f"{method} {path} HTTP/1.0\r\nHost: localhost:8765\r\n"
                   f"Content-Type: application/json\r\nContent-Length: {len(data)}\r\n\r\n")
        conn.makefile.return_value = io.BytesIO(headers.encode() + data)
        dashboard.DashboardHandler(conn, ("127.0.0.1", 12345), self.server)
        response = b"".join(call.args[0] for call in conn.sendall.call_args_list)
        head, body = response.split(b"\r\n\r\n", 1)
        return int(head.split()[1]), body

    def test_start_conflict_and_stop(self):
        self.assertEqual(self.request("/api/stop", {})[0], 409)
        body = {"sources": ["fixture"], "query": "  Python  "}
        self.assertEqual(self.request("/api/start", body)[0], 202)
        self.assertEqual(self.server.run.options.query, "Python")
        self.assertEqual(self.request("/api/start", body)[0], 409)
        self.thread.return_value.start.assert_called_once()
        self.assertEqual(self.request("/api/stop", {})[0], 202)
        self.assertTrue(self.server.run.cancel.is_set())

    def test_invalid_input_never_starts_worker(self):
        for payload in ([], {}, {"sources": []}, {"sources": ["fixture"], "pages": 0}):
            self.assertEqual(self.request("/api/start", payload)[0], 400)
        self.thread.assert_not_called()

    def test_initial_state_and_download_availability(self):
        status, body = self.request("/api/state")
        self.assertEqual(status, 200)
        self.assertIsNone(json.loads(body)["run"])
        self.assertEqual(self.request("/api/download")[0], 404)
        with TemporaryDirectory() as folder:
            self.server.run = Mock(output=Path(folder) / "jobs.csv")
            self.server.run.snapshot.return_value = {"download_ready": True}
            self.assertEqual(self.request("/api/download")[0], 404)
            self.server.run.output.write_bytes(b"job_id\n1")
            self.assertEqual(self.request("/api/download"), (200, b"job_id\n1"))
