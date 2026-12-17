"""Local job board: FastAPI server, JSON API and the single-page UI.

Run:  python -m uvicorn jobhunt.app:create_app --factory --app-dir src --port 8000   (or start.bat)
Data: data/ next to this repo, or the folder in the JOBHUNT_DATA environment variable.
"""
import csv
import io
import json
import os
import re
import threading
from pathlib import Path
from urllib.parse import quote, quote_plus, urlparse

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, matcher, tailor
from .config import DEFAULT_CONFIG, SOURCES
from .demo_profile import DEMO_PROFILE
from .sources import boards, feeds
from .store import Store, now

PACKAGE = Path(__file__).parent
DEFAULT_DATA = PACKAGE.parents[1] / "data"
LOCAL_HOSTS = {"127.0.0.1", "localhost"}
TRACKER_STATUSES = {"shortlisted", "applied", "interview", "offer", "rejected", "skipped"}


def usable_sources():
    """Sources this install can run: a board scraper whose package is missing is left out."""
    return {k: v for k, v in SOURCES.items() if k not in boards.RUNNERS or boards.available(k)}


def default_runners():
    return {"boards": boards.run, "feeds": feeds.run}


def create_app(data_dir=None, runners=None):
    data_dir = Path(data_dir or os.environ.get("JOBHUNT_DATA") or DEFAULT_DATA)
    data_dir.mkdir(parents=True, exist_ok=True)
    store = Store(data_dir / "jobhunt.db")
    backups = data_dir / "backups"
    config_path, profile_path = data_dir / "config.json", data_dir / "profile.json"
    runners = runners or default_runners()
    warnings = []
    last_backup = {"path": str(store.backup(backups))}   # a fresh copy every day the app starts

    app = FastAPI(title="Job Hunt", version=__version__)
    app.state.store = store
    lock = threading.Lock()
    fetch = {"running": False, "log": [], "started": None, "finished": None, "added": 0, "seen": 0}

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        # 1. DNS rebinding: a web page can point its own domain at 127.0.0.1. The Host header still names that
        #    domain, so only answer requests addressed to this machine by name.
        host = (request.headers.get("host") or "").split(":")[0]
        if host not in LOCAL_HOSTS:
            return JSONResponse({"detail": "Forbidden host"}, status_code=403)
        # 2. Cross-site writes: any open tab can send a POST to 127.0.0.1. Browsers mark where it came from,
        #    so reject writes whose Origin isn't this app.
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin and (urlparse(origin).hostname not in LOCAL_HOSTS):
                return JSONResponse({"detail": "Cross-site request refused"}, status_code=403)
            if request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse({"detail": "Cross-site request refused"}, status_code=403)
        return await call_next(request)

    # ---------- helpers ----------
    def read_json_file(path):
        """A hand-edited file with a typo must not take the app down: set it aside, warn, and use defaults."""
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("expected a JSON object")
            return data
        except (ValueError, UnicodeDecodeError) as e:
            broken = path.with_name(f"{path.stem}.broken-{now()[:19].replace(':', '')}{path.suffix}")
            path.replace(broken)
            warnings.append(f"{path.name} couldn't be read ({e}). It was renamed to {broken.name} and defaults are used.")
            return None

    def load_config():
        cfg = {**DEFAULT_CONFIG, **(read_json_file(config_path) or {})}
        for key, default in DEFAULT_CONFIG.items():   # a valid file can still hold a wrong value
            bad = type(cfg[key]) is not type(default) or (isinstance(default, int) and not 1 <= cfg[key] <= 365)
            if bad:
                msg = f"config.json: '{key}' has an invalid value, so the default is used."
                if msg not in warnings:
                    warnings.append(msg)
                cfg[key] = default
        return cfg

    def starting_profile():
        return read_json_file(profile_path) or DEMO_PROFILE

    def load_profile():
        return store.meta_get("profile") or starting_profile()

    def find_job(jid):
        job = store.job(jid)
        if job:
            return job
        t = store.tracker_get(jid)
        if t:   # added by hand on the Add application tab
            return {"id": jid, "title": t.get("title", ""), "company": t.get("company", ""), "url": t.get("url", ""),
                    "location": t.get("location", ""), "description": t.get("notes", "")}
        raise HTTPException(404, "Job not found")

    # ---------- jobs ----------
    @app.get("/api/jobs")
    def get_jobs():
        profile = load_profile()
        jobs = store.jobs(load_config()["keep_days"])
        for j in jobs:
            j["match"], j["matched"] = matcher.score(j, profile)
            j.pop("description", None)   # keeps the list small; the apply kit sends the full text
        return {"fetched_at": store.meta_get("fetched_at"), "jobs": jobs}

    @app.get("/api/jobs/{jid}/kit")
    def job_kit(jid: str):
        job, profile = find_job(jid), load_profile()
        k = matcher.kit(job, profile)
        k["breakdown"] = {p: round(v) for p, v in matcher.breakdown(job, profile)[0].items()}
        tailored = store.meta_get(f"tailored:{jid}")
        store.meta_set("last_kit", {"job_id": jid, "company": k["job"]["company"], "role": k["job"]["title"],
                                    "cover": (tailored or {}).get("text") or k["pitch"]})
        k["tailored"] = tailored
        return k

    @app.post("/api/jobs/{jid}/tailor")
    def tailor_job(jid: str, body: dict = Body(default={})):
        job = find_job(jid)
        questions = str(body.get("questions") or "")[:4000]
        try:
            text = tailor.tailor(job, load_profile(), questions, client=getattr(app.state, "claude", None))
        except tailor.TailorError as e:
            raise HTTPException(e.status, e.message)
        rec = {"text": text, "questions": questions, "at": now()}
        store.meta_set(f"tailored:{jid}", rec)
        store.meta_set("last_kit", {"job_id": jid, "company": job.get("company"), "role": job.get("title"), "cover": text})
        return rec

    # ---------- status ----------
    @app.get("/api/status")
    def status():
        p = load_profile()
        return {"version": __version__, "warnings": warnings, "last_backup": last_backup["path"],
                "demo_profile": p.get("basics", {}).get("email") == DEMO_PROFILE["basics"]["email"]}

    # ---------- profile ----------
    @app.get("/api/profile")
    def get_profile():
        return load_profile()

    @app.put("/api/profile")
    def put_profile(p: dict = Body(...)):
        for key, kind in (("basics", dict), ("skills", list), ("projects", list), ("preferences", dict)):
            if not isinstance(p.get(key), kind):
                raise HTTPException(400, f"Profile is missing '{key}'.")
        for key in ("education", "experience", "answers"):
            if not isinstance(p.get(key, []), list):
                raise HTTPException(400, f"'{key}' must be a list.")
        if not isinstance(p["skills"], list) or any(not isinstance(s, dict) or not s.get("name") for s in p["skills"]):
            raise HTTPException(400, "Each skill needs a name.")
        store.meta_set("profile", p)
        return {"ok": True}

    @app.post("/api/profile/reset")
    def reset_profile():
        p = starting_profile()
        store.meta_set("profile", p)
        return p

    @app.get("/api/autofill")
    def autofill():
        """Flat field map for the browser extension."""
        p = load_profile()
        b, prefs = p.get("basics", {}), p.get("preferences", {})
        edu = (p.get("education") or [{}])[0]
        exp = (p.get("experience") or [{}])[0]
        last = store.meta_get("last_kit") or {}
        phone = b.get("phone", "")
        return {
            "first_name": b.get("first_name", ""), "last_name": b.get("last_name", ""), "full_name": b.get("full_name", ""),
            "email": b.get("email", ""), "phone": phone,
            "phone_national": re.sub(r"^\+?91\s*", "", phone).replace(" ", ""),
            "city": b.get("city", ""), "state": b.get("state", ""), "country": b.get("country", ""),
            "location": ", ".join(x for x in (b.get("city"), b.get("state"), b.get("country")) if x),
            "linkedin": b.get("linkedin", ""), "github": b.get("github", ""),
            "portfolio": b.get("portfolio") or b.get("github", ""),
            "headline": b.get("headline", ""), "summary": b.get("summary", ""),
            "school": edu.get("school", ""), "degree": edu.get("degree", ""), "field": edu.get("field", ""),
            "grad_year": edu.get("end", ""), "start_year": edu.get("start", ""), "cgpa": edu.get("cgpa", ""),
            "current_company": exp.get("company", ""), "current_title": exp.get("title", ""),
            "total_experience": prefs.get("total_experience_years", "0"), "current_ctc": prefs.get("current_ctc", ""),
            "expected_ctc": prefs.get("expected_ctc", ""), "notice_period": prefs.get("notice_period", ""),
            "relocate": prefs.get("willing_to_relocate", ""), "work_auth": prefs.get("work_authorization", ""),
            "skills_csv": ", ".join(s["name"] for s in p.get("skills", []) if s.get("level") != "familiar"),
            "cover_letter": last.get("cover", ""),
            "cover_for": f"{last.get('role', '')} at {last.get('company', '')}" if last else "",
        }

    # ---------- sites that need a login: ready-made searches ----------
    @app.get("/api/links")
    def links():
        prefs = load_profile().get("preferences", {})
        roles = prefs.get("roles", [])[:5] or ["Python Developer"]
        cities = prefs.get("cities", [])[:4] or ["Bengaluru"]
        wellfound_city = {"Bengaluru": "bangalore", "Gurugram": "gurgaon"}

        def slug(s):
            return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

        def via_google(domain, q, loc):
            return "https://www.google.com/search?q=" + quote_plus(f"site:{domain} {q} {loc} jobs")

        sites = [
            ("LinkedIn", "Entry level, past week", lambda q, l: f"https://www.linkedin.com/jobs/search/?keywords={quote(q)}&location={quote(l + ', India')}&f_E=1%2C2&f_TPR=r604800"),
            ("Naukri", "0 years experience", lambda q, l: f"https://www.naukri.com/{slug(q)}-jobs-in-{slug(l)}?experience=0"),
            ("Indeed", "Past 7 days", lambda q, l: f"https://in.indeed.com/jobs?q={quote_plus(q)}&l={quote_plus(l)}&fromage=7"),
            ("Glassdoor", "", lambda q, l: f"https://www.glassdoor.co.in/Job/jobs.htm?sc.keyword={quote_plus(q)}&locKeyword={quote_plus(l)}"),
            ("Google Jobs", "Collects many boards", lambda q, l: "https://www.google.com/search?ibp=htl;jobs&q=" + quote_plus(f"{q} jobs in {l}")),
            ("Wellfound", "Startups; sign in to apply", lambda q, l: f"https://wellfound.com/role/l/{slug(q)}/{wellfound_city.get(l, slug(l))}"),
            ("Foundit", "", lambda q, l: f"https://www.foundit.in/srp/results?query={quote_plus(q)}&locations={quote_plus(l)}&experienceRanges=0~1"),
            ("Cutshort", "Startups (via Google)", lambda q, l: via_google("cutshort.io", q, l)),
            ("Instahyre", "Startups (via Google)", lambda q, l: via_google("instahyre.com", q, l)),
            ("Internshala", "Fresher jobs (via Google)", lambda q, l: via_google("internshala.com", q + " fresher", l)),
            ("Hirist", "Tech jobs (via Google)", lambda q, l: via_google("hirist.tech", q, l)),
            ("Unstop", "Hiring challenges", lambda q, l: f"https://unstop.com/jobs?searchTerm={quote_plus(q)}"),
            ("YC Work at a Startup", "YC startups; sign in", lambda q, l: "https://www.workatastartup.com/jobs"),
        ]
        out = []
        for name, note, fn in sites:
            searches = [{"label": f"{r} · {c}", "url": fn(r, c)} for r in roles[:3] for c in cities[:2]]
            if prefs.get("remote"):
                searches.append({"label": f"{roles[0]} · Remote", "url": fn(roles[0], "Remote")})
            out.append({"site": name, "note": note, "searches": searches})
        return out

    # ---------- application tracker ----------
    @app.get("/api/tracker")
    def get_tracker():
        return store.tracker()

    @app.put("/api/tracker/{jid}")
    def put_tracker(jid: str, rec: dict = Body(...)):
        if len(jid) > 64:
            raise HTTPException(400, "id too long")
        if rec.get("status") and rec["status"] not in TRACKER_STATUSES:
            raise HTTPException(400, f"Unknown status '{rec['status']}'.")
        if len(json.dumps(rec)) > 20_000:
            raise HTTPException(400, "Record too large.")
        store.tracker_put(jid, rec)
        return {"ok": True}

    @app.delete("/api/tracker/{jid}")
    def delete_tracker(jid: str):
        store.tracker_delete(jid)
        return {"ok": True}

    @app.get("/api/tracker.csv")
    def export_csv():
        cols = ["status", "title", "company", "location", "url", "site", "appliedOn", "followUp", "salary", "notes"]
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(cols)
        for rec in store.tracker().values():
            if rec.get("status") != "skipped":
                # A cell starting with = + - @ runs as a formula in Excel; prefix it so it shows as text.
                w.writerow(["'" + v if v[:1] in ("=", "+", "-", "@") else v for v in (str(rec.get(k, "")) for k in cols)])
        return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                                 headers={"Content-Disposition": "attachment; filename=applications.csv"})

    # ---------- search settings ----------
    @app.get("/api/config")
    def get_config():
        return {**load_config(), "source_labels": usable_sources()}

    @app.put("/api/config")
    def put_config(cfg: dict = Body(...)):
        merged = {**load_config(), **{k: v for k, v in cfg.items() if k in DEFAULT_CONFIG}}
        if not merged["search_terms"] or not (merged["locations"] or merged["include_remote"]):
            raise HTTPException(400, "Add at least one search term and one location.")
        for key in ("search_terms", "locations"):
            if not isinstance(merged[key], list) or not all(isinstance(x, str) and x.strip() for x in merged[key]):
                raise HTTPException(400, f"'{key}' must be a list of words.")
        for key, lo, hi in (("results_per_search", 1, 100), ("keep_days", 1, 365)):
            if not isinstance(merged[key], int) or isinstance(merged[key], bool) or not lo <= merged[key] <= hi:
                raise HTTPException(400, f"'{key}' must be a whole number from {lo} to {hi}.")
        if not isinstance(merged["include_remote"], bool):
            raise HTTPException(400, "'include_remote' must be true or false.")
        if not isinstance(merged["sites"], dict) or not all(isinstance(v, list) for v in merged["sites"].values()):
            raise HTTPException(400, "'sites' must map each scraper to a list of sites.")
        if not isinstance(merged["companies"], list):
            raise HTTPException(400, "'companies' must be a list.")
        for co in merged["companies"]:
            if not isinstance(co, dict) or co.get("ats") not in feeds.ATS or \
                    not re.fullmatch(r"[A-Za-z0-9_.-]+", str(co.get("slug") or "")):
                raise HTTPException(400, f"Company entry not understood: {co}. Use ats:slug:Name, e.g. lever:cred:CRED")
        tmp = config_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(merged, indent=2), encoding="utf-8")
        tmp.replace(config_path)   # atomic: a crash mid-save never leaves half a file
        return merged

    # ---------- fetching ----------
    def log(msg):
        fetch["log"] = (fetch["log"] + [msg])[-300:]

    def run_fetch(sources, hours):
        try:
            cfg = load_config()
            gens = []
            if extra := [s for s in sources if s in ("companies", "remote_boards", "hn")]:
                gens.append(runners["feeds"](cfg, extra, hours, log))
            if board := [s for s in sources if s in boards.RUNNERS]:
                gens.append(runners["boards"](cfg, board, hours, log))

            def bump():
                fetch["seen"] += 1

            for gen in gens:
                _, added = store.save_jobs(gen, on_each=bump)
                fetch["added"] += added
            store.meta_set("fetched_at", now())
            last_backup["path"] = str(store.backup(backups))
            log(f"Saved. {fetch['added']} new jobs added.")
        except Exception as e:
            log(f"Failed: {e}")
        finally:
            fetch["running"] = False
            fetch["finished"] = now()

    @app.post("/api/refresh")
    def start_refresh(body: dict = Body(default={})):
        usable = usable_sources()
        sources = [s for s in body.get("sources", list(usable)) if s in usable]
        hours = max(1, min(int(body.get("hours", 72)), 24 * 30))
        if not sources:
            raise HTTPException(400, "Pick at least one source.")
        with lock:   # two clicks on Fetch must not start two runs
            if fetch["running"]:
                raise HTTPException(409, "A fetch is already running.")
            fetch.update(running=True, log=[], started=now(), finished=None, added=0, seen=0)
        thread = threading.Thread(target=run_fetch, args=(sources, hours), daemon=True)
        app.state.fetch_thread = thread
        thread.start()
        return dict(fetch)

    @app.get("/api/refresh")
    def refresh_status():
        return fetch

    # ---------- page ----------
    @app.get("/")
    def index():
        return FileResponse(PACKAGE / "static" / "index.html")

    app.mount("/static", StaticFiles(directory=PACKAGE / "static"), name="static")
    return app

