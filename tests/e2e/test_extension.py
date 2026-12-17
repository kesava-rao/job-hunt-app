"""Run the extension's fill function on a sample application form, with data from the running app."""
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e
ROOT = Path(__file__).parents[2]


def fill_function():
    """fillPage() is injected into the job site's tab by the extension; run that same source here."""
    src = (ROOT / "extension" / "popup.js").read_text(encoding="utf-8")
    return src[src.index("function fillPage"):src.rindex("init();")]


@pytest.fixture
def filled(page, server):
    jid = page.request.get(server + "/api/jobs").json()["jobs"][0]["id"]
    page.request.get(f"{server}/api/jobs/{jid}/kit")             # opening a kit sets the cover letter
    data = page.request.get(server + "/api/autofill").json()
    page.set_content((ROOT / "tests" / "fixtures" / "application_form.html").read_text(encoding="utf-8"))
    report = page.evaluate(f"(d) => {{ {fill_function()}; return fillPage(d); }}", data)
    values = page.evaluate("""() => Object.fromEntries([...document.querySelectorAll('input,textarea,select')]
                              .map(e => [e.id || e.name || e.getAttribute('aria-label'), e.value]))""")
    return data, report, values


def test_fills_from_the_profile(filled):
    data, _, v = filled
    assert (v["fn"], v["ln"], v["email"]) == (data["first_name"], data["last_name"], data["email"])
    assert v["phone_number"] and v["li"] == data["linkedin"] and v["GitHub URL"] == data["github"]
    assert v["auto-city"] == data["city"]                       # from the autocomplete hint
    assert v["np"] == data["notice_period"] and v["ctc"] == data["expected_ctc"]
    assert v["rel"] == "Yes"
    assert v["cl"] == data["cover_letter"] and v["cl"].startswith("Hi ")


def test_react_input_sees_the_value(filled, page):
    _, _, v = filled
    assert v["react"] and page.evaluate("window.reactState()") == v["react"]


def test_never_overwrites_submits_or_touches_passwords(filled, page):
    _, _, v = filled
    assert v["city"] == "Already typed"
    assert v["pw"] == ""
    assert page.evaluate("!!window.submitted") is False


def test_reports_required_fields_it_could_not_fill(filled):
    _, report, v = filled
    assert v["visa"] == ""
    assert any("visa" in m.lower() for m in report["manual"])
