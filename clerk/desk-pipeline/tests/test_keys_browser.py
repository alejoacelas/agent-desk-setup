# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""Run with uv run tests/test_keys_browser.py. Presses the docket page's keys against a canned docket and a
stand-in for the deputy's runner: f, r, Space, the keys that left (j k c 1-4 Tab), the sudo prefix in both
boxes, o on prepared drafts, u on a handed-over entry, and the Recurring view's deputy requests. Writes go
to an in-memory copy of the page's actions; nothing leaves the browser. Then every key the page lists in its
menu and hints, with S pressed under left Shift, right Shift, Caps Lock and Caps Lock + Shift, and the key
trace (?keys=debug, Hyper menu K) that names each key's handler."""
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from playwright.sync_api import sync_playwright, expect

RUNNER = "https://agent-server.example.ts.net:8443"
GMAIL = "https://mail.google.com/mail/?authuser=a@example.com#all?compose=x"
ENTRIES = [
    {"n": 1, "title": "Install poppler", "why": "the PDF job fails", "action": "install poppler-utils", "rec": "do", "by": "agent",
     "detail": "D" * 700, "section": "today", "refs": [{"ref": "systems/desk/generated/a.md", "url": "/o?p=systems%2Fdesk%2Fgenerated%2Fa.md"}]},
    {"n": 2, "title": "Skim the prep", "action": "skim the prep before 11:00", "rec": "do", "by": "you", "section": "today",
     "refs": [{"ref": "mail:t1", "url": "https://mail.google.com/t1"}]},
    {"n": 3, "title": "Send the mail", "action": "send the draft", "rec": "do", "by": "deputy", "section": "today",
     "send": {"via": "gmail", "url": GMAIL}, "refs": [{"ref": "systems/desk/generated/c.md", "url": "/o?p=systems%2Fdesk%2Fgenerated%2Fc.md"}]},
    {"n": 4, "title": "Send the Slack reply", "action": "send the draft", "rec": "do", "by": "deputy", "section": "today",
     "send": {"via": "slack", "team": "T1", "channel": "C1", "thread_ts": "1795188579.129519",
              "workspace_url": "https://x.slack.com", "text": "the draft text"},
     "refs": [{"ref": "systems/desk/generated/d.md", "url": "/o?p=systems%2Fdesk%2Fgenerated%2Fd.md"}]},
    {"n": 5, "title": "Old chaser", "action": "drop it", "rec": "skip", "by": "agent", "section": "week", "refs": [{"ref": "mail:t5"}]},
    {"n": 6, "title": "Renewal", "action": "look again", "rec": "defer", "snooze": "2026-12-01", "by": "agent", "section": "week",
     "refs": [{"ref": "mail:t6"}]},
    {"n": 7, "title": "From an older docket", "action": "do it", "rec": "do", "section": "week", "refs": [{"ref": "mail:t7"}]},
]
RECURRING = [{"id": "rec1", "text": "Send the weekly numbers to Sam\nfrom the sheet", "every": "weekly", "at": "09:00",
              "created": "2026-11-16T09:00:00+00:00", "last_run": "2026-11-23T09:00:02+00:00"}]
PANEL = """<!doctype html><body tabindex="0">panel<script>
document.addEventListener("keydown", e => {
  const q = new URLSearchParams(location.search);
  if (e.key === "Enter") parent.postMessage(q.get("revoke") ? {deputy: "revoked", id: q.get("revoke")} : {deputy: "started", id: "run-9"}, "*");
  if (e.key === "Escape") parent.postMessage({deputy: "cancelled"}, "*");
});
</script></body>"""
MODIFIERS = ["Control", "Alt", "Shift", "Meta"]


