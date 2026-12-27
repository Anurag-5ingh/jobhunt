from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, List, Optional

from .models import Job

# assessment = applied but waiting on a test/assignment the user must do (URL + steps in the `action` column)
STATUSES = ("new", "shortlisted", "applied", "assessment", "skipped", "rejected", "interview", "offer")
APPLIED_STAGES = ("applied", "assessment", "interview", "offer", "rejected")


class Store:
    """SQLite record of every job ever seen, when we first saw it, and its application status."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.execute("""CREATE TABLE IF NOT EXISTS jobs (
            uid TEXT PRIMARY KEY, source TEXT, company TEXT, title TEXT, location TEXT, url TEXT,
            posted_at TEXT, first_seen TEXT, last_seen TEXT, status TEXT DEFAULT 'new', notes TEXT DEFAULT '',
            data TEXT)""")
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(jobs)")}
        for col in ("applied_at", "status_url", "action"):  # added after the first version of the table
            if col not in cols:
                self.db.execute(f"ALTER TABLE jobs ADD COLUMN {col} TEXT DEFAULT ''")
        self.db.commit()

    def upsert(self, jobs: Iterable[Job]) -> int:
        """Record jobs; sets job.first_seen. Returns how many were never seen before."""
        now = datetime.now(timezone.utc).isoformat()
        new = 0
        for j in jobs:
            row = self.db.execute("SELECT first_seen FROM jobs WHERE uid=?", (j.uid,)).fetchone()
            if row:
                j.first_seen = datetime.fromisoformat(row[0])
                self.db.execute("UPDATE jobs SET last_seen=?, title=?, location=?, url=?, posted_at=?, data=? WHERE uid=?",
                                (now, j.title, j.location, j.url, j.to_dict()["posted_at"], json.dumps(j.to_dict()), j.uid))
            else:
                new += 1
                j.first_seen = datetime.fromisoformat(now)
                d = j.to_dict()
                self.db.execute("INSERT INTO jobs (uid, source, company, title, location, url, posted_at, first_seen,"
                                " last_seen, data) VALUES (?,?,?,?,?,?,?,?,?,?)",
                                (j.uid, j.source, j.company, j.title, j.location, j.url, d["posted_at"], now, now,
                                 json.dumps(d)))
        self.db.commit()
        return new

    def status_of(self, uid: str) -> Optional[str]:
        row = self.db.execute("SELECT status FROM jobs WHERE uid=?", (uid,)).fetchone()
        return row[0] if row else None

    def set_status(self, uid: str, status: str, note: str = "", status_url: str = "", action: str = "") -> bool:
        if status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        cur = self.db.execute(
            "UPDATE jobs SET status=?, notes=CASE WHEN ?='' THEN notes ELSE ? END,"
            " status_url=CASE WHEN ?='' THEN status_url ELSE ? END,"
            " action=CASE WHEN ?='' THEN action ELSE ? END,"
            " applied_at=CASE WHEN ? IN ('applied', 'assessment') AND COALESCE(applied_at,'')='' THEN ? ELSE applied_at END"
            " WHERE uid=?",
            (status, note, note, status_url, status_url, action, action, status, datetime.now(timezone.utc).isoformat(), uid))
        self.db.commit()
        return cur.rowcount > 0

    def applications(self) -> List[dict]:
        """Every job at or past the 'applied' stage, newest application first."""
        rows = self.db.execute(
            "SELECT data, status, notes, applied_at, status_url, action FROM jobs WHERE status IN (%s)"
            " ORDER BY applied_at DESC" % ",".join("?" * len(APPLIED_STAGES)), APPLIED_STAGES).fetchall()
        return [{**json.loads(d), "status": s, "notes": n, "applied_at": a, "status_url": u, "action": ac or ""}
                for d, s, n, a, u, ac in rows]

    def seen_since(self, since_iso: str) -> List[tuple]:
        """[(Job, status)] for every job fetched at or after since_iso (i.e. still open at the last poll)."""
        rows = self.db.execute("SELECT data, status FROM jobs WHERE last_seen >= ? AND data IS NOT NULL",
                               (since_iso,)).fetchall()
        return [(Job.from_dict(json.loads(d)), s) for d, s in rows]

    def by_status(self, status: str) -> List[dict]:
        rows = self.db.execute("SELECT data, status, notes FROM jobs WHERE status=? ORDER BY last_seen DESC",
                               (status,)).fetchall()
        return [{**json.loads(d), "status": s, "notes": n} for d, s, n in rows]
