"""Accessibility and keyboard tests in a real browser (Playwright + Chromium).

* axe-core scans every main state of the app (WCAG 2.x A/AA rules plus best practices). axe-core is a
  test-only tool: it is loaded from a local copy (``npm i axe-core`` in this repo, or AXE_CORE_PATH),
  never from the network, and the scan is skipped with a clear reason when it is not installed.
* Keyboard-only journeys: skip link, paste and analyse, focus placement, brief editing, the email panel,
  presentation mode, no keyboard traps, visible focus on every tab stop.
* Reflow at 320 CSS pixels, reduced motion, live announcements.
"""
import os

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from test_workflow import WEBSITE, analyse_sample, base_url, browser, page  # noqa: E402,F401  (shared fixtures)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _axe_source():
    candidates = [os.environ.get("AXE_CORE_PATH", ""), os.path.join(ROOT, "node_modules", "axe-core", "axe.min.js")]
    candidates += [os.path.join(p, "axe-core", "axe.min.js") for p in os.environ.get("NODE_PATH", "").split(os.pathsep) if p]
    for path in candidates:
        if path and os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                return fh.read()
    return None


AXE = _axe_source()


@pytest.fixture()
def axe_page(browser, base_url):  # noqa: F811
    if not AXE:
        pytest.skip("axe-core is not installed (npm i axe-core, or set AXE_CORE_PATH)")
    # The app's CSP rightly refuses injected scripts; this test context bypasses it only to load axe.
    ctx = browser.new_context(bypass_csp=True, viewport={"width": 1366, "height": 900}, permissions=["clipboard-read", "clipboard-write"])
    pg = ctx.new_page()
    pg.on("dialog", lambda d: d.accept())
    pg.base = base_url
    yield pg
    ctx.close()


def violations(pg):
    pg.add_script_tag(content=AXE)
    # Wait for open/fade animations to finish: contrast measured mid-fade is a false (and flaky) violation.
    return pg.evaluate("""async () => (await Promise.all(document.getAnimations().filter(a => a.effect && a.effect.getTiming().iterations !== Infinity).map(a => a.finished.catch(() => null))),
        (await axe.run(document, {resultTypes: ['violations']})).violations)
        .map(v => `${v.impact} ${v.id}: ${v.help} -> ${v.nodes.slice(0, 3).map(n => n.target.join(' ')).join(' | ')}`)""")


