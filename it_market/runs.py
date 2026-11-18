import logging
from copy import deepcopy
from functools import partial
from sqlite3 import Error as SQLiteError
from threading import Event, Lock

from .history import DATABASE, History
from .sources import SOURCES, now
from .storage import write_csv


class RunCancelled(Exception):
    pass


class TargetReached(Exception):
    pass


class CrawlRun:
    def __init__(self, source_ids, options, output, on_log=None, *, history_path=DATABASE):
        if not source_ids or any(not isinstance(key, str) or key not in SOURCES for key in source_ids):
            raise ValueError("Hãy chọn ít nhất một nguồn trong danh sách.")
        self.options = options
        self.output = output
        self.on_log = on_log
        self.history_path = history_path
        self.cancel = Event()
        self.lock = Lock()
        self.jobs = {}
        self.state = {
            "status": "running", "started_at": now().isoformat(), "finished_at": None,
            "sources": {key: {"status": "queued", "scanned": 0, "matches": None, "saved": 0,
                              "new": 0, "existing": 0, "filtered": 0, "unreadable": 0, "duplicate": 0,
                              "message": "Đang chờ", "stop_reason": None} for key in dict.fromkeys(source_ids)},
            "jobs": 0, "target": options.target, "target_reached": False,
            "with_skills": 0, "with_salary": 0, "latest": [], "log": [], "download_ready": False,
        }

    def snapshot(self):
        with self.lock:
            return deepcopy(self.state)

    def check(self):
        if self.cancel.is_set():
            raise RunCancelled

    def log(self, source, message):
        with self.lock:
            self.state["log"].append({"time": now().isoformat(), "source": source, "message": message})
            self.state["log"] = self.state["log"][-60:]
        if self.on_log:
            self.on_log(source, message)

    def set_source(self, key, **values):
        with self.lock:
            self.state["sources"][key].update(values)

    def page(self, key, scanned, matches, message):
        self.set_source(key, scanned=scanned, matches=matches, message=message)
        self.log(key, message)

    def count(self, key, field, amount=1):
        with self.lock:
            self.state["sources"][key][field] += amount

    def add_job(self, history, key, row):
        identity = (key, str(row["job_id"]))
        if identity in self.jobs:
            self.count(key, "duplicate")
            return
        new = history.record(key, row, now().isoformat())
        self.jobs[identity] = row
        with self.lock:
            self.state["jobs"] += 1
            self.state["with_skills"] += bool(row["skills"])
            self.state["with_salary"] += row["salary_min"] is not None or row["salary_max"] is not None
            self.state["sources"][key]["saved"] += 1
            self.state["sources"][key]["new" if new else "existing"] += 1
            self.state["latest"] = [row, *self.state["latest"][:9]]
            reached = self.options.target is not None and len(self.jobs) >= self.options.target
            self.state["target_reached"] = reached
        if reached:
            raise TargetReached

    def execute(self):
        try:
            with History.open(self.history_path) as history:
                self.execute_sources(history)
        except (OSError, SQLiteError):
            logging.exception("Lỗi mở hoặc sử dụng SQLite")
            message = "Không mở hoặc ghi được cơ sở dữ liệu SQLite."
            for key in self.state["sources"]:
                if self.state["sources"][key]["status"] in {"queued", "running"}:
                    self.set_source(key, status="error", message=message, stop_reason=message)
            self.log(None, message)
            with self.lock:
                self.state.update(status="error", finished_at=now().isoformat())

    def execute_sources(self, history):
        outcomes = []
        target_message = f"Đã đủ {self.options.target} tin"
        for key, progress in self.state["sources"].items():
            source = SOURCES[key]
            if self.state["target_reached"]:
                self.set_source(key, status="skipped", message=target_message, stop_reason=target_message)
                continue
            if self.cancel.is_set():
                message = "Đã dừng trước khi chạy"
                self.set_source(key, status="cancelled", message=message, stop_reason=message)
                continue
            collector = source.collector
            if collector is None:
                message = f"Chưa cấu hình {source.configuration}"
                self.set_source(key, status="unavailable", message=message, stop_reason=message)
                self.log(key, message)
                outcomes.append("unavailable")
                continue
            self.set_source(key, status="running", message="Đang kết nối…")
            self.log(key, "Bắt đầu thu thập")
            try:
                reason = collector(self.options, partial(self.page, key),
                                   partial(self.add_job, history, key), self.check,
                                   partial(self.count, key), history)
            except RunCancelled:
                status, message = "cancelled", "Đã dừng"
            except TargetReached:
                status, message = "done", target_message
            except (OSError, ValueError) as error:
                status, message = "error", str(error)
            except SQLiteError:
                logging.exception("Lỗi ghi lịch sử nguồn %s", key)
                status, message = "error", "Không ghi được tiến độ vào SQLite."
            except Exception:
                logging.exception("Lỗi nguồn %s", key)
                status, message = "error", "Nguồn trả dữ liệu ngoài định dạng dự kiến."
            else:
                status, message = "done", reason
            self.set_source(key, status=status, message=message, stop_reason=message)
            summary = (f"{message} · {progress['new']} mới · {progress['existing']} đã có · "
                       f"{progress['filtered']} bị lọc · {progress['unreadable']} không đọc được")
            self.log(key, summary)
            outcomes.append(status)

        ready = False
        status = "done" if all(outcome == "done" for outcome in outcomes) else "partial" if "done" in outcomes or self.jobs else "error"
        if self.cancel.is_set():
            status = "cancelled"
        if self.jobs or "done" in outcomes:
            try:
                write_csv(self.output, self.jobs.values())
                ready = True
            except (OSError, ValueError) as error:
                self.log(None, f"Lỗi ghi CSV: {error}")
                status = "error"
        with self.lock:
            self.state.update(status=status, finished_at=now().isoformat(), download_ready=ready)
