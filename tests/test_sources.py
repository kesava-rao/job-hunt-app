"""Source parsers, run against small sample responses shaped like each API's real output (no network)."""
from datetime import datetime, timedelta, timezone

import pytest

from jobhunt.sources import boards, feeds

TODAY = datetime.now(timezone.utc).date().isoformat()
OLD = (datetime.now(timezone.utc) - timedelta(days=40)).date().isoformat()

RESPONSES = {
    "boards-api.greenhouse.io": {"jobs": [
        {"title": "Software Engineer I", "location": {"name": "Bengaluru, India"}, "absolute_url": "https://gh.example/1",
         "first_published": "2026-12-01T00:00:00Z", "content": "&lt;p&gt;Python, Go&lt;/p&gt;"},
        {"title": "Senior Software Engineer", "location": {"name": "Bengaluru, India"}, "absolute_url": "https://gh.example/2"},
        {"title": "Legal Counsel", "location": {"name": "Bengaluru, India"}, "absolute_url": "https://gh.example/3"},
        {"title": "Software Engineer", "location": {"name": "Dublin, Ireland"}, "absolute_url": "https://gh.example/4"},
    ]},
    "api.lever.co": [
        {"text": "Backend Developer", "hostedUrl": "https://lever.example/1", "createdAt": 1765497600000,
         "workplaceType": "onsite", "categories": {"location": "Hyderabad", "allLocations": ["Hyderabad", "Pune"]},
         "descriptionPlain": "Build APIs.", "lists": [{"text": "Requirements", "content": "<li>FastAPI</li>"}]},
    ],
    "api.ashbyhq.com": {"jobs": [
        {"title": "AI Engineer", "location": "Remote", "isRemote": True, "secondaryLocations": [{"location": "India"}],
         "jobUrl": "https://ashby.example/1", "publishedAt": "2026-12-05T10:00:00Z", "descriptionPlain": "LLMs, RAG"},
    ]},
    "remotive.com": {"jobs": [
        {"id": 1, "title": "Python Developer", "company_name": "R1", "candidate_required_location": "Worldwide",
         "url": "https://remotive.example/1", "publication_date": TODAY, "description": "Django"},
        {"id": 2, "title": "Python Developer", "company_name": "R2", "candidate_required_location": "USA only",
         "url": "https://remotive.example/2", "publication_date": TODAY},
        {"id": 3, "title": "Backend Engineer", "company_name": "R3", "candidate_required_location": "Anywhere",
         "url": "https://remotive.example/3", "publication_date": OLD},
    ]},
    "remoteok.com": [
        {"legal": "notice"},
        {"position": "Python Engineer", "company": "OK1", "location": "Worldwide", "tags": ["python"],
         "url": "https://remoteok.example/1", "date": TODAY, "salary_min": 40000, "salary_max": 60000},
        {"position": "Designer", "company": "OK2", "tags": ["figma"], "url": "https://remoteok.example/2", "date": TODAY},
    ],
    "himalayas.app": {"jobs": [
        {"guid": "a", "title": "ML Engineer", "companyName": "H1", "locationRestrictions": ["India"],
         "applicationLink": "https://him.example/1", "pubDate": datetime.now(timezone.utc).timestamp()},
        {"guid": "b", "title": "ML Engineer", "companyName": "H2", "locationRestrictions": ["Brazil"],
         "applicationLink": "https://him.example/2"},
    ]},
    "jobicy.com": {"jobs": [
        {"id": 7, "jobTitle": "Software Developer", "companyName": "J1", "jobGeo": "APAC", "url": "https://jobicy.example/7",
         "pubDate": TODAY},
        {"id": 8, "jobTitle": "Software Developer", "companyName": "J2", "jobGeo": "USA", "url": "https://jobicy.example/8"},
    ]},
    "search_by_date": {"hits": [{"title": "Ask HN: Who is hiring? (December 2026)", "objectID": "999"}]},
    "story_999": {"hits": [
        {"objectID": "1", "parent_id": 999, "created_at": TODAY + "T00:00:00Z",
         "comment_text": "Acme | Backend Engineer | Bengaluru, India | Full-time<p>Python and Postgres"},
        {"objectID": "2", "parent_id": 999, "created_at": TODAY + "T00:00:00Z",
         "comment_text": "Globex | Python Developer | REMOTE<p>We hire anywhere in the world."},
        {"objectID": "3", "parent_id": 999, "comment_text": "Initech | Engineer | REMOTE (US only)<p>US citizens."},
        {"objectID": "4", "parent_id": 1, "comment_text": "Acme | reply | India"},          # a reply, not a posting
        {"objectID": "5", "parent_id": 999, "comment_text": "Just a comment about India hiring"},
        {"objectID": "6", "parent_id": 999, "comment_text": "Hooli | Commission-only Closer | REMOTE (worldwide)<p>Sales."},
        {"objectID": "7", "parent_id": 999, "comment_text": "Lucia | lucia.example | Remote (Worldwide)<p>We build things."},
    ]},
}


@pytest.fixture
def fake_net(monkeypatch):
    calls = []

    def get_json(url, timeout=25):
        calls.append(url)
        for key, body in RESPONSES.items():
            if key in url:
                return body
        raise AssertionError(f"unexpected URL {url}")

    monkeypatch.setattr(feeds, "get_json", get_json)
    monkeypatch.setattr(feeds, "PAUSE", 0)
    return calls


def ok(jobs):
    return [j for j in jobs if j]


def test_greenhouse_keeps_only_entry_tech_india(fake_net):
    jobs = ok(feeds.greenhouse("acme", "Acme"))
    assert [j["title"] for j in jobs] == ["Software Engineer I"]
    assert jobs[0]["description"] == "Python, Go" and jobs[0]["company"] == "Acme"


