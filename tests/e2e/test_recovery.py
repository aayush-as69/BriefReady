"""Error recovery in a real browser: the user's work survives every failure and a retry works.

Failures are simulated with Playwright's network routing and clock, never by changing the app.
"""
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from test_workflow import WEBSITE, analyse_sample, base_url, browser, page  # noqa: E402,F401  (shared fixtures)

REQUEST = "I need a logo for my cafe by 3 March 2027. Budget $400."


def _fill_and_analyse(pg, text=REQUEST):
    pg.fill("#request-text", text)
    pg.click("#btn-analyze")


def test_server_unreachable_keeps_the_text_and_a_retry_works(page):
    page.route("**/api/analyze", lambda route: route.abort("connectionrefused"))
    _fill_and_analyse(page)
    expect(page.locator("#input-error")).to_contain_text("Could not reach the BriefReady server")
    expect(page.locator("#input-error")).to_contain_text("Your work is still here")
    expect(page.locator("#request-text")).to_have_value(REQUEST)
    expect(page.locator("#btn-analyze")).to_be_enabled()
    page.unroute("**/api/analyze")
    page.click("#btn-analyze")
    expect(page.locator("#workspace")).to_be_visible()


def test_server_error_page_gets_a_plain_message(page):
    page.route("**/api/analyze", lambda route: route.fulfill(status=502, content_type="text/html", body="<h1>Bad gateway</h1>"))
    _fill_and_analyse(page)
    expect(page.locator("#input-error")).to_contain_text("server had a problem (status 502)")
    assert "<h1>" not in page.locator("#input-error").inner_text()
    expect(page.locator("#request-text")).to_have_value(REQUEST)


def test_rate_limit_and_unreadable_answers(page):
    page.route("**/api/analyze", lambda route: route.fulfill(status=429, content_type="text/plain", body="slow down"))
    _fill_and_analyse(page)
    expect(page.locator("#input-error")).to_contain_text("Too many requests")
    page.unroute("**/api/analyze")
    page.route("**/api/analyze", lambda route: route.fulfill(status=200, content_type="application/json", body="{not json"))
    page.click("#btn-analyze")
    expect(page.locator("#input-error")).to_contain_text("could not read")
    expect(page.locator("#workspace")).to_be_hidden()


def test_a_server_that_never_answers_times_out(page):
    page.clock.install()
    page.reload()
    page.route("**/api/analyze", lambda route: None)  # the request hangs
    _fill_and_analyse(page)
    expect(page.locator("#btn-analyze")).to_be_disabled()
    page.clock.run_for(31_000)
    expect(page.locator("#input-error")).to_contain_text("took too long")
    expect(page.locator("#btn-analyze")).to_be_enabled()
    expect(page.locator("#request-text")).to_have_value(REQUEST)


def test_going_offline_is_explained_and_editing_continues(browser, base_url):  # noqa: F811
    ctx = browser.new_context()
    pg = ctx.new_page()
    pg.goto(base_url + "/app")
    pg.select_option("#sample-select", "website")
    pg.click("#btn-analyze")
    expect(pg.locator("#workspace")).to_be_visible()
    ctx.set_offline(True)
    expect(pg.locator("#app-status")).to_contain_text("You are offline")
    # editing the brief keeps working offline
    pg.click("[data-view-link='brief']")
    pg.locator("[data-bsec='deliverables'] textarea").first.fill("website (offline edit)")
    pg.click("[data-view-link='reply']")
    pg.click("#btn-sample-reply")
    pg.click("#btn-apply-reply")
    expect(pg.locator("#reply-body .error, #reply-body [role='alert']").first).to_contain_text("offline")
    reply = pg.locator("#reply-body textarea").first.input_value()
    assert reply, "the pasted reply must not be cleared by a failure"
    ctx.set_offline(False)
    expect(pg.locator("#app-status")).to_contain_text("Back online")
    pg.click("#btn-apply-reply")
    expect(pg.locator("#btn-confirm-reply")).to_be_visible()
    pg.click("[data-view-link='brief']")
    expect(pg.locator("[data-bsec='deliverables'] textarea").first).to_have_value("website (offline edit)")
    ctx.close()


def test_export_and_email_failures_leave_the_brief_untouched(page):
    analyse_sample(page)
    page.click("[data-view-link='brief']")
    page.locator("[data-bsec='deliverables'] textarea").first.fill("website, kept after failures")
    page.route("**/api/export", lambda route: route.abort("failed"))
    page.click("#btn-export")
    page.click("#btn-download-pdf")
    expect(page.locator("#toast")).to_contain_text("Could not reach the BriefReady server")
    page.route("**/api/email", lambda route: route.fulfill(status=500, content_type="application/json", body='{"error": "Unexpected server error. Your text was not stored."}'))
    page.click("[data-view-link='questions']")
    page.click("#btn-email")
    expect(page.locator("#toast")).to_contain_text("Unexpected server error")
    expect(page.locator("#email-panel")).to_have_count(0)
    page.unroute("**/api/email")
    page.click("#btn-email")
    expect(page.locator("#email-panel")).to_be_visible()
    page.click("[data-view-link='brief']")
    expect(page.locator("[data-bsec='deliverables'] textarea").first).to_have_value("website, kept after failures")


def test_startup_failure_offers_a_retry(browser, base_url):  # noqa: F811
    ctx = browser.new_context()
    pg = ctx.new_page()
    pg.route("**/api/config", lambda route: route.abort("connectionrefused"))
    pg.goto(base_url + "/app")
    expect(pg.locator("#input-error")).to_contain_text("Could not reach")
    expect(pg.locator("#sample-select option")).to_have_count(1)
    pg.unroute("**/api/config")
    pg.click("#boot-retry")
    expect(pg.locator("#input-error")).to_be_hidden()
    assert pg.locator("#sample-select option").count() > 5
    expect(pg.locator("#boot-retry")).to_have_count(0)
    ctx.close()


def test_unexpected_script_errors_show_a_notice_and_keep_the_work(browser, base_url):  # noqa: F811
    ctx = browser.new_context()
    pg = ctx.new_page()
    pg.goto(base_url + "/app")
    pg.select_option("#sample-select", "website")
    pg.click("#btn-analyze")
    expect(pg.locator("#workspace")).to_be_visible()
    pg.evaluate("() => { setTimeout(() => { throw new Error('simulated bug'); }); Promise.reject(new Error('simulated rejection')); }")
    expect(pg.locator("#app-status.error")).to_contain_text("Your work has not been lost")
    expect(pg.locator("#workspace")).to_be_visible()
    pg.locator("#app-status button").click()
    expect(pg.locator("#app-status")).to_be_hidden()
    ctx.close()


def test_old_browsers_get_a_message_instead_of_a_blank_page(base_url, browser):  # noqa: F811
    ctx = browser.new_context(java_script_enabled=False)
    pg = ctx.new_page()
    pg.goto(base_url + "/app")
    expect(pg.locator("script[nomodule][src='/js/legacy.js']")).to_be_attached()
    assert "BriefReady needs JavaScript" in pg.locator("noscript").first.inner_text()
    ctx.close()
