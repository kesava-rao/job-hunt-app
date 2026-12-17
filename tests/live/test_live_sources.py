"""Call the real sources and check each still answers in the shape the parsers expect.

Job sites change their APIs and pages without notice. These run weekly on GitHub Actions (live.yml), so a broken
source shows up as a failed run (and an email) instead of jobs quietly going missing.
Run locally: pytest -m live
"""
import pytest

from jobhunt.sources import boards, feeds

pytestmark = pytest.mark.live


@pytest.mark.parametrize("fn,slug,name,url", [
    (feeds.greenhouse, "groww", "Groww", "https://boards-api.greenhouse.io/v1/boards/groww/jobs"),
    (feeds.lever, "cred", "CRED", "https://api.lever.co/v0/postings/cred?mode=json"),
    (feeds.ashby, "sarvam", "Sarvam AI", "https://api.ashbyhq.com/posting-api/job-board/sarvam"),
])
def test_careers_feeds(fn, slug, name, url):
    raw = feeds.get_json(url)
    postings = raw if isinstance(raw, list) else raw.get("jobs")
    assert isinstance(postings, list) and postings, f"{name}: no postings, or the response shape changed"
    jobs = [j for j in fn(slug, name) if j]          # the parser runs on real data without errors
    assert all(j["url"].startswith("https://") and j["title"] for j in jobs)


@pytest.mark.parametrize("fn", [feeds.remotive, feeds.remoteok, feeds.himalayas, feeds.jobicy])
def test_remote_boards(fn, monkeypatch):
    monkeypatch.setattr(feeds, "PAUSE", 0)
    seen = []
    real = feeds.get_json

    def spy(url, timeout=25):
        d = real(url, timeout)
        seen.append(d)
        return d

    monkeypatch.setattr(feeds, "get_json", spy)
    jobs = [j for j in fn(["python developer"]) if j]
    assert seen, "no request was made"
    raw = seen[0]
    postings = raw[1:] if isinstance(raw, list) else raw.get("jobs")
    assert isinstance(postings, list) and postings, f"{fn.__name__}: empty response or shape changed"
    assert all(j["remote"] for j in jobs)


def test_hacker_news_who_is_hiring():
    jobs = [j for j in feeds.hn_hiring() if j]
    assert jobs, "no postings parsed from the latest thread"
    assert all(len(j["title"]) < 150 for j in jobs), "titles look like whole paragraphs: line splitting broke"


def test_indeed_through_jobspy():
    cfg = {"search_terms": ["python developer"], "locations": ["Bengaluru"], "include_remote": False,
           "sites": {"jobspy": ["indeed"]}, "results_per_search": 10}
    log = []
    jobs = list(boards.run(cfg, ["jobspy"], 24 * 7, log.append, pause=0))
    assert jobs, f"Indeed returned nothing: {log}"
