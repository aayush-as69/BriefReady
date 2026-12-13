"""Generate the documentation screenshots (requires Playwright + Chromium).

    python -m playwright install chromium
    python scripts/screenshots.py

Writes PNG files to docs/screenshots/. The script drives the real application with the built-in sample
requests, so every image shows what the app actually does. Nothing leaves your machine.
"""
import os
import sys
import threading

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app import app  # noqa: E402

OUT = os.path.join(ROOT, "docs", "screenshots")
os.makedirs(OUT, exist_ok=True)


def shot(page, name, selector=None):
    """Screenshot the viewport, first scrolling ``selector`` to the top (just below the sticky header)."""
    path = os.path.join(OUT, name)
    if selector:
        page.evaluate("""sel => {
            const top = document.querySelector(sel).getBoundingClientRect().top + window.scrollY;
            window.scrollTo(0, Math.max(0, top - 80));  // room for the sticky header
        }""", selector)
        page.wait_for_timeout(300)
    page.screenshot(path=path)
    print("  wrote", os.path.relpath(path, ROOT))


server = make_server("127.0.0.1", 0, app, threaded=True)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % server.server_port

with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=2,
                              reduced_motion="reduce")
    page = ctx.new_page()

    page.goto(base + "/")
    shot(page, "01-landing.png")

    page.goto(base + "/app")
    page.select_option("#sample-select", "ecommerce")
    shot(page, "02-paste.png")

    page.click("#btn-analyze")
    page.wait_for_selector("#workspace:not([hidden])")
    page.locator(".item.unclear .item-main").first.click()
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(300)
    shot(page, "03-analysis.png")

    shot(page, "04-tensions.png", "#sec-tensions")

    page.click("[data-view-link='brief']")
    shot(page, "05-brief.png")

    page.click("[data-view-link='questions']")
    page.click("#btn-email")
    page.wait_for_selector("#email-text")
    shot(page, "06-questions-email.png")

    page.click("[data-view-link='reply']")
    page.click("#btn-sample-reply")
    page.click("#btn-apply-reply")
    page.wait_for_selector("#btn-confirm-reply")
    shot(page, "07-answer-back.png", "#reply-preview")
    page.click("#btn-confirm-reply")
    page.wait_for_selector("#changes-list .change")
    page.wait_for_timeout(5000)  # let the confirmation toast fade

    page.click("[data-view-link='history']")
    shot(page, "08-history.png")

    page.click("#btn-present")
    page.wait_for_selector("#presentation")
    page.wait_for_timeout(300)
    shot(page, "09-present.png")

    browser.close()
server.shutdown()
print("Screenshots written to", os.path.relpath(OUT, ROOT))
