"""Sources with public JSON feeds, so no scraping is needed:
company careers boards (Greenhouse, Lever, Ashby), remote boards (Remotive, RemoteOK, Himalayas, Jobicy)
and Hacker News "Who is hiring?".
"""
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from ..filters import INDIA, OPEN_REMOTE, TECH
from ..jobs import make_job, strip_html

USER_AGENT = {"User-Agent": "job-hunt-local/1.0 (personal job search)"}
PAUSE = 1.0


def get_json(url, timeout=25):
    """The only function in this module that touches the network (tests replace it)."""
    req = urllib.request.Request(url, headers=USER_AGENT)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _epoch_ms_to_date(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).date().isoformat() if ms else None


# ---------- company careers boards ----------
def greenhouse(slug, name):
    d = get_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")
    for j in d.get("jobs", []):
        loc = (j.get("location") or {}).get("name", "")
        yield make_job(title=j.get("title"), company=name, location=loc, remote="remote" in loc.lower(),
                       url=j.get("absolute_url"), posted=j.get("first_published") or j.get("updated_at"),
                       description=j.get("content"), site=f"{name} careers", source="Company boards", require_tech=True)


def lever(slug, name):
    d = get_json(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    for j in d if isinstance(d, list) else []:
        cat = j.get("categories") or {}
        loc = ", ".join(x for x in (cat.get("allLocations") or [cat.get("location") or ""]) if x)
        desc = (j.get("descriptionPlain") or "") + "\n" + "\n".join(
            f"{x.get('text', '')}: {strip_html(x.get('content', ''))}" for x in j.get("lists", []))
        yield make_job(title=j.get("text"), company=name, location=loc,
                       remote=j.get("workplaceType") == "remote" or "remote" in loc.lower(), url=j.get("hostedUrl"),
                       posted=_epoch_ms_to_date(j.get("createdAt")), description=desc, site=f"{name} careers",
                       source="Company boards", require_tech=True)


def ashby(slug, name):
    d = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true")
    for j in d.get("jobs", []):
        locs = [j.get("location") or ""] + [s.get("location", "") for s in j.get("secondaryLocations") or []]
        yield make_job(title=j.get("title"), company=name, location=", ".join(x for x in locs if x),
                       remote=j.get("isRemote") or j.get("workplaceType") == "Remote", url=j.get("jobUrl"),
                       posted=j.get("publishedAt"), description=j.get("descriptionPlain") or j.get("descriptionHtml"),
                       site=f"{name} careers", source="Company boards", require_tech=True)


ATS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby}


# ---------- remote job boards ----------
def remotive(terms):
    seen = set()
    for t in terms:
        d = get_json("https://remotive.com/api/remote-jobs?category=software-dev&search=" + urllib.parse.quote(t))
        for j in d.get("jobs", []):
            if j.get("id") in seen:
                continue
            seen.add(j.get("id"))
            yield make_job(title=j.get("title"), company=j.get("company_name"),
                           location=j.get("candidate_required_location") or "Worldwide", remote=True, url=j.get("url"),
                           posted=j.get("publication_date"), description=j.get("description"), site="Remotive",
                           source="Remote boards", require_tech=True)
        time.sleep(PAUSE)


def remoteok(terms):
    d = get_json("https://remoteok.com/api")
    rx = re.compile("|".join(re.escape(t.split()[0]) for t in terms), re.I)
    for j in d[1:] if isinstance(d, list) else []:  # item 0 is a legal notice, not a job
        if not rx.search(f"{j.get('position', '')} {' '.join(j.get('tags') or [])}"):
            continue
        sal = (j.get("salary_min"), j.get("salary_max"), "yearly", "USD") if j.get("salary_min") else None
        yield make_job(title=j.get("position"), company=j.get("company"), location=j.get("location") or "Worldwide",
                       remote=True, url=j.get("url") or j.get("apply_url"), posted=j.get("date"),
                       description=j.get("description"), site="RemoteOK", source="Remote boards", salary=sal,
                       require_tech=True)


def himalayas(terms):
    seen = set()
    for t in terms:
        d = get_json("https://himalayas.app/jobs/api/search?q=" + urllib.parse.quote(t) + "&country=India&limit=50")
        for j in d.get("jobs", []):
            if j.get("guid") in seen:
                continue
            seen.add(j.get("guid"))
            restr = j.get("locationRestrictions") or []
            if restr and "India" not in restr:
                continue
            posted = (datetime.fromtimestamp(j["pubDate"], timezone.utc).date().isoformat()
                      if isinstance(j.get("pubDate"), (int, float)) else None)
            sal = ((j.get("minSalary"), j.get("maxSalary"), (j.get("salaryPeriod") or "yearly").lower(), j.get("currency"))
                   if j.get("minSalary") else None)
            yield make_job(title=j.get("title"), company=j.get("companyName"),
                           location="India (remote)" if restr else "Worldwide", remote=True,
                           url=j.get("applicationLink"), posted=posted,
                           description=j.get("description") or j.get("excerpt"), site="Himalayas",
                           source="Remote boards", salary=sal, require_tech=True)
        time.sleep(PAUSE)


