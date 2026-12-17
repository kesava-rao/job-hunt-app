import sqlite3
from datetime import datetime, timedelta, timezone

from jobhunt.store import Store


def job(i, **kw):
    return {"id": f"j{i}", "title": f"Engineer {i}", "company": "Acme", "source": "JobSpy", "url": "https://x/1", **kw}


def test_same_job_from_two_sources_is_merged(tmp_path):
    s = Store(tmp_path / "t.db")
    seen, added = s.save_jobs([job(1, salary_min=None, description="short"),
                               job(1, source="Company boards", salary_min="900000", description="")])
    assert (seen, added) == (2, 1)
    [j] = s.jobs(30)
    assert j["sources"] == ["Company boards", "JobSpy"]
    assert j["salary_min"] == "900000"         # new value filled in
    assert j["description"] == "short"         # empty value does not wipe the old one


def test_counts_across_batches(tmp_path):
    s = Store(tmp_path / "t.db")
    ticks = []
    seen, added = s.save_jobs((job(i) for i in range(120)), on_each=lambda: ticks.append(1))
    assert (seen, added, len(ticks)) == (120, 120, 120)
    assert s.save_jobs([job(5), job(500)]) == (2, 1)


def test_old_jobs_hidden(tmp_path):
    s = Store(tmp_path / "t.db")
    s.save_jobs([job(1), job(2)])
    old = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()
    with sqlite3.connect(tmp_path / "t.db") as c:
        c.execute("UPDATE jobs SET last_seen=? WHERE id='j1'", (old,))
    assert [j["id"] for j in s.jobs(30)] == ["j2"]
    assert len(s.jobs(60)) == 2


def test_meta_and_tracker(tmp_path):
    s = Store(tmp_path / "t.db")
    assert s.meta_get("missing", {"x": 1}) == {"x": 1}
    s.meta_set("k", {"a": [1, 2]})
    assert s.meta_get("k") == {"a": [1, 2]}
    s.tracker_put("j1", {"status": "applied"})
    assert s.tracker() == {"j1": {"status": "applied"}}
    s.tracker_delete("j1")
    assert s.tracker_get("j1") is None