def test_axe_finds_no_violations_in_any_main_state(axe_page):
    pg, seen = axe_page, {}
    pg.goto(pg.base + "/")
    seen["landing"] = violations(pg)
    pg.goto(pg.base + "/app")
    seen["empty"] = violations(pg)
    pg.click("#btn-analyze")
    seen["empty submit error"] = violations(pg)
    pg.check("#draft-consent")
    pg.select_option("#sample-select", "website")
    pg.click("#btn-analyze")
    expect(pg.locator("#workspace")).to_be_visible()
    pg.wait_for_timeout(500)
    seen["analysed"] = violations(pg)
    pg.click("[data-view-link='questions']")
    pg.click("#btn-email")
    expect(pg.locator("#email-panel")).to_be_visible()
    seen["email panel"] = violations(pg)
    pg.click("[data-view-link='brief']")
    seen["brief editor"] = violations(pg)
    pg.fill("#brief-search", "no such entry")
    seen["brief search, no results"] = violations(pg)
    pg.fill("#brief-search", "")
    pg.click("[data-view-link='reply']")
    pg.click("#btn-sample-reply")
    pg.click("#btn-apply-reply")
    expect(pg.locator("#btn-confirm-reply")).to_be_visible()
    seen["reply preview"] = violations(pg)
    pg.click("#btn-confirm-reply")
    pg.wait_for_timeout(300)
    seen["reply applied"] = violations(pg)
    pg.click("[data-view-link='history']")
    seen["history and change log"] = violations(pg)
    for tab in ("timeline", "risk", "audit"):
        pg.click("#htab-" + tab)
        seen["history: " + tab] = violations(pg)
    pg.click("#htab-requirements")
    pg.click("[data-view-link='brief']")
    pg.locator("[data-bsec='deliverables'] .b-ack").first.click()
    seen["sign-off dialog"] = violations(pg)
    pg.keyboard.press("Escape")
    pg.click("#btn-projects")
    seen["projects dialog"] = violations(pg)
    pg.keyboard.press("Escape")
    pg.click("[data-view-link='history']")
    pg.click("#btn-export")
    seen["export menu"] = violations(pg)
    pg.keyboard.press("Escape")
    pg.click("#btn-present")
    expect(pg.locator("#presentation")).to_be_visible()
    seen["presentation"] = violations(pg)
    pg.keyboard.press("Escape")
    pg.click("#new-analysis")
    expect(pg.locator("#dlg-confirm")).to_be_visible()
    seen["confirm dialog"] = violations(pg)
    pg.click("#dlg-confirm")
    pg.select_option("#sample-select", "contradictory")
    pg.click("#btn-analyze")
    expect(pg.locator("#sec-tensions")).to_be_visible()
    pg.wait_for_timeout(500)
    seen["contradictions"] = violations(pg)
    pg.set_viewport_size({"width": 360, "height": 740})
    pg.wait_for_timeout(300)
    seen["phone width"] = violations(pg)
    pg.locator(".item .item-main").first.click()
    expect(pg.locator("#evidence-rail")).to_be_visible()
    seen["phone evidence sheet"] = violations(pg)
    bad = {k: v for k, v in seen.items() if v}
    assert not bad, bad


