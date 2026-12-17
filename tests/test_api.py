import csv
import io
import json
import threading
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from jobhunt.app import create_app
from jobhunt.demo_profile import DEMO_PROFILE

JOB = {"id": "abc123", "title": "Python Backend Engineer", "company": "Acme", "location": "Hyderabad", "area": "Hyderabad",
       "remote": False, "url": "https://acme.example/1", "source": "Company boards", "posted": "2026-12-10",
       "description": "FastAPI, PostgreSQL and Redis. Freshers welcome.", "snippet": "FastAPI..."}


def fake_runners(jobs=(), gate=None):
    def feeds_run(cfg, sources, hours, log):
        log(f"feeds {sources}")
        if gate:
            gate.wait(5)
        yield from jobs

    def boards_run(cfg, sources, hours, log):
        log(f"boards {sources}")
        yield from ()

    return {"feeds": feeds_run, "boards": boards_run}


@pytest.fixture
def make_client(tmp_path):
    def make(runners=None, profile_file=None):
        data = tmp_path / "data"
        if profile_file:
            data.mkdir(exist_ok=True)
            (data / "profile.json").write_text(json.dumps(profile_file), encoding="utf-8")
        app = create_app(data, runners=runners or fake_runners([JOB]))
        return TestClient(app, base_url="http://127.0.0.1")
    return make


@pytest.fixture
def client(make_client):
    c = make_client()
    with c.app.state.store.conn() as conn:
        c.app.state.store.upsert_job(conn, dict(JOB))
    return c


# ---------- security ----------
def test_foreign_host_refused(client):
    assert client.get("/api/profile", headers={"host": "evil.example"}).status_code == 403


def test_cross_site_write_refused(client):
    r = client.put("/api/tracker/abc123", json={"status": "applied"}, headers={"origin": "https://evil.example"})
    assert r.status_code == 403
    r = client.post("/api/refresh", json={}, headers={"sec-fetch-site": "cross-site"})
    assert r.status_code == 403
    assert client.get("/api/tracker").json() == {}


def test_same_origin_write_allowed(client):
    r = client.put("/api/tracker/abc123", json={"status": "applied"}, headers={"origin": "http://127.0.0.1:8000"})
    assert r.status_code == 200


# ---------- jobs ----------
def test_job_list_is_scored_and_light(client):
    [j] = client.get("/api/jobs").json()["jobs"]
    assert j["match"] > 50 and "FastAPI" in j["matched"] and "description" not in j


def test_kit_has_breakdown_and_feeds_autofill(client):
    k = client.get("/api/jobs/abc123/kit").json()
    assert set(k["breakdown"]) == {"skills", "role", "fresher", "location", "experience", "level", "senior"}
    assert sum(k["breakdown"].values()) == pytest.approx(k["match"], abs=2)
    auto = client.get("/api/autofill").json()
    assert auto["cover_for"] == "Python Backend Engineer at Acme" and auto["cover_letter"].startswith("Hi Acme team")
    assert auto["email"] == DEMO_PROFILE["basics"]["email"] and auto["phone_national"] == "9000000000"


def test_unknown_job_404(client):
    assert client.get("/api/jobs/nope/kit").status_code == 404


def test_manual_application_gets_a_kit(client):
    client.put("/api/tracker/manual-1", json={"status": "applied", "title": "ML Intern", "company": "Beta",
                                              "notes": "PyTorch and LLMs"})
    k = client.get("/api/jobs/manual-1/kit").json()
    assert k["job"]["company"] == "Beta" and "LLMs" in k["matched"]


# ---------- profile ----------
def test_demo_profile_until_one_is_saved(client):
    assert client.get("/api/profile").json()["basics"]["full_name"] == "Aarav Demo"
    p = {**DEMO_PROFILE, "basics": {**DEMO_PROFILE["basics"], "full_name": "Someone Else"}}
    assert client.put("/api/profile", json=p).status_code == 200
    assert client.get("/api/profile").json()["basics"]["full_name"] == "Someone Else"
    assert client.post("/api/profile/reset").json()["basics"]["full_name"] == "Aarav Demo"


def test_local_profile_file_is_the_starting_point(make_client):
    mine = {**DEMO_PROFILE, "basics": {**DEMO_PROFILE["basics"], "full_name": "Local Person"}}
    c = make_client(profile_file=mine)
    assert c.get("/api/profile").json()["basics"]["full_name"] == "Local Person"


@pytest.mark.parametrize("bad", [{"basics": {}}, {**DEMO_PROFILE, "skills": [{"level": "strong"}]}])
def test_bad_profile_refused(client, bad):
    assert client.put("/api/profile", json=bad).status_code == 400


# ---------- tracker ----------
def test_tracker_status_checked(client):
    assert client.put("/api/tracker/abc123", json={"status": "hired!!"}).status_code == 400
    assert client.put("/api/tracker/" + "x" * 65, json={"status": "applied"}).status_code == 400


