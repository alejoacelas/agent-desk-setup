# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""Run with uv run tests/test_options_browser.py. An optional URL tests a deployed docket read-only."""
import sys
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

MODIFIERS = ["Control", "Alt", "Shift", "Meta"]


def hyper(page, chord=None):
    for modifier in MODIFIERS:
        page.keyboard.down(modifier)
    if chord:
        page.keyboard.press(chord)
    for modifier in reversed(MODIFIERS):
        page.keyboard.up(modifier)


def main():
    live = sys.argv[1] if len(sys.argv) > 1 else None
    html = (Path(__file__).resolve().parents[1] / "docket.html").read_text()
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(channel="chrome")
        except Exception:  # no Google Chrome: Playwright's own Chromium
            browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1200, "height": 800})
        # The page only makes Papyrus links on a Mac; pose as one so the test means the same on the server.
        page.add_init_script("Object.defineProperty(Navigator.prototype, 'platform', {get: () => 'MacIntel'});")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        def serve(route):
            if route.request.method != "GET":
                raise AssertionError("A menu test attempted a write")
            path = urlsplit(route.request.url).path
            if live:
                route.continue_()
            elif path == "/docket":
                route.fulfill(body=html, content_type="text/html")
            elif path.endswith("/api/done"):
                route.fulfill(json={"today": "2026-11-21", "items": []})
            elif path.endswith("/api/docket"):
                route.fulfill(json={"date":"2026-11-21","latest":True,"preview":True,"actions":{},
                    "entries":[{"n":1,"title":"Check the field notes","rec":"do",
                                "refs":[{"ref":"systems/desk/Field notes.md","url":"/o?p=systems%2Fdesk%2FField%20notes.md"}]}]})
            else:
                route.fulfill(status=404)

        page.route("**/*", serve)
        page.goto(live or "https://docket.test/docket")
        panel = page.get_by_role("dialog", name="Docket commands")
        heading = page.locator("#h1")
        expect(heading).to_contain_text("Docket")
        before = heading.bounding_box()
        hyper(page)
        expect(panel).to_be_visible()
        assert heading.bounding_box() == before, "Opening the panel moved the page"
        groups = panel.locator(".groups > section:visible")
        assert groups.count() == 5
        boxes = [column.bounding_box() for column in groups.all()]
        assert all(b["x"] - a["x"] - a["width"] >= 20 for a,b in zip(boxes,boxes[1:]))
        hyper(page)
        expect(panel).to_be_hidden()
        hyper(page,"k")
        expect(panel).to_be_hidden()
        hyper(page,"Space")
        expect(panel).to_be_visible()
        page.keyboard.press("/")
        page.keyboard.type("Done history")
        expect(panel.locator("button:visible")).to_have_count(1)
        page.keyboard.press("Enter")
        expect(panel).to_be_hidden()
        expect(heading).to_have_text("Done")
        hyper(page)
        expect(panel.locator("button[data-key=d]")).to_be_hidden()
        panel.locator('button[data-key="1"]').click()
        expect(heading).to_contain_text("Docket")
        page.set_viewport_size({"width": 460, "height": 650})
        hyper(page)
        assert panel.bounding_box()["height"] <= 395
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.keyboard.press("Escape")
        expect(panel).to_be_hidden()
        if not live:
            # Follow a menu command into the chosen item. The native suite checks the OS handoff.
            hyper(page)
            page.keyboard.press("ArrowRight")
            expect(panel).to_be_hidden()
            link = page.get_by_role("link", name="Field notes", exact=True)
            expect(link).to_have_attribute("href", "papyrus://open?path=systems%2Fdesk%2FField%20notes.md")
            expect(page.get_by_role("link",name="Web copy")).to_have_attribute("href","/o?p=systems%2Fdesk%2FField%20notes.md")
        assert not errors, errors
        browser.close()
    print("Passed Hyper tap, release, second tap, spoiled chord, Hyper+Space, search, click, view-specific options, layout and Escape.")


if __name__ == "__main__":
    main()