def test_skip_link_and_keyboard_only_analysis(page):
    page.keyboard.press("Tab")
    expect(page.locator(".skip-link")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#main")).to_be_focused()
    page.locator("#request-text").focus()
    page.keyboard.type("I need a logo for my cafe by 3 March 2027. Budget $400.")
    for _ in range(12):  # Tab forward to the Analyse button, never via the mouse
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.id") == "btn-analyze":
            break
    expect(page.locator("#btn-analyze")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#workspace")).to_be_visible()
    # focus moves to the results heading, so keyboard and screen-reader users land on them
    expect(page.locator("#analysis-title")).to_be_focused()


def test_no_keyboard_trap_and_focus_is_always_visible(page):
    analyse_sample(page)
    page.locator("#main").focus()
    seen, invisible = [], []
    reached_end = False
    for _ in range(300):
        page.keyboard.press("Tab")
        info = page.evaluate("""() => { const e = document.activeElement, s = getComputedStyle(e);
            if (!e.dataset.tabSeen) e.dataset.tabSeen = String(window.__tabN = (window.__tabN || 0) + 1);
            return { id: e.dataset.tabSeen, tag: e.tagName, label: (e.id || e.getAttribute('aria-label') || e.textContent || '').trim().slice(0, 40),
                     visible: (s.outlineStyle !== 'none' && s.outlineWidth !== '0px') || s.boxShadow !== 'none' }; }""")
        if info["tag"] == "BODY":
            reached_end = True
            break
        seen.append(info["id"])
        if not info["visible"]:
            invisible.append(info["label"])
    assert len(set(seen)) > 40, "too few distinct tab stops: %d" % len(set(seen))
    assert reached_end, "Tab never left the page: %d stops" % len(seen)
    # a trap would bring focus back to the same control again and again
    assert all(seen.count(k) == 1 for k in set(seen)), "focus returned to an earlier control: %s" % seen
    assert not invisible, invisible
    positive = page.evaluate("() => [...document.querySelectorAll('[tabindex]')].filter(e => e.tabIndex > 0).map(e => e.outerHTML.slice(0, 80))")
    assert positive == []


def test_brief_and_email_work_from_the_keyboard(page):
    analyse_sample(page)
    page.click("[data-view-link='brief']")
    row = page.locator("[data-bsec='unresolved']")
    if row.locator(".b-toggle[aria-expanded='false']").count():
        row.locator(".b-toggle").focus()
        page.keyboard.press("Enter")
    expect(row.locator(".b-toggle")).to_have_attribute("aria-expanded", "true")
    first = row.locator(".b-item textarea").first
    first.focus()
    page.keyboard.press("Control+End")
    page.keyboard.type(" (checked)")
    page.keyboard.press("Alt+ArrowDown")
    expect(row.locator(".b-item").nth(1).locator("textarea")).to_be_focused()
    # email: open, edit, close, and focus returns to the button that opened it
    page.click("[data-view-link='questions']")
    page.locator("#btn-email").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#email-subject")).to_be_focused()
    expect(page.locator("#btn-email")).to_have_attribute("aria-expanded", "true")
    close = page.locator("#email-panel button:has-text('Close')")
    close.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#btn-email")).to_be_focused()
    expect(page.locator("#btn-email")).to_have_attribute("aria-expanded", "false")


def test_presentation_traps_focus_inside_and_restores_it(page):
    analyse_sample(page)
    page.locator("#btn-present").focus()
    page.keyboard.press("Enter")
    dialog = page.locator("#presentation")
    expect(dialog).to_be_visible()
    for _ in range(12):  # Tab only ever moves between the presentation's own controls
        page.keyboard.press("Tab")
        assert page.evaluate("() => !!document.activeElement.closest('#presentation')")
    for _ in range(6):
        page.keyboard.press("Shift+Tab")
        assert page.evaluate("() => !!document.activeElement.closest('#presentation')")
    page.keyboard.press("Escape")
    expect(page.locator("#btn-present")).to_be_focused()


def test_reflows_at_320_pixels_without_horizontal_scrolling(browser, base_url):  # noqa: F811
    ctx = browser.new_context(viewport={"width": 320, "height": 640})
    pg = ctx.new_page()
    pg.goto(base_url + "/app")
    pg.select_option("#sample-select", "website")
    pg.click("#btn-analyze")
    expect(pg.locator("#workspace")).to_be_visible()
    pg.wait_for_timeout(500)
    pg.click("[data-view-link='questions']")
    pg.click("#btn-email")
    overflow = """() => [document.documentElement.scrollWidth, [...document.querySelectorAll('main *, #presentation *')].filter(e => {
        const r = e.getBoundingClientRect(); return r.width > 0 && r.right > innerWidth + 1 && !e.closest('.table-wrap, pre');
      }).slice(0, 5).map(e => e.outerHTML.slice(0, 90))]"""
    workspace = pg.evaluate(overflow)
    pg.click("#btn-present")
    presentation = pg.evaluate(overflow)
    ctx.close()
    for width, wide in (workspace, presentation):
        assert width <= 321 and not wide, (width, wide)


def test_reduced_motion_turns_off_animation(browser, base_url):  # noqa: F811
    ctx = browser.new_context(reduced_motion="reduce")
    pg = ctx.new_page()
    pg.goto(base_url + "/app")
    durations = pg.evaluate("() => [...document.querySelectorAll('.btn, .toast, .chip')].map(e => getComputedStyle(e).transitionDuration)")
    ctx.close()
    assert durations and all(d in ("0s", "") for d in durations), durations


def test_results_and_errors_are_announced(page):
    page.click("#btn-analyze")  # empty request
    err = page.locator("#input-error, [role='alert']").first
    expect(err).to_contain_text("box is empty")
    assert page.locator("#toast").get_attribute("aria-live") == "polite"
    analyse_sample(page)
    page.locator("#btn-export").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#export-menu")).to_be_visible()
    page.locator("#btn-download-md").focus()
    with page.expect_download():
        page.keyboard.press("Enter")
    expect(page.locator("#toast[role='status']")).to_contain_text("Downloaded")
