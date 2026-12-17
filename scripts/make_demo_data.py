"""Build a demo data folder for screenshots: public job listings from a real fetch, plus the made-up demo profile and
made-up applications. Nothing personal is copied (no profile, applications, notes or Claude-written text).

Usage: python scripts/make_demo_data.py path/to/jobhunt.db OUT_DIR
"""
import json
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from jobhunt.filters import india_ok, title_ok  # noqa: E402
from jobhunt.store import Store, now  # noqa: E402

src, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
(out / "jobhunt.db").unlink(missing_ok=True)
store = Store(out / "jobhunt.db")

jobs = [json.loads(d) for (d,) in sqlite3.connect(src).execute("SELECT data FROM jobs")]
jobs = [j for j in jobs if title_ok(j["title"]) and len(j["title"]) < 90 and india_ok(j["location"], j.get("remote"))]
print(f"{store.save_jobs(jobs)[1]} public listings copied")

today = date.today()
picks = [j for j in jobs if j.get("description")][:6]
statuses = ["applied", "applied", "interview", "shortlisted", "shortlisted", "applied"]
for j, st in zip(picks, statuses):
    applied = (today - timedelta(days=6)).isoformat() if st != "shortlisted" else ""
    store.tracker_put(j["id"], {"status": st, "title": j["title"], "company": j["company"], "location": j["location"],
                                "url": j["url"], "site": j.get("site") or j["source"], "appliedOn": applied,
                                "followUp": (today - timedelta(days=1)).isoformat() if st == "applied" else "",
                                "notes": "Demo entry"})
store.meta_set("fetched_at", now())
print(f"{len(picks)} demo applications, data in {out}")
