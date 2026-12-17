"""Use the page the way a person does, and check each click reached the server."""
import pytest

pytestmark = pytest.mark.e2e


def api(page, server, path):
    return page.request.get(server + path).json()


def open_discover(page, server):
    page.goto(server + "/#discover")
    page.select_option("#minMatch", "0")          # show every job, not just 40%+
    page.wait_for_selector(".job")


def card(page, title):
    return page.locator(".job", has=page.locator("h3", has_text=title))


def test_discover_ranks_jobs(page, server):
    open_discover(page, server)
    titles = page.locator(".job h3").all_inner_texts()
    assert len(titles) == 5
    assert titles.index("ML Engineer II") > titles.index("AI Engineer (Fresher)")   # level II + 3-5 yrs ranks lower


def test_shortlist_applied_skip(page, server):
    open_discover(page, server)
    card(page, "Python Backend Engineer").get_by_role("button", name="Shortlist").click()
    card(page, "Software Engineer").get_by_role("button", name="Applied").click()
    card(page, "Full Stack Developer").get_by_role("button", name="Skip").click()
    page.wait_for_timeout(500)
    tr = {v["title"]: v for v in api(page, server, "/api/tracker").values()}
    assert tr["Python Backend Engineer"]["status"] == "shortlisted"
    assert tr["Software Engineer"]["status"] == "applied" and tr["Software Engineer"]["appliedOn"]
    assert tr["Software Engineer"]["followUp"] > tr["Software Engineer"]["appliedOn"]
    assert tr["Full Stack Developer"]["status"] == "skipped"
    assert card(page, "Full Stack Developer").count() == 0        # handled jobs leave the list


def test_apply_kit(page, server):
    open_discover(page, server)
    card(page, "AI Engineer (Fresher)").get_by_role("button", name="Apply kit").click()
    page.wait_for_selector("#drawer:not([hidden]) #kMatch:not(:empty)")
    assert "skills" in page.locator("#kWhy").inner_text().lower()
    assert "Hi Globex team" in page.locator("#drawer").inner_text()
    assert api(page, server, "/api/autofill")["cover_for"] == "AI Engineer (Fresher) at Globex"
    page.locator("#kClose").click()
    assert page.locator("#drawer").is_hidden()


def test_pipeline_move_and_export(page, server):
    page.goto(server + "/#pipeline")
    jid = next(k for k, v in api(page, server, "/api/tracker").items() if v["status"] == "shortlisted")
    page.wait_for_selector(f"#s-{jid}")
    page.select_option(f"#s-{jid}", "interview")
    page.wait_for_timeout(400)
    assert api(page, server, "/api/tracker")[jid]["status"] == "interview"
    with page.expect_download() as dl:
        page.get_by_text("Export applications (CSV)").click()
    text = open(dl.value.path(), encoding="utf-8").read()
    assert "Python Backend Engineer" in text and "Full Stack Developer" not in text   # skipped jobs left out


def test_add_application_found_elsewhere(page, server):
    page.goto(server + "/#add")
    page.fill("#fTitle", "Data Engineer")
    page.fill("#fCompany", "Elsewhere Ltd")
    page.fill("#fUrl", "https://elsewhere.example/job")
    page.locator("#addForm button[type=submit]").click()
    page.wait_for_timeout(500)
    assert any(v.get("company") == "Elsewhere Ltd" for v in api(page, server, "/api/tracker").values())


def test_profile_banner_and_save(page, server):
    page.goto(server + "/#profile")
    page.wait_for_selector("#pb_email")
    assert page.locator("#demoNote").is_visible()                 # new users are told to fill in their profile
    page.fill("#pb_full_name", "Test User")
    page.fill("#pb_email", "test.user@example.org")
    page.locator("#pform button[type=submit]").click()
    page.wait_for_timeout(700)
    assert api(page, server, "/api/profile")["basics"]["full_name"] == "Test User"
    assert page.locator("#demoNote").is_hidden()
    page.reload()
    page.wait_for_selector("#pb_email")
    assert page.input_value("#pb_full_name") == "Test User"      # survives a reload


def test_fetch_from_the_button(page, server):
    page.goto(server + "/#fetch")
    page.wait_for_selector("#srcBox input")
    for box in page.locator("#srcBox input").all():
        box.set_checked(box.get_attribute("value") == "hn")
    page.locator("#runBtn").click()
    page.wait_for_function("() => document.querySelector('#runBtn').textContent.includes('Fetching')", timeout=10_000)
    page.wait_for_function("() => !document.querySelector('#runBtn').disabled", timeout=20_000)
    assert "Saved. 1 new jobs added." in page.locator("#log").inner_text()
    open_discover(page, server)
    assert card(page, "Backend Developer (Python)").count() == 1


def test_works_on_a_phone_screen(browser, server):
    pg = browser.new_page(viewport={"width": 390, "height": 844})
    pg.goto(server + "/#discover")
    pg.wait_for_selector(".job")
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390 + 1   # no sideways scrolling
    pg.close()


def test_server_down_shows_a_note(page, server):
    page.goto(server + "/#discover")
    page.wait_for_selector(".job")
    page.route("**/api/**", lambda route: route.abort())
    page.js_errors.clear()
    page.locator(".job").first.get_by_role("button", name="Shortlist").click()
    page.wait_for_selector("#saveNote:not([hidden])", timeout=5_000)
    page.js_errors.clear()     # the failed request itself is logged by the browser; that's expected here
