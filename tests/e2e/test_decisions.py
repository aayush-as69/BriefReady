"""Decision timeline and knowledge risk (bus factor) in the History view."""
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402
from test_workflow import base_url, browser, go, page  # noqa: E402,F401  (shared fixtures)
from test_workspace import apply_sample_reply  # noqa: E402


def analyse_named(page, sender):
    page.select_option("#sample-select", "ecommerce")
    page.fill("#request-from", sender)
    page.click("#btn-analyze")
    expect(page.locator("#view-analysis")).to_be_visible()


def test_timeline_names_who_decided_and_where(page):
    analyse_named(page, "Priya (owner)")
    go(page, "reply")
    page.fill("#reply-from", "Tom (marketing)")
    apply_sample_reply(page)
    expect(page.locator(".reply-docs")).to_contain_text("Tom (marketing)")
    go(page, "history")
    page.click("#htab-timeline")
    expect(page.locator("#htab-timeline")).to_have_attribute("aria-selected", "true")
    groups = page.locator(".dt-group")
    expect(groups.first.locator(".dt-head")).to_contain_text("Original request · from Priya (owner)")
    expect(page.locator(".dt-head").filter(has_text="Client reply 1 · from Tom (marketing)")).to_have_count(1)
    page.select_option("#timeline-person", "Tom (marketing)")
    expect(page.locator(".dt-group")).to_have_count(1)
    expect(page.locator(".dt-group .tl-by").first).to_have_text("Tom (marketing)")
    # arrow keys move between the tabs
    page.locator("#htab-timeline").focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator("#htab-risk")).to_be_focused()


def test_knowledge_risk_flags_a_single_point_of_contact(page):
    analyse_named(page, "")
    go(page, "history")
    page.click("#htab-risk")
    expect(page.locator(".risk-n")).to_have_text("1")
    flags = page.locator(".risk-flag")
    expect(flags.first).to_contain_text("one client contact")
    expect(page.locator(".risk-table").first).to_contain_text("Client")
    # opening a flagged requirement goes to the brief with that entry selected
    flags.first.locator("summary").click()
    flags.first.locator(".risk-items .link-btn").first.click()
    expect(page.locator("#view-brief")).to_be_visible()
