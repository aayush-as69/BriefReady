"""Projects in this browser, named sign-offs and the append-only audit log."""
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402
from test_workflow import analyse_sample, base_url, browser, confirm, export, go, page  # noqa: E402,F401  (shared fixtures)


def analyse(page, sample, sender=""):
    go(page, "intake")
    page.select_option("#sample-select", sample)
    page.fill("#request-from", sender)
    page.click("#btn-analyze")
    expect(page.locator("#view-analysis")).to_be_visible()


def sign_off(page, row, name, role="Client"):
    row.locator(".b-ack").click()
    page.fill("#ack-name", name)
    page.select_option("#ack-role", role)
    page.click("#ack-save")


def test_sign_off_records_who_agreed_and_goes_stale_when_the_wording_changes(page):
    analyse_sample(page)
    go(page, "brief")
    row = page.locator("[data-bsec='deliverables'] .b-item").first
    sign_off(page, row, "Priya")
    expect(row.locator(".b-ack")).to_have_text("Signed off by Priya")
    expect(page.locator(".doc-signoff")).to_contain_text("1 of")
    row.locator("textarea").fill("website with a blog")
    row.locator("textarea").blur()
    expect(row.locator(".b-ack")).to_have_text("Sign-off is for an earlier wording")
    # the export says who signed off, and that it was for an earlier wording
    with page.expect_download() as dl:
        export(page, "#btn-download-md")
    text = open(dl.value.path(), encoding="utf-8").read()
    assert "Signed off by Priya (Client) on" in text and "for an earlier wording" in text
    # withdraw it: the sign-off is gone from the brief but stays in the audit log
    row.locator(".b-ack").click()
    page.click(".ack-withdraw")
    expect(row.locator(".b-ack")).to_have_text("Sign off")
    go(page, "history")
    page.click("#htab-audit")
    log = page.locator(".audit-table")
    for action in ("created project", "analysed request", "signed off", "edited", "exported brief", "withdrew sign-off"):
        expect(log).to_contain_text(action)
    expect(page.locator(".audit-check")).to_contain_text("Chain intact")
    page.click("#btn-undo")  # undo restores the sign-off, and is itself logged
    expect(log.locator("tbody tr").first).to_contain_text("undo")
    with page.expect_download() as dl:
        page.click("#btn-audit-csv")
    assert dl.value.suggested_filename.endswith("-audit-log.csv")
    assert "signed off" in open(dl.value.path(), encoding="utf-8").read()


def test_bulk_sign_off_covers_only_settled_requirements(page):
    analyse_sample(page)
    go(page, "brief")
    page.click("#btn-bulk-signoff")
    heading = page.locator(".dialog h2")
    expect(heading).to_contain_text("Sign off")
    page.fill("#ack-name", "Priya")
    page.click("#ack-save")
    summary = page.locator(".doc-signoff .meta").inner_text()
    signed, total = summary.split(" of ")[0], summary.split(" of ")[1].split(" ")[0]
    assert signed == total and int(total) > 0
    expect(page.locator("[data-bsec='unresolved'] .b-ack")).to_have_count(0)  # open questions cannot be signed off
    go(page, "history")
    page.click("#htab-risk")
    expect(page.locator(".risk-flag").filter(has_text="no sign-off")).to_have_count(0)


def test_projects_are_kept_in_this_browser_and_can_be_switched_and_deleted(page):
    page.click("#btn-projects")
    expect(page.locator(".proj-off")).to_contain_text("Saving in this browser is off")
    page.click("#proj-enable")
    expect(page.locator("#draft-consent")).to_be_checked()
    analyse(page, "website", "Priya")
    first = page.locator("#project-title").inner_text()
    page.click("#btn-projects")
    page.fill("#your-name", "Aayush")
    page.fill("#project-name", "Bakery website")
    page.locator("#project-name").press("Tab")
    page.keyboard.press("Escape")
    expect(page.locator("#project-title")).to_have_text("Bakery website")
    page.click("#new-analysis")
    confirm(page)
    analyse(page, "logo", "Sam")
    page.click("#btn-projects")
    items = page.locator(".proj-item")
    expect(items).to_have_count(2)
    bakery = items.filter(has_text="Bakery website")
    expect(bakery).to_contain_text("From Priya")
    bakery.locator(".proj-open").click()
    expect(page.locator("#project-title")).to_have_text("Bakery website")
    assert first != "Bakery website"
    # it survives a reload, with its audit log
    page.reload()
    page.click("#btn-projects")
    expect(page.locator(".proj-item")).to_have_count(2)
    logo = page.locator(".proj-item").filter(has_not_text="Bakery website")
    logo.locator(".proj-delete").click()
    confirm(page)
    expect(page.locator(".proj-item")).to_have_count(1)
    page.keyboard.press("Escape")
    # turning saving off deletes every project
    go(page, "intake")
    page.click("#draft-consent")
    confirm(page)
    expect(page.locator("#draft-consent")).not_to_be_checked()
    assert page.evaluate("Object.keys(localStorage).filter(k => k.startsWith('briefready.project')).length") == 0
