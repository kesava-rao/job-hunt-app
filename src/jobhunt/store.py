"""SQLite storage. Three tables, each row holding a JSON document:

  jobs     one row per job (id = hash of title + company), with first/last time a fetch saw it
  tracker  your applications: status, dates, notes (also jobs you added by hand)
  meta     small key/value items: profile, last fetch time, Claude-tailored notes, the last apply kit opened

JSON columns keep the schema stable while job fields differ between sources.
"""
import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path):
        self.path = path
        with self.conn() as c:
            # WAL: the page can read and save while a fetch is writing, instead of waiting on one big lock.
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, data TEXT, first_seen TEXT, last_seen TEXT)")
            c.execute("CREATE TABLE IF NOT EXISTS tracker (id TEXT PRIMARY KEY, data TEXT, updated TEXT)")
            c.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)")
            c.execute("CREATE INDEX IF NOT EXISTS jobs_last_seen ON jobs(last_seen)")

    @contextmanager
    def conn(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        try:
            with c:          # commits on success, rolls back on error
                yield c
        finally:
            c.close()

    def backup(self, folder, keep=7):
        """Once a day, copy the database to folder/jobhunt-YYYY-MM-DD.db and keep the newest `keep` copies.

        Uses SQLite's online backup, so the copy is consistent even while the app is writing.
        Returns the path of today's backup.
        """
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"jobhunt-{date.today().isoformat()}.db"
        if not target.exists():
            tmp = target.with_suffix(".tmp")
            src, dst = sqlite3.connect(self.path), sqlite3.connect(tmp)
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
            tmp.replace(target)          # a half-written copy never looks like a finished one
        for old in sorted(folder.glob("jobhunt-*.db"))[:-keep]:
            old.unlink()
        return target

    # ---------- meta ----------
    def meta_get(self, key, default=None):
        with self.conn() as c:
            r = c.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
        return json.loads(r["v"]) if r else default

    def meta_set(self, key, value):
        with self.conn() as c:
            c.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, json.dumps(value)))

    # ---------- jobs ----------
    @staticmethod
    def upsert_job(c, job):
        """Insert a new job (returns True) or merge it into the existing one (returns False).

        The same job often shows up on several sites. Fields already known are kept unless the new copy has a
        value, and `sources` collects every source that listed it.
        """
        row = c.execute("SELECT data FROM jobs WHERE id=?", (job["id"],)).fetchone()
        if row:
            old = json.loads(row["data"])
            sources = sorted((set(old.get("sources") or [old.get("source")]) | {job.get("source")}) - {None})
            merged = {**old, **{k: v for k, v in job.items() if v not in (None, "")}, "sources": sources}
            c.execute("UPDATE jobs SET data=?, last_seen=? WHERE id=?", (json.dumps(merged), now(), job["id"]))
            return False
        job = {**job, "sources": [job.get("source")]}
        c.execute("INSERT INTO jobs(id, data, first_seen, last_seen) VALUES (?,?,?,?)",
                  (job["id"], json.dumps(job), now(), now()))
        return True

    def save_jobs(self, jobs, on_each=None):
        """Save an iterable of jobs; returns (seen, added). Commits per 50 so a long fetch saves as it goes."""
        seen = added = 0
        batch = []
        for job in jobs:
            batch.append(job)
            if len(batch) >= 50:
                a = self._save_batch(batch)
                seen, added = seen + len(batch), added + a
                batch = []
            if on_each:
                on_each()
        if batch:
            seen, added = seen + len(batch), added + self._save_batch(batch)
        return seen, added

    def _save_batch(self, batch):
        with self.conn() as c:
            return sum(self.upsert_job(c, j) for j in batch)

    def jobs(self, keep_days):
        """Jobs seen by a fetch in the last `keep_days` days (older ones have probably closed)."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=int(keep_days))).isoformat()
        with self.conn() as c:
            rows = c.execute("SELECT data, first_seen FROM jobs WHERE last_seen >= ?", (cutoff,)).fetchall()
        return [{**json.loads(r["data"]), "first_seen": r["first_seen"]} for r in rows]

    def job(self, jid):
        with self.conn() as c:
            r = c.execute("SELECT data FROM jobs WHERE id=?", (jid,)).fetchone()
        return json.loads(r["data"]) if r else None

    # ---------- tracker ----------
    def tracker(self):
        with self.conn() as c:
            return {r["id"]: json.loads(r["data"]) for r in c.execute("SELECT id, data FROM tracker")}

    def tracker_get(self, jid):
        with self.conn() as c:
            r = c.execute("SELECT data FROM tracker WHERE id=?", (jid,)).fetchone()
        return json.loads(r["data"]) if r else None

    def tracker_put(self, jid, rec):
        with self.conn() as c:
            c.execute("INSERT OR REPLACE INTO tracker VALUES (?,?,?)", (jid, json.dumps(rec), now()))

    def tracker_delete(self, jid):
        with self.conn() as c:
            c.execute("DELETE FROM tracker WHERE id=?", (jid,))
