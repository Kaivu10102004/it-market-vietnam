import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
from uuid import uuid4

from .runs import CrawlRun
from .sources import SOURCES, Options


STATIC = Path(__file__).with_name("web")
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


class Dashboard(ThreadingHTTPServer):
    def __init__(self, port):
        super().__init__(("127.0.0.1", port), DashboardHandler)
        self.run = None
        self.run_lock = Lock()

    def start_crawl(self, body):
        source_ids = body.get("sources")
        if not isinstance(source_ids, list):
            raise ValueError("Hãy chọn nguồn cần thu thập.")
        query = body.get("query", "")
        options = Options(body.get("pages", 3), query.strip() if isinstance(query, str) else query,
                          body.get("city") or None, body.get("days"), body.get("target"))
        with self.run_lock:
            if self.run and self.run.snapshot()["status"] == "running":
                return False
            output = Path("data/runs") / f"jobs-{uuid4().hex}.csv"
            self.run = CrawlRun(source_ids, options, output)
            Thread(target=self.run.execute, daemon=True, name="market-crawl").start()
            return True


class DashboardHandler(BaseHTTPRequestHandler):
    def is_local(self):
        port = self.server.server_port
        hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        return host in hosts and (origin is None or origin == f"http://{host}")

    def reply(self, status, content_type, content, attachment=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        if attachment:
            self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
        self.end_headers()
        self.wfile.write(content)

    def json_reply(self, status, body):
        self.reply(status, "application/json; charset=utf-8", json.dumps(body, ensure_ascii=False).encode())

    def do_GET(self):
        if not self.is_local():
            self.json_reply(403, {"error": "Giao diện chỉ chạy trên máy này."})
            return
        if self.path in ASSETS:
            filename, content_type = ASSETS[self.path]
            self.reply(200, content_type, (STATIC / filename).read_bytes())
            return
        run = self.server.run
        if self.path == "/api/state":
            self.json_reply(200, {
                "sources": [
                    {"id": key, "name": source.label, "description": source.description,
                     "available": source.available, "configuration": source.configuration,
                     "historical": source.historical}
                    for key, source in SOURCES.items()
                ],
                "run": run.snapshot() if run else None,
            })
        elif self.path == "/api/download" and run and run.snapshot()["download_ready"]:
            try:
                content = run.output.read_bytes()
            except OSError:
                self.json_reply(404, {"error": "Tệp CSV hiện không còn ở đường dẫn đã lưu."})
            else:
                self.reply(200, "text/csv; charset=utf-8", content, run.output.name)
        else:
            self.json_reply(404, {"error": "Không tìm thấy tài nguyên."})

    def do_POST(self):
        if not self.is_local():
            self.json_reply(403, {"error": "Giao diện chỉ chạy trên máy này."})
            return
        if self.path not in {"/api/start", "/api/stop"} or self.headers.get_content_type() != "application/json":
            self.json_reply(400, {"error": "Yêu cầu không hợp lệ."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= 8192:
                raise ValueError("Yêu cầu không hợp lệ.")
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError("Yêu cầu không hợp lệ.")
            if self.path == "/api/start":
                accepted = self.server.start_crawl(body)
            else:
                with self.server.run_lock:
                    run = self.server.run
                    accepted = run is not None and run.snapshot()["status"] == "running"
                    if accepted:
                        run.cancel.set()
        except (ValueError, TypeError) as error:
            self.json_reply(400, {"error": str(error)})
            return
        self.json_reply(202 if accepted else 409, {"ok": accepted, "error": None if accepted else "Trạng thái phiên đã thay đổi."})

    def log_message(self, format, *args):
        if self.command == "POST":
            super().log_message(format, *args)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Giao diện theo dõi tiến độ thu thập tin IT trên máy này.")
    parser.add_argument("--port", type=int, default=8765, help="Cổng HTTP trên 127.0.0.1 (mặc định 8765).")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("--port phải nằm trong khoảng 1–65535.")
    try:
        with Dashboard(args.port) as server:
            print(f"Mở http://127.0.0.1:{server.server_port} để theo dõi tiến độ.", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except OSError as error:
        parser.exit(1, f"Không mở được giao diện: {error}\n")
