#!/usr/bin/env python3
"""Every keyboard action on the docket page has a touch equivalent: Alejo mostly reads it on the phone.
python3 tests/test_touch_equivalents.py (static; tests/test_touch_browser.py taps them in a browser).

It reads every key handleDocketKey handles and every key in the command menu, and fails on a key with no
entry below, so a new shortcut needs a tap target (and a line here) before the test passes. The command
menu itself (Hyper) is a keyboard index of the same commands, so it needs no tap target of its own."""

import re
import sys
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "docket.html").read_text()

# key (ev.key, or ev.code for the day keys) -> snippets of docket.html that give the touch equivalent
TOUCH = {
    "/": ['<a data-msg', 'closest("[data-msg]")) openPrompt()'],  # the count line's "/ message"
    "Escape": ['data-press="Escape"', '$("#prompt").addEventListener("mousedown"', 'data-view="docket"', 'data-close>'],
    "Enter": ['data-press="Enter"', 'data-act="instr"', '<a ${fileLinkAttrs(i.url)}>'],
    "ArrowUp": ['data-press="ArrowUp"', 'data-follow', '$("#list").addEventListener("click"'],
    "ArrowDown": ['data-press="ArrowDown"', 'data-follow', '$("#list").addEventListener("click"'],
    "ArrowLeft": ['data-press="ArrowLeft"', 'open.has(n) ? open.delete(n) : open.add(n)'],
    "ArrowRight": ['data-press="ArrowRight"', 'open.has(n) ? open.delete(n) : open.add(n)'],
    "Tab": ['data-view="docket"', 'data-view="done"'],
    "1": ['data-view="docket"'], "2": ['data-view="recurring"'], "3": ['data-view="patterns"'], "4": ['data-view="done"'],
    "BracketLeft": ['data-day="${esc(D.prev'], "BracketRight": ['data-day="${esc(D.next'],
    " ": [],  # does nothing
    "f": ['data-act="go"'],
    "r": ['data-act="deputy"'],
    "s": ['data-act="snooze"'],
    "S": ['data-act="pick"', 'td[data-day]'],
    "d": ['data-act="done"'],
    "x": ['data-act="skip"', 'data-revoke='],  # in the Recurring view x revokes a deputy request
    "u": ['data-undo title=', 'closest("[data-undo]")) { act(n, "undo")'],
    "o": ['<a ${fileLinkAttrs(r.url)}>', 'data-act="open"'],
    "w": ['Work on this in BB'],
    "K": ['?keys=debug'],  # menu only: the key trace; on the phone, the URL turns it on
    "c": ['data-unclear', 'document.addEventListener("touchend"'],  # menu only; pulling down clears
    "printable": ['id="q" type="text"'],  # the Done view types into its search box
}
# The command menu's labels for keys, and its own commands.
MENU = {"↵": "Enter", "Esc": "Escape", "↑": "ArrowUp", "↓": "ArrowDown", "→": "ArrowRight",
        "←": "ArrowLeft", "⌘⇧[": "BracketLeft", "⌘⇧]": "BracketRight", "m": "/"}


def handled_keys():
    body = HTML[HTML.index("function handleDocketKey(ev)"):HTML.index('document.addEventListener("keydown", handleDocketKey)')]
    keys = set(re.findall(r'ev\.key === "([^"]+)"', body)) | set(re.findall(r'case "([^"]+)"', body))
    for group in re.findall(r'\[([^\]]*)\]\.includes\(ev\.key\)', body):
        keys |= set(re.findall(r'"([^"]+)"', group))
    for obj in re.findall(r'\{([^{}]*)\}\[ev\.(?:key|code)\]', body):
        keys |= set(re.findall(r'"?([\w/]+)"?\s*:', obj))
    if "ev.key.length === 1" in body:
        keys.add("printable")
    keys |= {"/"}  # handled as ev.key === "/" above, kept explicit as the friction's key
    return keys


def menu_keys():
    menu = HTML[HTML.index('<section id="options"'):HTML.index("</section>\n<div id=\"prompt\"")]
    return {MENU.get(k, k) for k in re.findall(r'data-key="([^"]+)"', menu)}


def main():
    keys = handled_keys()
    assert {"f", "r", " ", "s", "S", "d", "x", "u", "o", "w", "Enter", "Escape", "ArrowUp"} <= keys, keys
    # Docket-wide commands are in the Hyper menu only, and j k are gone.
    assert not keys & {"j", "k", "c", "Tab", "1", "2", "3", "4"}, keys
    assert {"c", "Tab", "1", "2", "3", "4"} <= menu_keys()
    keys |= menu_keys()
    missing = sorted(k for k in keys if k not in TOUCH)
    assert not missing, f"keys with no touch equivalent listed: {missing}"
    absent = {k: s for k in keys for s in TOUCH[k] if s not in HTML}
    assert not absent, f"touch equivalents missing from docket.html: {absent}"
    print(f"Passed: {len(keys)} keys, each with a touch equivalent: {' '.join(sorted(repr(k) for k in keys))}")


if __name__ == "__main__":
    sys.exit(main())