def jobicy(terms):
    seen = set()
    for t in sorted({t.split()[0].lower() for t in terms}):
        d = get_json("https://jobicy.com/api/v2/remote-jobs?count=50&tag=" + urllib.parse.quote(t))
        for j in d.get("jobs", []):
            if j.get("id") in seen:
                continue
            seen.add(j.get("id"))
            geo = j.get("jobGeo") or ""
            if not re.search(r"anywhere|india|apac|asia|worldwide", geo, re.I):
                continue
            yield make_job(title=j.get("jobTitle"), company=j.get("companyName"), location=geo, remote=True,
                           url=j.get("url"), posted=j.get("pubDate"),
                           description=j.get("jobDescription") or j.get("jobExcerpt"), site="Jobicy",
                           source="Remote boards", require_tech=True)
        time.sleep(PAUSE)


# ---------- Hacker News "Who is hiring?" ----------
def hn_hiring():
    """Top-level comments on the latest monthly thread. By convention the first line is 'Company | Role | Place | ...'."""
    s = get_json("https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring"
                 "&query=%22who%20is%20hiring%22&hitsPerPage=5")
    story = next((h for h in s.get("hits", []) if "who is hiring" in h.get("title", "").lower()), None)
    if not story:
        return
    sid = story["objectID"]
    d = get_json(f"https://hn.algolia.com/api/v1/search?tags=comment,story_{sid}&hitsPerPage=1000")
    for c in d.get("hits", []):
        if str(c.get("parent_id")) != str(sid):  # replies to replies are discussion, not postings
            continue
        text = strip_html(c.get("comment_text"))
        first = text.split("\n", 1)[0][:200]
        parts = [p.strip() for p in first.split("|")]
        if len(parts) < 2:
            continue
        remote = bool(re.search(r"\bremote\b", first, re.I))
        if not (INDIA.search(text) or (remote and OPEN_REMOTE.search(text))):
            continue
        loc = " | ".join(p for p in parts if INDIA.search(p) or re.search(r"remote|onsite|hybrid", p, re.I))
        if remote and not INDIA.search(loc) and OPEN_REMOTE.search(text) and not OPEN_REMOTE.search(loc):
            loc = f"{loc or 'Remote'} (worldwide)"
        role = next((p for p in parts[1:] if TECH.search(p)), parts[1])
        yield make_job(title=role, company=parts[0], location=loc or ("Remote" if remote else ""), remote=remote,
                       url=f"https://news.ycombinator.com/item?id={c['objectID']}", posted=c.get("created_at"),
                       description=text, site="HN Who is hiring", source="HN Who is hiring",
                       require_tech=True)  # posts also hire sales, ops and "commission-only closers"


# ---------- runner ----------
def run(config, sources, hours, log):
    terms = config["search_terms"]
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).date().isoformat()
    found = 0

    def emit(gen, label, use_cutoff):
        nonlocal found
        n = 0
        try:
            for job in gen:
                if job and (not use_cutoff or not job["posted"] or job["posted"] >= cutoff):
                    n += 1
                    yield job
        except Exception as e:  # one company's feed failing must not stop the others
            log(f"    {label}: skipped ({str(e)[:100]})")
            return
        found += n
        log(f"    {label}: {n} matching")

    if "companies" in sources:
        companies = config.get("companies", [])
        log(f"Company careers boards: {len(companies)} companies")
        for c in companies:
            fn = ATS.get(c.get("ats"))
            if fn:
                name = c.get("name") or c["slug"]
                # Careers feeds have no date filter and openings stay up for months, so no cutoff here.
                yield from emit(fn(c["slug"], name), name, False)
    if "remote_boards" in sources:
        log("Remote job boards: Remotive, RemoteOK, Himalayas, Jobicy")
        for label, fn in (("Remotive", remotive), ("RemoteOK", remoteok), ("Himalayas", himalayas), ("Jobicy", jobicy)):
            yield from emit(fn(terms), label, True)
    if "hn" in sources:
        log("Hacker News: latest Who is hiring? thread")
        yield from emit(hn_hiring(), "HN Who is hiring", False)
    log(f"Feeds done. {found} matching listings found.")