def test_lever_joins_lists_and_dates(fake_net):
    [j] = ok(feeds.lever("acme", "Acme"))
    assert j["location"] == "Hyderabad, Pune" and j["area"] == "Hyderabad"
    assert "Requirements: FastAPI" in j["description"]
    assert j["posted"] == "2025-12-12"


def test_ashby_remote_with_india(fake_net):
    [j] = ok(feeds.ashby("acme", "Acme"))
    assert j["remote"] and j["posted"] == "2026-12-05"


def test_remote_boards_respect_location_restrictions(fake_net):
    assert [j["company"] for j in ok(feeds.remotive(["python developer"]))] == ["R1", "R3"]
    ok_jobs = ok(feeds.remoteok(["python developer"]))
    assert [j["company"] for j in ok_jobs] == ["OK1"] and ok_jobs[0]["salary_min"] == "40000"
    assert [j["company"] for j in ok(feeds.himalayas(["ml"]))] == ["H1"]
    assert [j["company"] for j in ok(feeds.jobicy(["software"]))] == ["J1"]


def test_hn_top_level_india_or_worldwide_only(fake_net):
    jobs = ok(feeds.hn_hiring())
    assert {j["company"]: j["title"] for j in jobs} == {"Acme": "Backend Engineer", "Globex": "Python Developer"}
    globex = next(j for j in jobs if j["company"] == "Globex")
    assert globex["remote"] and "worldwide" in globex["location"]
    assert globex["url"] == "https://news.ycombinator.com/item?id=2"


def test_run_applies_cutoff_to_remote_boards_only(fake_net):
    cfg = {"search_terms": ["python developer"], "companies": [{"ats": "greenhouse", "slug": "acme", "name": "Acme"}]}
    jobs = list(feeds.run(cfg, ["companies", "remote_boards"], 72, lambda m: None))
    companies = {j["company"] for j in jobs}
    assert "R3" not in companies          # 40 days old
    assert "Acme" in companies            # careers feeds have no cutoff (Dec 1 posting kept)


def test_run_survives_a_failing_feed(fake_net, monkeypatch):
    def broken(slug, name):
        raise TimeoutError("feed down")
        yield  # pragma: no cover

    monkeypatch.setitem(feeds.ATS, "lever", broken)
    logs = []
    cfg = {"search_terms": ["x"], "companies": [{"ats": "lever", "slug": "down", "name": "Down"},
                                                  {"ats": "greenhouse", "slug": "acme", "name": "Acme"}]}
    jobs = list(feeds.run(cfg, ["companies"], 72, logs.append))
    assert [j["company"] for j in jobs] == ["Acme"]
    assert any("Down: skipped (feed down)" in m for m in logs)


# ---------- job boards (JobSpy / python-job-scraper) ----------
class FakeFrame:
    def __init__(self, rows):
        self.rows = rows

    def to_dict(self, orient):
        return self.rows


ROW = {"title": "Python Developer", "company": "Board Co", "location": "Hyderabad, TS, IN", "job_url": "https://in.indeed.com/1",
       "job_url_direct": float("nan"), "site": "indeed", "date_posted": "2026-12-10", "description": float("nan"),
       "min_amount": float("nan"), "max_amount": float("nan"), "interval": None, "currency": None,
       "is_remote": False, "experience_range": None}


def test_board_row_with_nan_values():
    j = boards.normalise(ROW, "JobSpy", "Hyderabad")
    assert j["url"] == "https://in.indeed.com/1" and j["description"] == "" and j["salary_min"] is None
    assert j["area"] == "Hyderabad"


def test_board_row_prefers_direct_https_link():
    j = boards.normalise({**ROW, "job_url_direct": "https://company.example/apply"}, "JobSpy", "Hyderabad")
    assert j["url"] == "https://company.example/apply"


def test_board_run_continues_after_a_blocked_search(monkeypatch):
    calls = []

    def fake(sites, term, loc, remote, hours, n):
        calls.append((term, loc, remote))
        if loc == "Bengaluru":
            raise RuntimeError("429 Too Many Requests")
        return FakeFrame([{**ROW, "title": f"Python Developer {chr(64 + len(calls))}"}])

    monkeypatch.setitem(boards.RUNNERS, "jobspy", fake)
    cfg = {"search_terms": ["python"], "locations": ["Hyderabad", "Bengaluru"], "include_remote": True,
           "sites": {"jobspy": ["indeed"]}, "results_per_search": 5}
    logs = []
    jobs = list(boards.run(cfg, ["jobspy"], 72, logs.append, pause=0))
    assert calls == [("python", "Hyderabad", False), ("python", "Bengaluru", False), ("python", "India", True)]
    assert len(jobs) == 2 and jobs[1]["area"] == "Remote" and jobs[1]["remote"]
    assert any("429" in m for m in logs)


def test_board_run_skips_a_scraper_that_is_not_installed(monkeypatch):
    # python-job-scraper is only published for Python 3.13+, so on 3.11/3.12 it is simply absent.
    monkeypatch.setitem(boards.MODULES, "jobscraper", "no_such_package_xyz")
    monkeypatch.setitem(boards.RUNNERS, "jobscraper", lambda *a: pytest.fail("must not be called"))
    cfg = {"search_terms": ["python"], "locations": ["Hyderabad"], "include_remote": False,
           "sites": {"jobscraper": ["indeed"]}, "results_per_search": 5}
    logs = []
    assert list(boards.run(cfg, ["jobscraper"], 72, logs.append, pause=0)) == []
    assert any("not installed" in m for m in logs)
