"""Draw a fixed random sample of collected jobs for hand-labelling (git-ignored: it holds full postings).

Usage: python scripts/sample_jobs.py path/to/jobhunt.db NAME [--n 100] [--seed 42] [--exclude eval/labels_dev.csv]
Writes eval/jobs_NAME.jsonl. --exclude skips jobs already in another labelled set, so a test set never overlaps
the set the scoring was tuned on.
"""
import argparse
import csv
import json
import random
import sqlite3
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("db")
ap.add_argument("name")
ap.add_argument("--n", type=int, default=100)
ap.add_argument("--seed", type=int, default=42)
ap.add_argument("--exclude", action="append", default=[])
a = ap.parse_args()

skip = {r["id"] for f in a.exclude for r in csv.DictReader(open(f, encoding="utf-8"))}
rows = [json.loads(d) for (d,) in sqlite3.connect(a.db).execute("SELECT data FROM jobs ORDER BY id")]
rows = [r for r in rows if r["id"] not in skip]
random.Random(a.seed).shuffle(rows)
out = Path(__file__).parents[1] / "eval" / f"jobs_{a.name}.jsonl"
keep = ("id", "title", "company", "location", "area", "remote", "source", "posted", "description", "snippet")
with out.open("w", encoding="utf-8") as f:
    for j in rows[:a.n]:
        f.write(json.dumps({k: j.get(k) for k in keep}, ensure_ascii=False) + "\n")
print(f"{min(a.n, len(rows))} of {len(rows)} jobs -> {out}")
