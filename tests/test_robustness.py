"""Things that go wrong in daily use: hand-edited files, bad input, crashes, and keeping your data safe."""
import json
import sqlite3
from datetime import date

import pytest
from fastapi.testclient import TestClient

from jobhunt.app import create_app
from jobhunt.demo_profile import DEMO_PROFILE
from jobhunt.store import Store


def client_for(data):
    return TestClient(create_app(data, runners={"feeds": lambda *a: iter(()), "boards": lambda *a: iter(())}),
                      base_url="http://127.0.0.1")


# ---------- backups ----------
def test_daily_backup_is_a_working_copy(tmp_path):
    s = Store(tmp_path / "jobhunt.db")
    s.tracker_put("j1", {"status": "applied", "title": "Backend Engineer"})
    path = s.backup(tmp_path / "backups")
    assert path.name == f"jobhunt-{date.today().isoformat()}.db"
    assert Store(path).tracker() == {"j1": {"status": "applied", "title": "Backend Engineer"}}


def test_backup_keeps_only_the_newest(tmp_path):
    s = Store(tmp_path / "jobhunt.db")
    folder = tmp_path / "backups"
    folder.mkdir()
    for day in range(1, 11):
        (folder / f"jobhunt-2026-11-{day:02d}.db").write_bytes(b"old")
    s.backup(folder, keep=7)
    left = sorted(p.name for p in folder.glob("jobhunt-*.db"))
    assert len(left) == 7 and left[-1] == f"jobhunt-{date.today().isoformat()}.db"
    assert "jobhunt-2026-11-01.db" not in left


def test_backup_made_when_app_starts(tmp_path):
    client_for(tmp_path)
    assert list((tmp_path / "backups").glob("jobhunt-*.db"))


def test_wal_mode(tmp_path):
    Store(tmp_path / "jobhunt.db")
    with sqlite3.connect(tmp_path / "jobhunt.db") as c:
        assert c.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


# ---------- hand-edited files ----------
def test_broken_config_file_is_set_aside(tmp_path):
    (tmp_path / "config.json").write_text('{"search_terms": ["python",]', encoding="utf-8")   # trailing comma
    c = client_for(tmp_path)
    assert c.get("/api/jobs").status_code == 200
    assert c.get("/api/config").json()["search_terms"][0] == "python developer"
    st = c.get("/api/status").json()
    assert any("config.json couldn't be read" in w for w in st["warnings"])
    assert list(tmp_path.glob("config.broken-*.json")) and not (tmp_path / "config.json").exists()


def test_wrong_value_in_config_falls_back(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({"keep_days": "thirty", "search_terms": ["golang"]}), encoding="utf-8")
    c = client_for(tmp_path)
    assert c.get("/api/jobs").status_code == 200
    cfg = c.get("/api/config").json()
    assert cfg["keep_days"] == 30 and cfg["search_terms"] == ["golang"]
    assert any("'keep_days'" in w for w in c.get("/api/status").json()["warnings"])


def test_broken_profile_file_falls_back_to_demo(tmp_path):
    (tmp_path / "profile.json").write_text("not json at all", encoding="utf-8")
    c = client_for(tmp_path)
    assert c.get("/api/profile").json()["basics"]["full_name"] == "Aarav Demo"
    assert any("profile.json" in w for w in c.get("/api/status").json()["warnings"])


def test_config_saved_atomically(tmp_path):
    c = client_for(tmp_path)
    c.put("/api/config", json={"search_terms": ["rust developer"]})
    assert json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))["search_terms"] == ["rust developer"]
    assert not (tmp_path / "config.tmp").exists()


# ---------- first run ----------
def test_status_flags_the_demo_profile(tmp_path):
    c = client_for(tmp_path)
    st = c.get("/api/status").json()
    assert st["demo_profile"] is True and st["warnings"] == [] and st["version"]
    mine = {**DEMO_PROFILE, "basics": {**DEMO_PROFILE["basics"], "email": "me@example.org"}}
    c.put("/api/profile", json=mine)
    assert c.get("/api/status").json()["demo_profile"] is False


# ---------- bad input ----------
@pytest.mark.parametrize("bad", [
    {"search_terms": "python"},                 # a string, not a list
    {"search_terms": ["python", ""]},
    {"keep_days": 0}, {"keep_days": 1000}, {"keep_days": "30"}, {"results_per_search": True},
    {"include_remote": "yes"},
    {"sites": ["indeed"]},
    {"companies": "lever:cred:CRED"},
    {"companies": ["lever:cred:CRED"]},
])
def test_bad_settings_refused(tmp_path, bad):
    c = client_for(tmp_path)
    assert c.put("/api/config", json=bad).status_code == 400
    assert c.get("/api/config").json()["keep_days"] == 30          # nothing was saved


@pytest.mark.parametrize("bad", [
    {**DEMO_PROFILE, "basics": "Aarav"},
    {**DEMO_PROFILE, "projects": {"name": "x"}},
    {**DEMO_PROFILE, "preferences": []},
    {**DEMO_PROFILE, "education": "B.Tech"},
])
def test_bad_profile_shapes_refused(tmp_path, bad):
    c = client_for(tmp_path)
    assert c.put("/api/profile", json=bad).status_code == 400
    assert c.get("/api/profile").json()["basics"]["full_name"] == "Aarav Demo"


def test_saved_profile_survives_restart(tmp_path):
    c = client_for(tmp_path)
    mine = {**DEMO_PROFILE, "basics": {**DEMO_PROFILE["basics"], "full_name": "Kept Person"}}
    c.put("/api/profile", json=mine)
    c.put("/api/tracker/j1", json={"status": "applied", "title": "X"})
    again = client_for(tmp_path)          # a new app on the same folder, like restarting start.bat
    assert again.get("/api/profile").json()["basics"]["full_name"] == "Kept Person"
    assert again.get("/api/tracker").json()["j1"]["status"] == "applied"


def test_unicode_survives(tmp_path):
    c = client_for(tmp_path)
    c.put("/api/tracker/j1", json={"status": "applied", "title": "Développeur — AI 🚀", "company": "ಕನ್ನಡ Labs",
                                   "notes": "₹8 LPA"})
    rec = c.get("/api/tracker").json()["j1"]
    assert rec["title"] == "Développeur — AI 🚀" and rec["company"] == "ಕನ್ನಡ Labs"
    assert "₹8 LPA" in c.get("/api/tracker.csv").text


def test_saving_while_a_fetch_writes(tmp_path):
    """A big fetch and clicks in the page at the same moment: no 'database is locked', nothing lost."""
    import threading

    s = Store(tmp_path / "jobhunt.db")
    errors = []

    def fetch():
        try:
            s.save_jobs({"id": f"j{i}", "title": f"Engineer {i}", "company": "Acme", "source": "x"} for i in range(3000))
        except Exception as e:  # pragma: no cover - only on failure
            errors.append(e)

    def clicks(n):
        try:
            for i in range(200):
                s.tracker_put(f"t{n}-{i}", {"status": "applied"})
                s.jobs(30)
        except Exception as e:  # pragma: no cover
            errors.append(e)

    threads = [threading.Thread(target=fetch)] + [threading.Thread(target=clicks, args=(n,)) for n in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert len(s.tracker()) == 600 and len(s.jobs(30)) == 3000
