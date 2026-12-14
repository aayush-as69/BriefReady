"""Exercise the landing examples and narrow layouts in the real Flask UI."""
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from test_workflow import base_url, browser  # noqa: E402,F401


def test_landing_evidence_demo_and_revision(browser, base_url):  # noqa: F811
    pg = browser.new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    requests = []
    pg.on("request", lambda req: requests.append(req.post_data_json) if req.url.endswith("/api/analyze") else None)
    pg.goto(base_url + "/")
    pg.locator("[data-finding=cost]").press("Enter")
    expect(pg.locator("mark.selected")).to_have_text("flexible budget")
    pg.locator("[data-finding=missing]").press("Space")
    expect(pg.locator("mark.selected")).to_have_count(0)
    expect(pg.locator("#proof-note")).to_contain_text("no acceptance criteria")
    pg.get_by_role("link", name="Explore a sample").click()
    expect(pg.locator("#demo-out .badge-tension").first).to_be_visible()
    pg.locator("[data-s]").first.click()
    expect(pg.locator(".l-res")).to_contain_text("contact form")
    pg.fill("#demo-text", "")
    pg.click("#demo-run")
    expect(pg.locator("#demo-err")).to_be_visible()
    expect(pg.locator("#demo-text")).to_be_focused()
    message = "Please build a website for my cafe with Stripe. Deadline is May 10."
    pg.fill("#demo-text", message)
    expect(pg.locator(".l-res")).to_have_count(0)
    assert all(req["text"] != message for req in requests)
    pg.click("#demo-run")
    expect(pg.locator(".l-res")).to_contain_text("Stripe")
    assert requests[-1] == {"text": message, "use_ai": False}
    for step in pg.locator(".steps summary").all():
        step.press("Enter")
        expect(pg.locator(".steps details[open]")).to_have_count(1)
        image = pg.locator(".steps details[open] img")
        image.scroll_into_view_if_needed()
        image.evaluate("img => img.decode()")
    pg.locator("#apply-example").press("Enter")
    expect(pg.locator("#decision-state")).to_contain_text("May 20")
    pg.locator("#apply-example").press("Enter")
    expect(pg.locator("#decision-state")).to_contain_text("May 10")
    pg.get_by_role("link", name="Create a brief").last.click()
    expect(pg.locator("#request-text")).to_have_value("")
    pg.close()


@pytest.mark.parametrize("width", [360, 390, 768])
def test_narrow_menu_and_history(browser, base_url, width):  # noqa: F811
    pg = browser.new_page(viewport={"width": width, "height": 800}, has_touch=True, reduced_motion="reduce")
    pg.goto(base_url + "/")
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    pg.locator("#nav-toggle").press("Enter")
    expect(pg.locator("#nav-links")).to_be_visible()
    pg.keyboard.press("Tab")
    pg.keyboard.press("Escape")
    expect(pg.locator("#nav-links")).to_be_hidden()
    expect(pg.locator("#nav-toggle")).to_be_focused()
    pg.get_by_role("link", name="Open workspace").tap()
    pg.select_option("#sample-select", "ecommerce")
    pg.click("#btn-analyze")
    expect(pg.locator("#workspace")).to_be_visible()
    expect(pg.locator("#warnings")).not_to_contain_text("null")
    saved = pg.locator("#save-state").bounding_box()
    undo = pg.locator("#btn-undo").bounding_box()
    if saved["y"] + saved["height"] > undo["y"]:
        assert saved["x"] + saved["width"] <= undo["x"]
    pg.click("[data-view-link=history]")
    for tab in ("risk", "audit"):
        pg.click("#htab-" + tab)
        assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    pg.locator(".audit .table-wrap").focus()
    expect(pg.locator(".audit .table-wrap")).to_be_focused()
    pg.locator("#btn-export").tap()
    expect(pg.locator("#export-menu")).to_be_visible()
    for item in pg.locator("#export-menu [role=menuitem]").all():
        rect = item.bounding_box()
        assert 0 <= rect["x"] and rect["x"] + rect["width"] <= width
    pg.keyboard.press("Escape")
    expect(pg.locator("#btn-export")).to_be_focused()
    pg.close()


@pytest.mark.parametrize("width", [390, 1366])
def test_tour_loads_on_demand_and_closes_with_keyboard(browser, base_url, width):  # noqa: F811
    pg = browser.new_page(viewport={"width": width, "height": 800})
    media = []
    pg.on("request", lambda req: media.append(req.url) if "/media/" in req.url else None)
    pg.goto(base_url + "/")
    watch = pg.get_by_role("link", name="Watch demo")
    video = pg.locator("#product-tour video")
    assert not media
    assert not video.get_attribute("src")
    watch.press("Enter")
    expect(pg.get_by_role("dialog", name="BriefReady in 90 seconds")).to_be_visible()
    expect(video).to_have_attribute("src", base_url + watch.get_attribute("href"))
    expect(video.locator("track[kind=captions]")).to_have_attribute("src", "/media/briefready-tour.vtt")
    assert video.bounding_box()["width"] <= width
    if video.evaluate('v => v.canPlayType(\'video/mp4; codecs="avc1.4D401F, mp4a.40.2"\')'):
        expect(video).to_have_js_property("duration", 90)
        expect(video).to_have_js_property("paused", False)
    pg.keyboard.press("Escape")
    expect(video).to_be_hidden()
    expect(video).to_have_js_property("paused", True)
    expect(watch).to_be_focused()
    pg.close()


def test_tour_failure_keeps_live_demo_available(browser, base_url):  # noqa: F811
    pg = browser.new_page()
    pg.route("**/media/*.mp4", lambda route: route.abort())
    pg.goto(base_url + "/")
    pg.locator("#watch-tour").click()
    fallback = pg.get_by_role("link", name="try the live sample")
    expect(fallback).to_be_visible()
    fallback.click()
    expect(pg.locator("#product-tour")).to_be_hidden()
    expect(pg).to_have_url(base_url + "/#demo")
    pg.close()
