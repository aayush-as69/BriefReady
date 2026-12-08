"""End-to-end test of the real user journey in a real browser (Playwright + Chromium).

Paste -> Analyse -> Verify -> Review -> Edit brief -> Generate questions -> Copy/export
-> Paste client response -> Update analysis -> Inspect change log.

Run:  python -m playwright install chromium   (once)
      python -m pytest tests/e2e -q
"""
import os
import re
import sys
import threading

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect, sync_playwright  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.environ.pop("ANTHROPIC_API_KEY", None)  # the whole journey must work without an API key

from app import app as flask_app  # noqa: E402
from briefready.samples import SAMPLES  # noqa: E402

WEBSITE = next(s for s in SAMPLES if s["id"] == "website")


@pytest.fixture(scope="module")
def base_url():
    server = make_server("127.0.0.1", 0, flask_app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield "http://127.0.0.1:%d" % server.server_port
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # browser not installed in this environment
            pytest.skip("Chromium is not available: %s" % exc)
        yield b
        b.close()


@pytest.fixture()
def page(browser, base_url):
    ctx = browser.new_context(accept_downloads=True, permissions=["clipboard-read", "clipboard-write"], viewport={"width": 1366, "height": 900})
    pg = ctx.new_page()
    pg.on("dialog", lambda d: d.accept())
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(base_url + "/app")
    pg.expect_errors = errors
    yield pg
    assert not errors, errors
    ctx.close()


def source_text(page):
    """The source document as a reader sees it, without the screen-reader classification labels."""
    raw = page.locator("#source-text").inner_text()
    return re.sub(r"\s+", " ", re.sub(r"\s*\[(?:Unclear|Confirmed|Missing|Selected)\]\s*", " ", raw)).strip()


def analyse_sample(page):
    page.select_option("#sample-select", "website")
    expect(page.locator("#request-text")).to_have_value(WEBSITE["text"])
    page.click("#btn-analyze")
    expect(page.locator("#workspace")).to_be_visible()


def go(page, view):
    """Open one of the workspace views from the sidebar."""
    page.click("[data-view-link='%s']" % view)
    expect(page.locator("[data-view-link='%s']" % view)).to_have_attribute("aria-current", "page")


def export(page, item):
    """Exports live in the Export menu in the header."""
    page.click("#btn-export")
    page.click(item)


def confirm(page):
    """Confirm the app's own dialog (it replaced window.confirm)."""
    page.click("#dlg-confirm")


def test_input_validation_counter_and_clear(page):
    page.click("#btn-analyze")
    expect(page.locator("#input-error")).to_contain_text("empty")
    page.fill("#request-text", "Hello")
    expect(page.locator("#char-count")).to_have_text("5 / 20,000")
    page.click("#btn-clear")
    expect(page.locator("#request-text")).to_have_value("")


def test_full_journey(page):
    # PASTE + ANALYSE (without an API key) --------------------------------------------------
    analyse_sample(page)
    expect(page.locator("#mode-badge")).to_contain_text("Rules-only mode")
    expect(page.locator("#verify-counter")).to_contain_text("quotes verified")
    counter = page.locator("#verify-counter").inner_text()
    done, total = counter.split(" ")[0].split("/")
    assert done == total and int(total) > 0
    expect(page.locator("#ai-option")).to_be_hidden()

    # VERIFY / TRACE: clicking an item highlights its phrase in the untouched original ----------
    assert "modern website for my bakery" in source_text(page)
    page.locator(".item", has_text="contact form").first.locator(".item-main").click()
    selected = page.locator("#source-text mark.hl-selected")
    expect(selected).to_have_text("contact form")
    expect(page.locator("#inspector")).to_contain_text("Verified")
    expect(page.locator("#inspector blockquote")).to_have_text("“contact form”")

    # Unclear + Missing are visibly separate; Missing has no quote ------------------------------
    page.click("button.chip:has-text('Missing')")
    first_missing = page.locator(".item.missing").first
    first_missing.locator(".item-main").click()
    expect(page.locator("#inspector")).to_contain_text("To be confirmed — no supporting statement found.")
    expect(page.locator("#source-text mark.hl-selected")).to_have_count(0)

    # TENSIONS --------------------------------------------------------------------------------
    expect(page.locator("#sec-tensions")).to_be_hidden()  # the section only appears when a tension exists

    # BRIEF: edit, add, move, delete, undo -------------------------------------------------------
    go(page, "brief")
    deliverables = page.locator("[data-bsec='deliverables']")
    row = deliverables.locator(".b-item textarea").first
    row.fill("website (edited by me)")
    page.locator("[data-bsec='features'] button:has-text('Add requirement')").click()
    # the "edited" tag appears on the next render (typing does not re-render, so focus is kept)
    expect(deliverables.locator(".edited-tag")).to_be_visible()
    new_row = page.locator("[data-bsec='features'] .b-item.user textarea")
    new_row.fill("Newsletter signup")
    expect(page.locator("[data-bsec='features'] .b-item.user")).to_contain_text("Added by you")
    page.locator("[data-bsec='features'] .b-item.user .btn-delete").click()
    expect(page.locator("[data-bsec='features'] .b-item.user")).to_have_count(0)
    page.click("#btn-undo")
    expect(page.locator("[data-bsec='features'] .b-item.user textarea")).to_have_value("Newsletter signup")
    # fields without support say so explicitly
    expect(page.locator("[data-bsec='budget'] .b-tbc")).to_contain_text("To be confirmed — no supporting statement found.")
    budget = page.locator("[data-bsec='budget']")
    if budget.locator(".b-toggle[aria-expanded='false']").count():
        budget.locator(".b-toggle").click()  # sections with nothing confirmed start collapsed
    page.locator("[data-bsec='budget'] .b-tbc").click()
    expect(page.locator("#inspector")).to_contain_text("To be confirmed")
    # clicking a client-stated brief entry highlights its phrase
    page.locator("[data-bsec='features'] .b-item.confirmed textarea").first.click()
    expect(page.locator("#source-text mark.hl-selected")).to_have_text("contact form")

    # QUESTIONS: edit + copy ---------------------------------------------------------------------
    go(page, "questions")
    qs = page.locator(".q-item textarea")
    assert qs.count() <= 8 and qs.count() >= 3
    qs.first.fill("My edited question?")
    page.click("#copy-all-questions")
    clip = page.evaluate("navigator.clipboard.readText()")
    assert clip.startswith("1. My edited question?") and clip.count("\n") == qs.count() - 1

    # EXPORT: copy + download -------------------------------------------------------------------
    export(page, "#btn-copy-brief")
    expect(page.locator("#toast")).to_contain_text("Brief copied")
    md = page.evaluate("navigator.clipboard.readText()")
    assert "# Project Brief" in md and "To be confirmed" in md and "website (edited by me)" in md and "Newsletter signup" in md
    assert "User-added" in md and "Source: “contact form”" in md
    with page.expect_download() as dl:
        export(page, "#btn-download-md")
    path = dl.value.path()
    assert dl.value.suggested_filename.endswith(".md")
    assert "## 3. Confirmed deliverables" in open(path, encoding="utf-8").read()
    with page.expect_download() as dl:
        export(page, "#btn-download-txt")
    assert dl.value.suggested_filename.endswith(".txt")

    # CHECKLIST ----------------------------------------------------------------------------------
    go(page, "brief")
    expect(page.locator("#check-progress")).to_have_text("0 of 1 complete")
    page.locator(".k-item input[type=checkbox]").first.check()
    expect(page.locator("#check-progress")).to_have_text("1 of 1 complete")

    # ANSWER-BACK ---------------------------------------------------------------------------------
    go(page, "reply")
    page.click("#btn-sample-reply")
    page.click("#btn-apply-reply"); page.click("#btn-confirm-reply")
    expect(page.locator("#changes-list")).to_be_visible()
    changes = page.locator("#changes-list .change")
    assert changes.count() >= 3
    expect(page.locator("#reply-body")).to_contain_text("5 pages")
    expect(page.locator("#reply-body")).to_contain_text("still unresolved")
    # original request is preserved; reply is a separate, verified document
    expect(page.locator(".doc-tab")).to_have_count(2)
    page.locator(".doc-tab", has_text="Original request").click()
    assert "modern website for my bakery" in source_text(page)
    page.locator("#changes-list .change button").first.click()
    expect(page.locator("#source-title")).to_have_text("Client reply 1")
    expect(page.locator("#source-text mark.hl-selected")).to_be_visible()

    # CHANGE LOG ----------------------------------------------------------------------------------
    go(page, "history")
    rows = page.locator("#change-log tbody tr")
    assert rows.count() >= 3
    header = page.locator("#change-log thead").text_content()  # inner_text applies the CSS uppercase
    for col in ("Previous", "New", "Source quotation", "Reason"):
        assert col in header
    assert "Missing" in rows.first.inner_text() and "Confirmed" in rows.first.inner_text()

    # Brief reflects the update; unanswered decisions stay TBC -----------------------------------
    go(page, "brief")
    budget_values = page.evaluate("[...document.querySelectorAll(\"[data-bsec='budget'] textarea\")].map(t => t.value).join('|')")
    assert "$600" in budget_values
    assert page.locator("[data-bsec='budget'] .b-toggle").count() == 1  # re-renders never duplicate controls
    assert page.locator("[data-bsec='features'] .b-tbc, [data-bsec='features'] .b-item").count() > 0  # may be collapsed
    expect(page.locator("[data-bsec='unresolved']")).to_contain_text("Missing")


def test_keyboard_and_basic_accessibility(page):
    analyse_sample(page)
    # every button and form control has an accessible name
    names = page.evaluate("""() => [...document.querySelectorAll('button, input, select, textarea')]
        .filter(e => e.type !== 'hidden' && !e.closest('[hidden]'))
        .map(e => (e.getAttribute('aria-label') || e.textContent || (e.labels && e.labels[0] && e.labels[0].textContent) || e.title || '').trim())""")
    assert all(names), names
    # every view is reachable from the sidebar, which marks the current one
    for view, sec in (("brief", "#sec-brief"), ("questions", "#sec-questions"), ("reply", "#sec-reply"), ("analysis", "#sec-register")):
        go(page, view)
        expect(page.locator(sec)).to_be_visible()
    # classification is exposed as text, not colour alone
    assert page.locator(".item.confirmed .badge").first.inner_text().strip() == "Confirmed"
    # focus is visible when moving with the keyboard (:focus-visible does not apply after a mouse click)
    for _ in range(3):
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement !== document.body")
        outline = page.evaluate("getComputedStyle(document.activeElement).outlineStyle")
        assert outline != "none", page.evaluate("document.activeElement.outerHTML.slice(0, 120)")
    outline = page.evaluate("getComputedStyle(document.activeElement).outlineStyle")
    assert outline != "none"


def test_mobile_layout_opens_evidence_as_a_sheet(browser, base_url):
    ctx = browser.new_context(viewport={"width": 390, "height": 800})
    pg = ctx.new_page()
    pg.goto(base_url + "/app")
    pg.select_option("#sample-select", "logo")
    pg.click("#btn-analyze")
    expect(pg.locator("#workspace")).to_be_visible()
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    # on a phone the evidence panel is a sheet that opens when an item is chosen
    expect(pg.locator("#evidence-rail")).to_be_hidden()
    pg.locator(".item .item-main").first.click()
    expect(pg.locator("#evidence-rail")).to_be_visible()
    expect(pg.locator("#inspector")).to_contain_text("Evidence inspector")
    expect(pg.locator("#rail-title")).to_be_focused()
    pg.keyboard.press("Escape")
    expect(pg.locator("#evidence-rail")).to_be_hidden()
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    ctx.close()


def test_new_analysis_resets_session(page):
    analyse_sample(page)
    page.click("#new-analysis")
    expect(page.locator(".dialog")).to_contain_text("Start a new analysis")
    confirm(page)
    expect(page.locator("#input-view")).to_be_visible()
    expect(page.locator("#request-text")).to_have_value("")


def test_draft_recovery_survives_reload(page):
    """Opt-in local draft: nothing stored by default; after consent a reload offers the draft and restores edits."""
    analyse_sample(page)
    assert page.evaluate("Object.keys(localStorage).filter(k => k.startsWith('briefready.draft')).length") == 0
    page.click("[data-view-link='intake']")
    page.check("#draft-consent")
    go(page, "brief")
    edit = page.locator("#brief-body .b-item textarea").first
    edit.fill("Edited in a real browser")
    expect(page.locator("#save-state")).to_contain_text("Saved locally", timeout=5000)
    page.wait_for_function("() => (localStorage.getItem('briefready.draft.v1') || '').includes('Edited in a real browser')")
    page.reload()
    expect(page.locator("#draft-recovery")).to_be_visible()
    expect(page.locator("#workspace")).to_be_hidden()
    page.click("#btn-draft-restore")
    expect(page.locator("#workspace")).to_be_visible()
    expect(page.locator("#request-text")).to_have_value(WEBSITE["text"])
    assert "Edited in a real browser" in page.evaluate(
        "[...document.querySelectorAll('#brief-body textarea')].map(t => t.value).join('|')")
    page.click("[data-view-link='intake']")
    page.click("#draft-consent")  # turning it off asks first, because it deletes the saved draft
    confirm(page)
    expect(page.locator("#draft-consent")).not_to_be_checked()
    assert page.evaluate("Object.keys(localStorage).filter(k => k.startsWith('briefready.draft')).length") == 0


def test_answer_back_shows_retractions_corrections_and_review_flags(page):
    """Corrected, retracted and needs-review states are visible, and original evidence stays on screen."""
    request = ("We need a web application for our store with social login and a payment gateway. "
               "Our budget is ₹30,000. The deadline is 10 January.")
    page.fill("#request-text", request)
    page.click("#btn-analyze")
    expect(page.locator("#workspace")).to_be_visible()
    go(page, "reply")
    page.fill("#reply-text", "Ignore the previous payment gateway requirement. There is no deadline. "
                             "Actually, the budget is ₹50,000, not ₹30,000.")
    page.click("#btn-apply-reply")
    preview = page.locator("#reply-preview")
    expect(preview).to_contain_text("Retracted")
    expect(preview).to_contain_text("Needs your review")
    expect(preview).to_contain_text("contradicts the earlier statement")
    expect(preview).to_contain_text("Earlier source kept: original request")
    page.click("#btn-confirm-reply")
    go(page, "analysis")
    register = page.locator("#sec-register")
    expect(register).to_contain_text("Retracted — withdrawn by the client")
    expect(register.locator(".item.retracted .retracted-quote")).to_have_text("“payment”")
    expect(register.locator(".badge-corrected")).to_have_count(1)
    expect(register).to_contain_text("Earlier: “₹30,000” (original request)")
    go(page, "history")
    expect(page.locator("#change-log")).to_contain_text("original request, chars")
    brief = page.evaluate("[...document.querySelectorAll('#brief-body textarea')].map(t => t.value).join('|')")
    assert "payment" not in brief and "₹50,000" in brief and "₹30,000" not in brief


def test_upload_reads_text_on_the_server_and_rejects_fakes(page, tmp_path):
    good = tmp_path / "client brief.txt"
    good.write_text("I need a website for my bakery. Budget $500.", encoding="utf-8")
    page.set_input_files("#file-input", str(good))
    expect(page.locator("#request-text")).to_have_value("I need a website for my bakery. Budget $500.")
    fake = tmp_path / "notes.txt"
    fake.write_bytes(b"%PDF-1.7 fake")
    page.set_input_files("#file-input", str(fake))
    expect(page.locator("#input-error")).to_contain_text("PDF")
    expect(page.locator("#request-text")).to_have_value("I need a website for my bakery. Budget $500.")  # unchanged


def test_clarification_email_is_editable_and_copied_not_sent(page):
    analyse_sample(page)
    go(page, "questions")
    page.click("#btn-email")
    panel = page.locator("#email-panel")
    expect(panel).to_be_visible()
    expect(page.locator("#email-subject")).to_have_value("A few questions before we start on your website")
    body = page.locator("#email-text").input_value()
    assert "quick questions" in body and "\n1. " in body
    page.fill("#email-text", body.replace("Hi,", "Hi Sara,"))
    page.click("#btn-email-copy")
    clip = page.evaluate("navigator.clipboard.readText()")
    assert clip.startswith("Subject: A few questions") and "Hi Sara," in clip
    # marking a question answered re-renders the list; the panel and the user's edits stay
    n = int(page.locator("#email-panel .meta").first.inner_text().split(" ")[0])
    page.locator(".q-item button:has-text('Mark answered')").first.click()
    expect(page.locator("#email-text")).to_have_value(body.replace("Hi,", "Hi Sara,"))
    expect(page.locator("#email-panel")).to_contain_text("questions changed")
    # rebuilding asks before discarding edits, then leaves answered questions out
    page.click("#btn-email-regenerate")
    confirm(page)
    expect(page.locator("#email-panel .meta").first).to_contain_text("%d open question" % (n - 1))
    assert page.locator("#btn-email-mailto").get_attribute("href").startswith("mailto:?subject=")


def test_brief_entries_can_be_prioritised_moved_searched_and_restored(page):
    analyse_sample(page)
    go(page, "brief")
    feat = page.locator("[data-bsec='features'] .b-item.confirmed").first
    quote = feat.locator("textarea").input_value()
    bid = feat.get_attribute("data-bid")
    row = page.locator("[data-bid='%s']" % bid)
    # priority
    row.locator(".b-importance").select_option("must")
    expect(row.locator(".imp-tag")).to_have_text("Must have")
    # edit, then restore the client's original wording
    row.locator("textarea").fill("Contact form with spam protection")
    # move to another section: the entry keeps its label, priority, edit and source evidence
    row.locator(".b-move").select_option("notes")
    moved = page.locator("[data-bsec='notes'] [data-bid='%s']" % bid)
    expect(moved).to_be_visible()
    expect(moved).to_contain_text("source quote: “%s”" % quote)
    expect(moved.locator(".imp-tag")).to_have_text("Must have")
    expect(moved.locator(".b-restore")).to_be_visible()
    moved.locator(".btn-locate").click()
    expect(page.locator("#source-text mark.hl-selected")).to_have_text(quote)
    # filters hide rows on screen only
    page.click(".brief-progress button.chip:has-text('Must have')")
    expect(page.locator("#brief-body .b-item:visible")).to_have_count(1)
    page.click(".brief-progress button.chip:has-text('All')")
    page.fill("#brief-search", "spam protection")
    expect(page.locator("#brief-body .b-item:visible")).to_have_count(1)
    expect(page.locator("#brief-search")).to_be_focused()
    page.fill("#brief-search", "no such words anywhere")
    expect(page.locator("#brief-filter-empty")).to_contain_text("No brief entries match")
    page.fill("#brief-search", "")
    with page.expect_download() as dl:
        export(page, "#btn-download-md")
    md = open(dl.value.path(), encoding="utf-8").read()
    notes = md.split("Additional notes")[1]
    assert "Must have** Contact form with spam protection (edited)" in notes and "Source: “%s”" % quote in notes
    assert "## 1. Project overview" in md  # the export always holds the whole brief
    # restore wording, then undo twice to move it back
    moved.locator(".b-restore").click()
    expect(page.locator("[data-bid='%s'] textarea" % bid)).to_have_value(quote)
    page.click("#btn-undo")
    page.click("#btn-undo")
    expect(page.locator("[data-bsec='features'] [data-bid='%s']" % bid)).to_be_visible()
    # keyboard reorder
    unresolved = page.locator("[data-bsec='unresolved']")
    if unresolved.locator(".b-toggle[aria-expanded='false']").count():
        unresolved.locator(".b-toggle").click()
    deliv = unresolved.locator(".b-item")
    second = deliv.nth(1).get_attribute("data-bid")
    page.locator("[data-bid='%s'] textarea" % second).focus()
    page.keyboard.press("Alt+ArrowUp")
    expect(page.locator("[data-bsec='unresolved'] .b-item").first).to_have_attribute("data-bid", second)
    expect(page.locator("[data-bid='%s'] textarea" % second)).to_be_focused()


def test_pdf_and_word_downloads_and_print_fallback(page):
    analyse_sample(page)
    with page.expect_download() as dl:
        export(page, "#btn-download-pdf")
    assert dl.value.suggested_filename == "briefready-brief.pdf"
    assert open(dl.value.path(), "rb").read(5) == b"%PDF-"
    with page.expect_download() as dl:
        export(page, "#btn-download-docx")
    assert dl.value.suggested_filename == "briefready-brief.docx"
    assert open(dl.value.path(), "rb").read(2) == b"PK"
    # a brief the PDF writer cannot draw falls back to a clean, document-only print of every character
    page.click("#new-analysis")
    confirm(page)
    page.fill("#request-text", "I need a logo for my café. Budget is ₹50,000.")
    page.click("#btn-analyze")
    expect(page.locator("#workspace")).to_be_visible()
    page.evaluate("() => { window.print = () => { window.__printed = document.getElementById('print-doc').textContent; }; }")
    export(page, "#btn-download-pdf")
    page.wait_for_function("() => !!window.__printed")
    printed = page.evaluate("window.__printed")
    assert "₹50,000" in printed and "PROJECT BRIEF" in printed
    expect(page.locator(".toast")).to_contain_text("Save as PDF")


def test_client_presentation_is_read_only_keyboard_driven_and_offline(page):
    analyse_sample(page)
    # one of our own additions and a priority, to see them labelled for the client
    go(page, "brief")
    page.locator("[data-bsec='features'] button:has-text('Add requirement')").click()
    page.locator("[data-bsec='features'] .b-item.user textarea").fill("Newsletter signup")
    page.locator("[data-bsec='features'] .b-item.confirmed .b-importance").first.select_option("must")
    requests = []
    page.on("request", lambda r: requests.append(r.url))
    page.click("#btn-present")
    dialog = page.get_by_role("dialog", name="Client presentation")
    expect(dialog).to_be_visible()
    expect(dialog.locator(".p-title")).to_be_focused()
    expect(dialog.locator(".p-count")).to_contain_text("Slide 1 of")
    assert page.evaluate("() => document.querySelector('main').inert") is True
    # walk forward until the features slide
    for _ in range(12):
        if "Features" in dialog.locator(".p-title").inner_text():
            break
        page.keyboard.press("ArrowRight")
    expect(dialog.locator(".p-title")).to_have_text("Features")
    expect(dialog.locator(".p-item").filter(has_text="contact form")).to_contain_text("You told us")
    expect(dialog.locator(".p-item").filter(has_text="contact form")).to_contain_text("Must have")
    expect(dialog.locator(".p-item.ours")).to_contain_text("Our suggestion")
    expect(dialog.locator(".p-own").first).to_be_hidden()
    dialog.locator(".p-sources").click()
    expect(dialog.locator(".p-own").first).to_be_visible()
    expect(dialog.locator(".p-own").first).to_contain_text("In your words: “")
    page.keyboard.press("End")
    expect(dialog.locator(".p-title")).to_have_text("Next steps")
    expect(dialog.locator(".p-next")).to_be_disabled()
    page.keyboard.press("ArrowLeft")
    expect(dialog.locator(".p-title")).to_contain_text("Questions for you")
    first_q = page.evaluate("() => document.querySelector('.p-questions li').textContent")
    assert first_q and "?" in first_q
    # nothing can be edited in the presentation, and nothing was sent anywhere
    assert dialog.locator("textarea, input, select, [contenteditable]").count() == 0
    assert requests == []
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(page.locator("#btn-present")).to_be_focused()
    assert page.evaluate("() => document.querySelector('main').inert") is False
