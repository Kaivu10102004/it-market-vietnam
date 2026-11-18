import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from time import time


DATABASE = Path("data/crawl.sqlite3")
RESULT_TTL = 7 * 24 * 60 * 60
FAILURE_TTL = 24 * 60 * 60


class History:
    @classmethod
    @contextmanager
    def open(cls, path=DATABASE):
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=15)) as connection:
            yield cls(connection)

    def __init__(self, connection):
        self.db = connection
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS jobs (
                source TEXT NOT NULL,
                job_id TEXT NOT NULL,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                result TEXT NOT NULL,
                PRIMARY KEY (source, job_id)
            );
            CREATE TABLE IF NOT EXISTS gemini_checks (
                source TEXT NOT NULL,
                job_id TEXT NOT NULL,
                url TEXT NOT NULL,
                checked_at REAL NOT NULL,
                result TEXT,
                PRIMARY KEY (source, job_id)
            );
        """)

    def record(self, source, row, seen_at):
        job_id = str(row["job_id"])
        data = json.dumps(row, ensure_ascii=False)
        with self.db:
            inserted = self.db.execute("""
                INSERT INTO jobs VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (source, job_id) DO NOTHING
            """, (source, job_id, seen_at, seen_at, data)).rowcount
            if not inserted:
                self.db.execute("""
                    UPDATE jobs SET last_seen = ?, result = ?
                    WHERE source = ? AND job_id = ? AND last_seen <= ?
                """, (seen_at, data, source, job_id, seen_at))
        return bool(inserted)

    def jobs(self):
        for (data,) in self.db.execute("SELECT result FROM jobs ORDER BY first_seen, source, job_id"):
            yield json.loads(data)

    def gemini_check(self, source, job_id, url):
        entry = self.db.execute("""
            SELECT checked_at, result FROM gemini_checks WHERE source = ? AND job_id = ? AND url = ?
        """, (source, job_id, url)).fetchone()
        if entry is None:
            return None, None, False
        checked_at, data = entry
        ttl = RESULT_TTL if data is not None else FAILURE_TTL
        fresh = 0 <= time() - checked_at < ttl
        return checked_at, json.loads(data) if data is not None and fresh else None, fresh

    def save_gemini_batch(self, source, postings, results, *, checked_at=None):
        if checked_at is None:
            checked_at = time()
        with self.db:
            self.db.executemany("""
                INSERT INTO gemini_checks VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (source, job_id) DO UPDATE SET
                    url = excluded.url, checked_at = excluded.checked_at, result = excluded.result
                WHERE gemini_checks.checked_at <= excluded.checked_at
            """, (
                (source, job_id, url, checked_at, json.dumps(results[job_id], ensure_ascii=False)
                 if job_id in results else None)
                for job_id, url in postings.items()
            ))
