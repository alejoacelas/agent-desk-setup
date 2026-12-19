# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""Run with uv run tests/test_touch_browser.py. Taps the docket page's touch targets on a phone-sized
page: the count line's "/ message", the hints' ↵ and Esc, the date picker's arrows and the undo chip.
A preview docket, so nothing is written; tests/test_touch_equivalents.py checks every key statically."""
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

DOCKET = {"date": "2026-11-21", "latest": True, "preview": True, "actions": {},
          "answers": [{"at": "2026-11-21T09:00:00Z", "request": "Draft the reply to [name]",
                       "text": "Drafted the reply to [name].\nStatus: done"}],
          "entries": [{"n": 1, "title": "Check the field notes", "rec": "do", "snooze": "2026-11-28",
                       "refs": [{"ref": "systems/desk/Field notes.md", "url": "/o?p=systems%2Fdesk%2FField%20notes.md"}]}]}


def main():
    html = (Path(__file__).resolve().parents[1] / "docket.html").read_text()
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(channel="chrome")
        except Exception:  # no Google Chrome (the server): Playwright's own Chromium
            browser = pw.chromium.launch()
        page = browser.new_context(viewport={"width": 390, "height": 800}, has_touch=True, is_mobile=True).new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        def serve(route):
            if route.request.method != "GET":
                raise AssertionError("A touch test attempted a write")
            path = urlsplit(route.request.url).path
            if path == "/docket":
                route.fulfill(body=html, content_type="text/html")
            elif path.endswith("/api/docket"):
                route.fulfill(json=DOCKET)
            else:
                route.fulfill(status=404)

        page.route("**/*", serve)
        page.goto("https://docket.test/docket")
        prompt, box = page.locator("#prompt"), page.locator("#prompt textarea")

        # "/ message" in the count line opens the box and its answers strip, as / does.
        page.locator("#sub a[data-msg]").tap()
        expect(prompt).to_be_visible()
        expect(box).to_be_focused()
        expect(page.locator("#answers .ans")).to_contain_text("Drafted the reply to [name]")
        page.locator("#prompt a[data-press=Escape]").tap()
        expect(prompt).to_be_hidden()
        page.locator("#sub a[data-msg]").tap()
        box.fill("Queue the field notes for Friday")
        page.locator("#prompt a[data-press=Enter]").tap()
        expect(prompt).to_be_hidden()
        expect(page.locator("#toast")).to_have_text("Preview: messages aren't sent")

        # The date picker's arrows, Esc and a tapped day; then the undo chip.
        page.locator("li.item").tap()
        page.get_by_role("button", name="pick a date (S)").tap()
        selected = page.locator(".picker td.sel")
        first = selected.get_attribute("data-day")
        page.locator('.picker a[data-press="ArrowRight"]').tap()
        expect(selected).not_to_have_attribute("data-day", first)
        page.locator('.picker a[data-press="Escape"]').tap()
        expect(page.locator(".picker")).to_have_count(0)
        page.locator("button[data-act=go]").tap()
        chip = page.locator("li.item [data-undo]")
        expect(chip).to_contain_text("undo (u)")
        chip.tap()
        expect(chip).to_have_count(0)
        assert not errors, errors
        browser.close()
    print("Passed taps on / message, ↵ send, Esc cancel, the picker's arrow and Esc, and the undo chip.")


if __name__ == "__main__":
    main()
