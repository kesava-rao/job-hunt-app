"""Take the README screenshots from a running demo server (see scripts/make_demo_data.py).

Usage: python scripts/screenshots.py http://127.0.0.1:8021
Needs: pip install playwright (uses the installed Microsoft Edge, no browser download).
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

base = sys.argv[1].rstrip("/")
out = Path(__file__).parents[1] / "docs" / "screenshots"
out.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)

    page.goto(f"{base}/#discover")
    page.wait_for_selector(".job")
    page.screenshot(path=out / "discover.png")

    page.locator(".job button", has_text="Apply kit").first.click()
    page.wait_for_selector("#drawer:not([hidden]) #kMatch:not(:empty)")
    page.wait_for_timeout(400)
    page.screenshot(path=out / "apply-kit.png")
    page.locator("#kClose").click()

    for view in ("pipeline", "sites", "fetch"):
        page.goto(f"{base}/#{view}")
        page.wait_for_timeout(700)
        page.screenshot(path=out / f"{view}.png")
    browser.close()
print("saved to", out)
