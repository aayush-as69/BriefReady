"""Generate the README screenshots (requires Playwright + Chromium).

    python -m playwright install chromium
    python scripts/screenshots.py

Writes PNG files to docs/screenshots/. The script drives the real application with a sample request.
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

server = make_server("127.0.0.1", 0, app, threaded=True)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % server.server_port

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(base)
    page.screenshot(path=os.path.join(OUT, "01-paste.png"))
    page.select_option("#sample-select", "ecommerce")
    page.click("#btn-analyze")
    page.wait_for_selector("#workspace:not([hidden])")
    page.locator(".item.confirmed .item-main").first.click()
    page.screenshot(path=os.path.join(OUT, "02-analysis.png"))
    page.click("#tab-tensions")
    page.screenshot(path=os.path.join(OUT, "03-tensions.png"))
    page.click("#tab-brief")
    page.screenshot(path=os.path.join(OUT, "04-brief.png"))
    page.click("#tab-reply")
    page.click("#btn-sample-reply")
    page.click("#btn-apply-reply")
    page.wait_for_selector("#changes-list")
    page.screenshot(path=os.path.join(OUT, "05-answer-back.png"))
    browser.close()
server.shutdown()
print("Screenshots written to", OUT)