def main():
    html = (Path(__file__).resolve().parents[1] / "docket.html").read_text()
    assert f'const RUNNER = "{RUNNER}"' in html
    state = {"actions": {}, "posts": [], "confirms": [], "recurring": RECURRING, "runner_up": True, "days": []}
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(channel="chrome")
        except Exception:
            browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1200, "height": 900})
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        # window.open and the clipboard are recorded, not used: the test must not touch the machine's clipboard.
        page.add_init_script("window.OPENED = []; window.open = u => { window.OPENED.push(u); return null; };"
                             "window.COPIED = []; if (navigator.clipboard) navigator.clipboard.writeText = t => { window.COPIED.push(t); return Promise.resolve(); };")

        def serve(route):
            url = urlsplit(route.request.url)
            if route.request.url.startswith(RUNNER):
                if not state["runner_up"]:
                    return route.abort()
                if url.path == "/recurring":
                    return route.fulfill(json=state["recurring"], headers={"Access-Control-Allow-Origin": "*"})
                state["confirms"].append({k: v[0] for k, v in parse_qs(url.query, keep_blank_values=True).items()})
                return route.fulfill(body=PANEL, content_type="text/html")
            if url.path == "/docket":
                route.fulfill(body=html, content_type="text/html")
            elif url.path.endswith("/api/docket"):
                state["days"].append(parse_qs(url.query).get("d", [""])[0])
                route.fulfill(json={"name": "2026-11-21-test", "date": "2026-11-21", "latest": False, "test": True,
                                    "prev": "2026-11-20-test", "next": "2026-11-22-test",
                                    "actions": state["actions"], "answers": [], "entries": ENTRIES})
            elif url.path.endswith("/api/sources"):
                route.fulfill(json={"today": "2026-11-21", "sources": [{"slug": "mail", "title": "Mail", "type": "stream", "body": ""}]})
            elif url.path.endswith("/api/done"):
                route.fulfill(json={"today": "2026-11-21", "items": []})
            elif url.path.endswith("/api/act"):
                body = json.loads(route.request.post_data)
                state["posts"].append(body)
                mine = state["actions"].setdefault(str(body["n"]), [])
                if body["action"] == "undo":
                    mine.pop()
                else:
                    mine.append({**body, "status": "queued", "at": "2026-11-21T09:00:00+00:00"})
                route.fulfill(json={"ok": True, "actions": state["actions"]})
            else:
                route.fulfill(status=404)

        page.route("**/*", serve)
        page.goto("https://agent-server.example.ts.net/docket?d=2026-11-21-test")
        toast, frame = page.locator("#toast"), page.locator("#deputy iframe")
        chip = lambda n: page.locator(f'li.item[data-n="{n}"] .chip')  # noqa: E731
        focused = lambda: page.locator("li.item.focus").get_attribute("data-n")  # noqa: E731
        key = page.keyboard.press

        def posted(want):
            """Wait for the page's latest write to be `want` (a whole body, or just its action)."""
            for _ in range(60):
                got = state["posts"][-1] if state["posts"] else None
                if got is not None and (got == want or got["action"] == want):
                    return
                page.wait_for_timeout(50)
            raise AssertionError(f"expected {want}, last write was {got}")

        def panel():
            """The runner's panel is loaded and has the focus, so the next key lands in it."""
            expect(page.frame_locator("#deputy iframe").locator("body")).to_have_text("panel")
            expect(frame).to_be_focused()

        def hyper(then=None):
            for m in MODIFIERS:
                page.keyboard.down(m)
            for m in reversed(MODIFIERS):
                page.keyboard.up(m)
            if then:
                key(then)

        # The chip says what f does.
        for n, text in ((1, "approve · f"), (2, "needs you · f"), (3, "approve for deputy · f"), (5, "skip · f"), (6, "snooze to Tue 1 Dec · f"), (7, "do")):
            expect(chip(n)).to_have_text(text)

        # Keys that left do nothing as bare keys; Space does nothing.
        expect(page.locator("li.item.focus")).to_have_attribute("data-n", "1")
        for k in ("j", "k", "c", "1", "2", "3", "4", "Tab", "Space"):
            key(k)
        assert focused() == "1" and "Docket ·" in page.locator("#h1").inner_text() and not state["posts"], state["posts"]

        # f on an agent entry queues go; u undoes it.
        key("f")
        posted({"d": "2026-11-21-test", "n": 1, "action": "go"})
        expect(chip(1)).to_have_text("agent doing it · undo (u)")
        key("ArrowUp")
        key("u")
        posted("undo")
        expect(chip(1)).to_have_text("approve · f")

        # f on one that needs him: the deputy's panel for his Mac, asked to set up his part; nothing queued here.
        key("ArrowDown")
        posts = len(state["posts"])
        key("f")
        expect(frame).to_have_count(1)
        src = frame.get_attribute("src")
        assert "where=mac" in src and "walks" not in src and "fewest" in src, src
        page.locator("#deputy [data-close]").click()
        expect(frame).to_have_count(0)
        assert len(state["posts"]) == posts and focused() == "2"

        # r opens the runner's panel with the entry; the panel has the focus; Escape there cancels.
        key("ArrowUp")
        key("r")
        panel()
        c = state["confirms"][-1]
        assert c["d"] == "2026-11-21-test" and c["n"] == "1", c
        assert c["text"] == ("Docket entry 1: Install poppler\nWhy: the PDF job fails\nRecommended action: install poppler-utils\n"
                             "Detail: " + "D" * 600 + "…\nFiles: systems/desk/generated/a.md\n\nCarry out the recommended action."), c["text"]
        key("Escape")
        expect(frame).to_have_count(0)
        expect(toast).to_have_text("Cancelled: nothing was handed over")
        assert len(state["posts"]) == posts
        key("ArrowDown")  # the page has the keys again
        assert focused() == "2"

        # Enter in the panel starts it: the entry shows as with the deputy, and u explains.
        key("ArrowUp")
        key("r")
        panel()
        key("Enter")
        expect(frame).to_have_count(0)
        posted({"d": "2026-11-21-test", "n": 1, "action": "deputy", "run": "run-9"})
        expect(chip(1)).to_have_text("with the deputy")
        page.locator('li.item[data-n="1"] .t').click()
        key("u")
        expect(toast).to_contain_text("A deputy run can't be undone from the page")
        assert state["posts"][-1]["action"] == "deputy"
        page.reload()  # kept across reloads
        expect(chip(1)).to_have_text("with the deputy")

        # sudo in the instruction box: the panel with the entry and the instruction, no agent instruction queued.
        key("ArrowDown")
        key("Enter")
        page.keyboard.type("sudo send it to Sam too")
        key("Enter")
        panel()
        c = state["confirms"][-1]
        assert c["n"] == "2" and c["text"].startswith("Docket entry 2: Skim the prep\n") and c["text"].endswith(
            "\n\nAlejo's instruction: send it to Sam too"), c
        key("Escape")
        expect(frame).to_have_count(0)
        assert state["posts"][-1]["action"] == "deputy"
        # Without the prefix it is an agent instruction.
        key("Enter")
        page.keyboard.type("draft a shorter one")
        key("Enter")
        posted({"d": "2026-11-21-test", "n": 2, "action": "instruct", "text": "draft a shorter one"})
        expect(page.locator("li.item.focus")).to_have_attribute("data-n", "2")  # stays, ready for r

        # sudo in the / box: the panel with that text alone.
        key("/")
        page.keyboard.type("sudo restart the recorder")
        key("Enter")
        panel()
        assert state["confirms"][-1] == {"d": "2026-11-21-test", "n": "", "text": "restart the recorder"}, state["confirms"][-1]
        key("Enter")
        expect(toast).to_contain_text("Handed to the deputy")
        assert state["posts"][-1]["action"] == "instruct"  # a message leaves no record on an entry

        # A panel that never loads can still be closed from the page.
        state["runner_up"] = False
        page.locator('li.item[data-n="3"] .t').click()
        key("ArrowLeft")
        key("r")
        expect(frame).to_have_count(1)
        page.locator("#deputy [data-close]").click()
        expect(frame).to_have_count(0)
        state["runner_up"] = True

        # o on a prepared draft: Gmail opens the draft; Slack copies the text and opens the thread.
        key("o")
        assert page.evaluate("OPENED") == [GMAIL]
        expect(chip(3)).to_have_text("approve for deputy · f")
        posts = len(state["posts"])
        key("f")  # f on a deputy entry opens the deputy's panel and posts nothing to the page
        expect(frame).to_have_count(1)
        assert "where=server" in frame.get_attribute("src")
        page.locator("#deputy [data-close]").click()
        expect(frame).to_have_count(0)
        assert len(state["posts"]) == posts
        key("ArrowDown")
        page.evaluate("Object.defineProperty(navigator, 'platform', {get: () => 'Linux', configurable: true})")  # the web link, which window.open records
        key("o")
        expect(toast).to_have_text("Draft copied: paste and send")
        assert page.evaluate("COPIED") == ["the draft text"]
        assert page.evaluate("OPENED")[-1] == "https://x.slack.com/archives/C1/p1795188579129519"
        # A copy that never settles doesn't hold up opening Slack, and the toast says the text wasn't copied.
        page.evaluate("navigator.clipboard.writeText = () => new Promise(() => {}); 0")
        key("o")
        expect(toast).to_have_text("Couldn't copy the draft: copy it from the entry's detail (→)")
        assert len(page.evaluate("OPENED")) == 3
        key("ArrowRight")
        expect(page.locator('li.item[data-n="4"] .detail')).to_contain_text("the draft text")
        key("ArrowLeft")
        page.evaluate("Object.defineProperty(navigator, 'platform', {get: () => 'MacIntel'})")
        assert page.evaluate("slackLink(D.entries[3].send)") == "slack://channel?team=T1&id=C1&message=1795188579.129519"
        # On the others o opens the document, as before.
        key("ArrowDown")
        key("ArrowDown")
        key("ArrowDown")
        assert focused() == "7"
        key("o")
        assert len(page.evaluate("OPENED")) == 3  # mail:t7 has no link
        expect(toast).to_have_text("Nothing to open")
        # An entry from before `by`: f acts as go.
        key("f")
        posted({"d": "2026-11-21-test", "n": 7, "action": "go"})
        expect(chip(7)).to_have_text("agent doing it · undo (u)")

        # The Hyper menu still runs the docket-wide commands, by their key while it is open.
        hyper("c")
        expect(toast).to_contain_text("Cleared")
        hyper("c")
        expect(toast).to_contain_text("Showing")
        hyper("Tab")
        expect(page.locator("#h1")).to_have_text("Done")
        key("Escape")
        expect(page.locator("#h1")).to_contain_text("Docket")
        hyper()
        labels = page.locator("#options button:visible").all_inner_texts()
        for want in ("Approve: the agent does it", "I did this myself", "Approve for the deputy (can send)", "Skip: drop it", "Tell the agent what to do"):
            assert any(want in l for l in labels), (want, labels)
        key("2")

        # Recurring: the deputy's requests, with Revoke; x on the row opens the revoke panel.
        expect(page.locator("#h1")).to_have_text("Recurring")
        row = page.locator("li.item", has_text="Send the weekly numbers to Sam")
        expect(row).to_contain_text("every Monday at 09:00")
        expect(row).to_contain_text("last run")
        key("ArrowDown")
        expect(row).to_have_class("item src focus")
        key("x")
        panel()
        assert state["confirms"][-1] == {"revoke": "rec1"}
        key("Escape")
        expect(frame).to_have_count(0)
        expect(row).to_have_count(1)
        row.get_by_role("button", name="Revoke (x)").click()
        panel()
        state["recurring"] = []
        key("Enter")
        expect(toast).to_have_text("Revoked: it won't run again")
        expect(row).to_have_count(0)
        expect(page.locator("#list")).to_contain_text("None. The deputy's panel offers")
        # Escape leaves the view; a runner that doesn't answer is said in the section.
        key("Escape")
        expect(page.locator("#h1")).to_contain_text("Docket")
        state["runner_up"] = False
        hyper("2")
        expect(page.locator("#list")).to_contain_text("Couldn't load the deputy's recurring requests: the runner didn't answer")
        state["runner_up"] = True

        # Every key the page lists, on a fresh docket with the key trace on (?keys=debug).
        state["actions"], state["posts"] = {}, []
        page.goto("https://agent-server.example.ts.net/docket?d=2026-11-21-test&keys=debug")
        log, picker = page.locator("#keylog"), page.locator(".picker")
        expect(log).to_be_visible()
        expect(page.locator("li.item.focus")).to_have_attribute("data-n", "1")
        trace = lambda: log.inner_text().splitlines()  # noqa: E731

        def traced(want):
            expect(log).to_contain_text(want)

        # S opens the picker whatever produced it: left Shift, right Shift, Caps Lock, Caps Lock with Shift.
        def shift_s(side):
            page.keyboard.down(side)
            key("KeyS")
            page.keyboard.up(side)

        def dispatched(k, shift, side=None):
            """A keydown as a remapper or another layout sends it, which the keyboard API can't produce."""
            page.evaluate("""([k, shift, side]) => {
              const t = document.activeElement || document.body;
              if (side) t.dispatchEvent(new KeyboardEvent("keydown", {key: "Shift", code: side, location: side === "ShiftRight" ? 2 : 1, shiftKey: true, bubbles: true}));
              t.dispatchEvent(new KeyboardEvent("keydown", {key: k, code: "KeyS", shiftKey: shift, bubbles: true, cancelable: true}));
            }""", [k, shift, side])

        S = "page keys: entry 1 → date picker"
        for press, lines in (
                (lambda: shift_s("ShiftLeft"), ['key="Shift" code=ShiftLeft loc=1 +shift on body → a modifier: nothing yet', f'key="S" code=KeyS loc=0 +shift on body → {S}']),
                (lambda: shift_s("ShiftRight"), ['key="Shift" code=ShiftRight loc=2 +shift on body → a modifier: nothing yet', f'key="S" code=KeyS loc=0 +shift on body → {S}']),
                (lambda: dispatched("S", True, "ShiftRight"), ['key="Shift" code=ShiftRight loc=2 +shift on body', f'key="S" code=KeyS loc=0 +shift on body → {S}']),
                (lambda: dispatched("S", True, "ShiftLeft"), ['key="Shift" code=ShiftLeft loc=1 +shift on body', f'key="S" code=KeyS loc=0 +shift on body → {S}']),
                (lambda: dispatched("S", False), [f'key="S" code=KeyS loc=0 on body → {S}']),  # Caps Lock: "S" without Shift
                (lambda: dispatched("s", True), [f'key="s" code=KeyS loc=0 +shift on body → {S}'])):  # Caps Lock + Shift on Windows, Linux
            press()
            expect(page.locator('li.item[data-n="1"] .picker')).to_have_count(1)
            for line in lines:
                traced(line)
            key("Escape")
            expect(picker).to_have_count(0)
        assert not state["posts"], state["posts"]

        # The picker: arrows move the day, Enter snoozes to it.
        key("Shift+S")
        key("ArrowRight")
        key("ArrowDown")
        key("ArrowLeft")
        key("ArrowUp")
        key("ArrowRight")
        want = page.evaluate("iso(addDays(today(), 2))")
        expect(page.locator(".picker td.sel")).to_have_attribute("data-day", want)
        key("Enter")
        posted({"d": "2026-11-21-test", "n": 1, "action": "snooze", "until": want})
        traced("page keys: date picker → closed")

        # s, x, d record their actions on the entry with the focus; the focus moves to the next undecided one.
        for k, action, n in (("s", "snooze", 2), ("x", "skip", 3), ("d", "done", 4)):
            expect(page.locator("li.item.focus")).to_have_attribute("data-n", str(n))
            key(k)
            posted(action)
            assert state["posts"][-1]["n"] == n, state["posts"][-1]
        assert state["posts"][-3]["until"] == page.evaluate("iso(addDays(today(), 7))"), state["posts"][-3]  # no suggested date on 2
        traced('key="d" code=KeyD loc=0 on body → page keys: entry 4')

        # ↑ ↓ move, → ← show and hide details, ↵ opens the instruction box and Esc closes it, w says there is no BB link.
        page.locator('li.item[data-n="1"] .t').click()
        key("ArrowDown")
        assert focused() == "2"
        key("ArrowUp")
        assert focused() == "1"
        key("ArrowRight")
        expect(page.locator('li.item[data-n="1"] .detail')).to_be_visible()
        key("ArrowLeft")
        expect(page.locator('li.item[data-n="1"] .detail')).to_have_count(0)
        key("Enter")
        expect(page.locator("textarea.ibox")).to_be_focused()
        page.keyboard.type("x")
        traced('key="x" code=KeyX loc=0 on textarea.ibox → none (goes into the textarea.ibox)')
        key("Escape")
        expect(page.locator("textarea.ibox")).to_have_count(0)
        key("w")
        expect(toast).to_have_text("No BB link on this entry")
        # / opens the message box; Shift+Enter is a new line there, Esc closes it.
        key("/")
        expect(page.locator("#prompt textarea")).to_be_focused()
        page.keyboard.type("a")
        key("Shift+Enter")
        page.keyboard.type("b")
        expect(page.locator("#prompt textarea")).to_have_value("a\nb")
        key("Escape")
        expect(page.locator("#prompt")).to_be_hidden()
        # ⌘⇧[ and ⌘⇧] load the previous and next day.
        key("Meta+Shift+BracketLeft")
        expect(page).to_have_url("https://agent-server.example.ts.net/docket?d=2026-11-20-test")
        key("Meta+Shift+BracketRight")
        expect(page).to_have_url("https://agent-server.example.ts.net/docket?d=2026-11-22-test")
        assert state["days"][-2:] == ["2026-11-20-test", "2026-11-22-test"], state["days"]

        # The menu's views (1-4), m, and its S: each by its key while the menu is open.
        for k, heading in (("2", "Recurring"), ("3", "Patterns"), ("4", "Done"), ("1", "Docket")):
            hyper(k)
            expect(page.locator("#h1")).to_contain_text(heading)
        traced("→ Hyper menu: Docket")
        hyper("m")
        expect(page.locator("#prompt textarea")).to_be_focused()
        key("Escape")
        hyper("Shift+S")
        expect(picker).to_have_count(1)
        key("Escape")
        # A key the open menu doesn't use is named as swallowed by it.
        hyper("q")
        traced('key="q" code=KeyQ loc=0 on section#options → Hyper menu (open): no command for this key')
        key("Escape")
        # K in the menu turns the trace off and on; it is kept across reloads, and ?keys=off turns it off.
        hyper("Shift+K")
        expect(log).to_be_hidden()
        page.reload()
        expect(log).to_be_hidden()
        hyper("Shift+K")
        expect(log).to_be_visible()
        page.reload()
        expect(log).to_be_visible()
        page.goto("https://agent-server.example.ts.net/docket?d=2026-11-21-test&keys=off")
        expect(page.locator("li.item").first).to_be_visible()
        expect(log).to_be_hidden()
        assert len(trace()) == 0
        assert not errors, errors
        browser.close()
    print("Passed f, r, Space, the removed bare keys, sudo in both boxes, o on drafts, u on a handover, the menu, the Recurring view,"
          " every listed key (S under left and right Shift, Caps Lock, Caps Lock + Shift) and the key trace.")


if __name__ == "__main__":
    main()