def test_csv_export_skips_skipped_and_defuses_formulas(client):
    client.put("/api/tracker/a", json={"status": "applied", "title": "=HYPERLINK(\"http://evil\")", "company": "Acme"})
    client.put("/api/tracker/b", json={"status": "skipped", "title": "Not this", "company": "X"})
    rows = list(csv.DictReader(io.StringIO(client.get("/api/tracker.csv").text)))
    assert len(rows) == 1 and rows[0]["title"].startswith("'=")


# ---------- settings ----------
def test_config_validation(client):
    assert client.put("/api/config", json={"search_terms": []}).status_code == 400
    bad = {"companies": [{"ats": "workday", "slug": "x", "name": "X"}]}
    assert client.put("/api/config", json=bad).status_code == 400
    evil = {"companies": [{"ats": "lever", "slug": "../../etc", "name": "X"}]}
    assert client.put("/api/config", json=evil).status_code == 400
    ok = client.put("/api/config", json={"search_terms": ["golang developer"], "unknown_key": 1}).json()
    assert ok["search_terms"] == ["golang developer"] and "unknown_key" not in ok
    assert client.get("/api/config").json()["search_terms"] == ["golang developer"]


def test_links_follow_preferences(client):
    sites = {s["site"]: s for s in client.get("/api/links").json()}
    assert len(sites) == 13
    assert sites["Naukri"]["searches"][0]["url"] == "https://www.naukri.com/backend-engineer-jobs-in-hyderabad?experience=0"
    assert sites["LinkedIn"]["searches"][-1]["label"].endswith("Remote")


# ---------- fetching ----------
def test_refresh_saves_jobs_and_blocks_a_second_run(make_client):
    gate = threading.Event()
    new = {**JOB, "id": "new1", "title": "AI Engineer"}
    c = make_client(runners=fake_runners([new], gate=gate))
    assert c.post("/api/refresh", json={"sources": ["companies", "jobspy", "nonsense"]}).status_code == 200
    assert c.post("/api/refresh", json={}).status_code == 409
    gate.set()
    c.app.state.fetch_thread.join(5)
    st = c.get("/api/refresh").json()
    assert not st["running"] and st["added"] == 1 and st["seen"] == 1
    assert "feeds ['companies']" in st["log"] and "boards ['jobspy']" in st["log"]
    assert [j["id"] for j in c.get("/api/jobs").json()["jobs"]] == ["new1"]


def test_refresh_needs_a_source(client):
    assert client.post("/api/refresh", json={"sources": ["nope"]}).status_code == 400


def test_failing_fetch_is_reported_not_crashed(make_client):
    def boom(cfg, sources, hours, log):
        raise RuntimeError("disk full")
        yield  # pragma: no cover

    c = make_client(runners={"feeds": boom, "boards": boom})
    c.post("/api/refresh", json={"sources": ["hn"]})
    c.app.state.fetch_thread.join(5)
    st = c.get("/api/refresh").json()
    assert not st["running"] and st["log"][-1] == "Failed: disk full"


# ---------- Claude tailoring (fake client, no API calls) ----------
class FakeClaude:
    def __init__(self, text="COVER NOTE\nHello", stop="end_turn"):
        self.sent = None
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))
        self.text, self.stop = text, stop

    def _create(self, **kw):
        self.sent = kw
        return SimpleNamespace(stop_reason=self.stop, content=[SimpleNamespace(type="text", text=self.text)])


def test_tailor_saves_note_and_uses_profile_only(client):
    fake = FakeClaude()
    client.app.state.claude = fake
    r = client.post("/api/jobs/abc123/tailor", json={"questions": "Why us?"})
    assert r.json()["text"] == "COVER NOTE\nHello"
    prompt = fake.sent["messages"][0]["content"]
    assert "<profile>" in prompt and "<questions>\nWhy us?" in prompt and "never invent" in fake.sent["system"]
    assert client.get("/api/autofill").json()["cover_letter"] == "COVER NOTE\nHello"
    assert client.get("/api/jobs/abc123/kit").json()["tailored"]["text"] == "COVER NOTE\nHello"


def test_tailor_refusal_is_a_clear_error(client):
    client.app.state.claude = FakeClaude(stop="refusal")
    r = client.post("/api/jobs/abc123/tailor", json={})
    assert r.status_code == 422 and "declined" in r.json()["detail"]


def test_page_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "<html" in r.text.lower()


def test_missing_scraper_is_hidden_and_ignored(make_client, monkeypatch):
    from jobhunt.sources import boards
    monkeypatch.setitem(boards.MODULES, "jobscraper", "no_such_package_xyz")
    c = make_client()
    labels = c.get("/api/config").json()["source_labels"]
    assert "jobscraper" not in labels and "jobspy" in labels
    assert c.post("/api/refresh", json={"sources": ["jobscraper"]}).status_code == 400
