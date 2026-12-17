"""A real server on a free port with made-up jobs, and a real browser, for the e2e tests.

Locally you can reuse an installed browser: set JOBHUNT_BROWSER_CHANNEL=msedge (or chrome).
"""
import os
import socket
import threading
import time

import pytest

playwright = pytest.importorskip("playwright.sync_api")
uvicorn = pytest.importorskip("uvicorn")

from jobhunt.app import create_app  # noqa: E402
from jobhunt.jobs import make_job  # noqa: E402

SEED = [
    ("Python Backend Engineer", "Acme", "Hyderabad, India", "FastAPI, PostgreSQL, Redis. Freshers welcome."),
    ("AI Engineer (Fresher)", "Globex", "Bengaluru, Karnataka", "LLMs, RAG and Python. 0-1 years of experience."),
    ("ML Engineer II", "Initech", "Gurugram, Haryana", "PyTorch. Experience: 3-5 years."),
    ("Software Engineer", "Umbrella", "Noida, Uttar Pradesh", "Build REST APIs in Python and Django."),
    ("Full Stack Developer", "Hooli", "Remote - India", "React and Node.js with some Python."),
]
NEW_FROM_FETCH = ("Backend Developer (Python)", "Fetched Co", "Hyderabad", "Python and SQL.")


def job(title, company, loc, desc, i=0):
    return make_job(title=title, company=company, location=loc, remote="remote" in loc.lower(),
                    url=f"https://jobs.example/{i}", posted="2026-12-15", description=desc,
                    site="example", source="Company boards")


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    data = tmp_path_factory.mktemp("data")

    def feeds_run(cfg, sources, hours, log):
        log("Fake feed: 1 job")
        time.sleep(0.5)                   # long enough for the page to show "Fetching…"
        yield job(*NEW_FROM_FETCH, i=99)

    app = create_app(data, runners={"feeds": feeds_run, "boards": lambda *a: iter(())})
    app.state.store.save_jobs([job(*s, i=i) for i, s in enumerate(SEED)])
    port = _free_port()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    srv.should_exit = True
    t.join(5)


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        channel = os.environ.get("JOBHUNT_BROWSER_CHANNEL") or None
        b = p.chromium.launch(channel=channel)
        yield b
        b.close()


@pytest.fixture
def page(browser):
    pg = browser.new_page(viewport={"width": 1440, "height": 900})
    pg.js_errors = []
    pg.on("pageerror", lambda e: pg.js_errors.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and pg.js_errors.append(m.text))
    yield pg
    assert not pg.js_errors, pg.js_errors     # every test also fails on any JavaScript error
    pg.close()
