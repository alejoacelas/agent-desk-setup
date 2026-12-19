#!/usr/bin/env python3
"""Checks on waiting things: an entry that waits on a condition names it in `until:`, and the docket job
closes the entry once the condition holds, so it never reaches Alejo as something to do.

A friction carries it as a line under its status, a desk item (`generated/` or `requested/`) in its frontmatter:

    - until: route xai live            # the broker's /_status reports the route live (readable, for one with no probe)
    until: file /usr/bin/pdftotext exists
    until: gmail sent <id>  # Alejo sent a message in that Gmail thread on or after the entry's date
    until: unit whatsapp-receive ok     # that user service of `agent` last ran without failing

`docket.py` runs `apply` before each docket. A check that passes closes its entry: a friction gets
`status: fixed <date>` with the check's result, an item `closed:`, `outcome: done` and `done_evidence:`.
One that doesn't pass, or can't be run, leaves the entry open and is listed for the docket run with what the
check found. `until.py` prints every waiting entry and its check; `until.py '<check>'` runs one.
"""

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import lib
import live

KINDS = "`route <name> live`, `file <path> exists`, `gmail sent <thread id>`, `unit <name> ok`"


def check(expr, since=None):
    """(True, False or None when the check can't be run, what it found). `since` (YYYY-MM-DD) is the entry's date."""
    words = str(expr or "").split()
    try:
        if len(words) == 3 and words[0] == "route" and words[2] == "live":
            return route(words[1])
        if len(words) == 3 and words[0] == "file" and words[2] == "exists":
            path = Path(os.path.expanduser(words[1]))
            return (True, f"{path} exists") if path.exists() else (False, f"{path} doesn't exist")
        if len(words) == 3 and words[:2] == ["gmail", "sent"]:
            return gmail_sent(words[2], since)
        if len(words) == 3 and words[0] == "unit" and words[2] == "ok":
            state = live.unit_states([words[1]]).get(words[1])
            line = live.unit_line(state)
            return (None if line.startswith("unknown") else line.startswith("ok")), line
    except Exception as e:  # a check that breaks leaves the entry open
        return None, f"the check failed to run ({type(e).__name__}: {e})"
    return None, f"not a check this job knows; the kinds are {KINDS}"


def route(name):
    try:
        status = live.broker_status()
    except (OSError, ValueError) as e:
        return None, f"the broker's /_status doesn't answer ({e})"
    s = status.get(name)
    if not s:
        return False, f"/_status lists no route `{name}`"
    return s.get("state") in ("live", "readable"), f"/_status reports `{name}` {s.get('state')}" + (f" ({s['reason']})" if s.get("reason") else "")


def gmail_sent(thread, since):
    """Alejo sent a message in the thread on or after `since`. Tries each of his Gmail accounts."""
    floor = datetime.fromisoformat(since).replace(tzinfo=lib.UTC).timestamp() * 1000 if since else 0
    errors = []
    for account in lib.CONFIG["gmail_accounts"]:
        try:
            found = json.loads(lib.gog(account, "-j", "gmail", "thread", "get", thread, timeout=60))
        except (RuntimeError, ValueError) as e:
            errors.append(f"{account}: {str(e)[:120]}")
            continue
        sent = [int(m.get("internalDate") or 0) for m in (found.get("thread") or found).get("messages") or []
                if "SENT" in (m.get("labelIds") or [])]
        if any(t >= floor for t in sent):
            when = datetime.fromtimestamp(max(sent) / 1000, lib.UTC)
            return True, f"Alejo sent a message in the thread on {when:%-d %b %H:%M} UTC ({account})"
        return False, f"no message from Alejo in the thread since {since or 'it began'} ({account})"
    return None, "the thread couldn't be read: " + "; ".join(errors)


# ---------- the entries that carry a check ----------

HEAD = re.compile(r"^## (\d{4}-\d{2}-\d{2}) (\S+)[^\n]*$", re.M)
OPEN = re.compile(r"^- status: open[ \t]*$", re.M)
UNTIL = re.compile(r"^- until:[ \t]*(.+?)[ \t]*$", re.M)


def frictions(text):
    """Open frictions with an `until:` line: [(ref, date, check, (start, end) of the entry in `text`)]."""
    heads = list(HEAD.finditer(text))
    out = []
    for i, h in enumerate(heads):
        start, end = h.start(), heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = text[start:end]
        m = UNTIL.search(body)
        if m and OPEN.search(body):
            out.append((f"friction:{h.group(1)}-{h.group(2)}", h.group(1), m.group(1), (start, end)))
    return out


def close_friction(text, span, today, expr, result):
    start, end = span
    fixed = f"- status: fixed {today} (closed by its check, `{expr}`: {result})"
    return text[:start] + OPEN.sub(lambda _: fixed, text[start:end], count=1) + text[end:]


def items():
    """Open desk items with `until:` in their frontmatter, snoozed and not-yet-queued ones too: [(ref, date, check, path)]."""
    out = []
    for folder in ("generated", "requested"):
        for f in sorted((lib.DESK / folder).glob("20*/*")):
            p = f / "README.md" if f.is_dir() else f
            if p.suffix != ".md" or not p.exists():
                continue
            fm, _ = lib.read_fm(p)
            if fm.get("until") and not fm.get("closed"):
                date = f.name[:10] if re.match(r"\d{4}-\d{2}-\d{2}", f.name) else None
                out.append((lib.rel(f), date, str(fm["until"]), p))
    return out


def apply(write=True):
    """Run every waiting entry's check. With `write`, close the ones that pass. Returns {"closed": [...],
    "waiting": [...]}, each {"ref", "until", "result"}; `closed` are out of the docket either way."""
    today = lib.now_local().date().isoformat()
    closed, waiting = [], []
    try:
        text = lib.FRICTIONS.read_text()
    except OSError:
        text = ""
    for ref, date, expr, _ in frictions(text):
        passed, result = check(expr, date)
        (closed if passed else waiting).append({"ref": ref, "until": expr, "result": result})
        if passed and write:
            span = next(s for r, _, _, s in frictions(text) if r == ref)  # spans move as the text is edited
            text = close_friction(text, span, today, expr, result)
            lib.FRICTIONS.write_text(text)
            lib.log(f"until: closed {ref}: {result}")
    for ref, date, expr, path in items():
        passed, result = check(expr, date)
        (closed if passed else waiting).append({"ref": ref, "until": expr, "result": result})
        if passed and write:
            fm, body = lib.read_fm(path)
            fm.update(closed=today, outcome="done", done_evidence=f"closed by its check, `{expr}`: {result}")
            lib.write_item(path, fm, body)
            lib.log(f"until: closed {ref}: {result}")
    return {"closed": closed, "waiting": waiting}


def main():
    if len(sys.argv) > 1:
        passed, result = check(" ".join(sys.argv[1:]))
        print({True: "passes", False: "doesn't pass", None: "can't check"}[passed] + ": " + result)
        return 0 if passed else 1
    print(json.dumps(apply(write=False), indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
