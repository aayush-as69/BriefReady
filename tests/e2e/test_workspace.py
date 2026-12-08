"""The redesigned workspace: views, per-requirement history, question groups, conflicts, undo and shortcuts."""
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402
from test_workflow import analyse_sample, base_url, browser, confirm, go, page  # noqa: E402,F401  (shared fixtures)


def brief_values(page):
    return page.evaluate("[...document.querySelectorAll('#brief-body textarea')].map(t => t.value).join('|')")


def apply_sample_reply(page):
    go(page, "reply")
    page.click("#btn-sample-reply")
    page.click("#btn-apply-reply")
    page.click("#btn-confirm-reply")
    expect(page.locator("#changes-list")).to_be_visible()


def test_views_are_routed_from_the_sidebar_and_keyboard(page):
    expect(page.locator("[data-view-link='brief']")).to_be_disabled()  # nothing to show before an analysis
    analyse_sample(page)
    expect(page.locator("#analysis-title")).to_be_focused()
    expect(page.locator("[data-view-link='analysis']")).to_have_attribute("aria-current", "page")
    expect(page.locator("[data-view-link='questions'] .nav-count")).not_to_have_text("")
    page.locator("body").focus()
    page.keyboard.press("g")
    page.keyboard.press("b")
    expect(page.locator("#view-brief")).to_be_visible()
    expect(page.locator("#view-analysis")).to_be_hidden()
    page.keyboard.press("?")
    dialog = page.get_by_role("dialog", name="Keyboard shortcuts")
    expect(dialog).to_be_visible()
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    page.keyboard.press("/")
    expect(page.locator("#brief-search")).to_be_focused()


def test_save_indicator_tells_the_truth_about_storage(page):
    analyse_sample(page)
    expect(page.locator("#save-state")).to_contain_text("Not saved")
    go(page, "intake")
    page.check("#draft-consent")
    expect(page.locator("#save-state")).to_contain_text("Saved locally", timeout=5000)
    expect(page.locator("#save-state")).to_have_attribute("data-state", "ok")


def test_each_requirement_keeps_its_own_history_and_user_edits_are_never_called_client_approved(page):
    analyse_sample(page)
    go(page, "brief")
    row = page.locator("[data-bsec='deliverables'] .b-item").first
    bid = row.get_attribute("data-bid")
    row.locator("textarea").fill("website (my wording)")
    row.locator("textarea").blur()  # an editing session is logged once, when the field is left
    row = page.locator("[data-bid='%s']" % bid)
    expect(row.locator(".b-history")).to_have_text("1 change")
    expect(row).to_contain_text("Edited by you")
    apply_sample_reply(page)
    go(page, "history")
    summary = page.locator("#history-body")
    expect(summary).to_contain_text("1 change made by you")
    page.click("#history-all")
    mine = page.locator(".history-item").filter(has_text="website (my wording)")
    expect(mine.locator(".tl-you")).to_contain_text("edited by you")
    expect(mine.locator(".tl-client")).to_have_count(0)  # the client never approved this wording
    reply_item = page.locator(".history-item").filter(has_text="$600")
    expect(reply_item.locator(".tl-client")).to_contain_text("client reply 1")
    # the evidence inspector shows the same history for the selected requirement
    mine.get_by_role("button", name="Open in the brief").click()
    expect(page.locator("#view-brief")).to_be_visible()
    page.locator("[data-bid='%s'] .b-history" % bid).click()
    expect(page.locator("#inspector")).to_contain_text("History of this requirement")
    expect(page.locator("#inspector .tl-you")).to_contain_text("edited by you")


def test_one_undo_reverts_a_whole_client_reply(page):
    analyse_sample(page)
    apply_sample_reply(page)
    go(page, "brief")
    assert "$600" in brief_values(page)
    page.click("#btn-undo")
    assert "$600" not in brief_values(page)
    expect(page.locator(".doc-tab")).to_have_count(0)  # back to the original request only
    page.click("#btn-redo")
    assert "$600" in brief_values(page)


def test_questions_are_grouped_reordered_and_answered_by_the_reply(page):
    analyse_sample(page)
    go(page, "questions")
    groups = page.locator("#questions-body .q-group .group-name").all_inner_texts()
    assert groups and len(groups) == len(set(groups))
    first, second = page.locator(".q-item").nth(0), page.locator(".q-item").nth(1)
    a, b = first.get_attribute("data-qid"), second.get_attribute("data-qid")
    if first.evaluate("e => e.parentElement === e.nextElementSibling?.parentElement"):
        page.locator("[data-qid='%s'] textarea" % a).focus()
        page.keyboard.press("Alt+ArrowDown")
        expect(page.locator(".q-item").nth(1)).to_have_attribute("data-qid", a)
        expect(page.locator(".q-item").nth(0)).to_have_attribute("data-qid", b)
        expect(page.locator("[data-qid='%s'] textarea" % a)).to_be_focused()
    open_before = page.locator(".q-item:not(.answered)").count()
    page.locator(".q-item").first.get_by_role("button", name="Mark answered").click()
    expect(page.locator(".q-item:not(.answered)")).to_have_count(open_before - 1)
    expect(page.locator("#questions-body")).to_contain_text("Marked answered by you")
    apply_sample_reply(page)
    go(page, "questions")
    expect(page.locator("#questions-body")).to_contain_text("Answered in client reply 1")


def test_conflicts_can_be_resolved_ignored_and_undone(page):
    page.select_option("#sample-select", "contradictory")
    page.click("#btn-analyze")
    tension = page.locator("#tensions-body .item.tension").first
    expect(tension).to_be_visible()
    tension.get_by_role("button", name="Mark resolved").click()
    expect(page.locator("#tensions-body")).to_contain_text("Marked resolved by you")
    page.click("#btn-undo")
    expect(page.locator("#tensions-body .item.tension").first.get_by_role("button", name="Mark resolved")).to_be_visible()


def test_selecting_an_item_explains_it_in_the_evidence_inspector(page):
    analyse_sample(page)
    page.locator(".item.unclear .item-main").first.click()
    inspector = page.locator("#inspector")
    expect(inspector).to_contain_text("Characters")
    expect(inspector).to_contain_text("Why it is classified this way")
    expect(inspector).to_contain_text("Ask the client")
    expect(page.locator("#source-text mark.hl-selected")).to_have_count(1)
    inspector.get_by_role("button", name="Open in the brief").click()
    expect(page.locator("#view-brief")).to_be_visible()
