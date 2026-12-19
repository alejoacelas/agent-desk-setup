#!/usr/bin/env python3
"""What a / message's reply run leaves waiting on Alejo joins today's docket as a new entry (asked on the 2026-11-24
docket page). python3 tests/test_page_tasks.py (no network; temp folders, the agent run stubbed)."""

import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import lib  # noqa: E402
import replies  # noqa: E402
from test_page_answers import item, setup  # noqa: E402


def run(name, text, answer, files=()):
    """Queue a / message on `name`, stub the reply run to file `files` and answer `answer`, apply it."""
    old = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    lib.save(f"page-actions/{name}.json", {"prompt": [{"action": "instruct", "text": text, "at": old, "status": "queued"}]})

    def fake(d, name, request, got):
        for path, fm in files:
            item(path, fm)
        got(answer)
        return answer
    replies.agent_run = fake
    replies.desk_pull = replies.desk_commit = lambda *a, **k: None
    replies.apply_page_actions(name, lib.load(f"dockets/{name}.json"))
    return lib.load(f"dockets/{name}.json")["entries"], lib.load(f"answers/{name}.json")[-1]["text"]


def main():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        data, desk = setup(tmp)
        replies.pending_items = lambda: lib.pending_items()
        lib.save("dockets/2026-11-17.json", {"date": "2026-11-17", "entries": [
            {"n": 1, "ref": "systems/desk/generated/2026-11/2026-11-10-old.md", "refs": [{"ref": "systems/desk/generated/2026-11/2026-11-10-old.md"}],
             "title": "Old", "section": "today", "line": "Old"}]})
        lib.save("dockets/2026-11-16.json", {"date": "2026-11-16", "entries": []})

        # The run filed an item: it is appended as entry 2, and the answer names it above the status line.
        made = desk / "generated/2026-11/2026-11-17-share-doc.md"
        entries, text = run("2026-11-17", "make a doc", "Made it.\nStatus: waiting on you: share it",
                            [(made, {"people": [], "title": "Share the doc", "why": "you asked", "next": "share it with Sam (do)"})])
        assert [e["n"] for e in entries] == [1, 2] and entries[1]["title"] == "Share the doc", entries
        assert entries[1]["action"] == "share it with Sam" and entries[1]["rec"] == "do" and entries[1]["section"] == "today"
        assert text.split("\n")[-2] == "On the docket now: 2. Share the doc" and text.endswith("Status: waiting on you: share it"), text

        # No item filed, but the answer waits on him: a requested item queued today is filed and appended.
        entries, text = run("2026-11-17", "place it", "Ready at checkout.\nStatus: waiting on you: press Place order")
        new = entries[-1]
        assert new["n"] == 3 and new["ref"].startswith("systems/desk/requested/2026-11/2026-11-17-press-place-order"), new
        fm, _ = lib.read_fm(tmp / "best" / new["ref"])
        assert str(fm["queued"]) == "2026-11-17" and fm["by"] == "you" and new.get("by") == "you", fm

        # Done answers add nothing; an older day's page is left as it was.
        entries, _ = run("2026-11-17", "thanks", "Noted.\nStatus: done")
        assert len(entries) == 3
        entries, _ = run("2026-11-16", "later", "Ok.\nStatus: waiting on you: decide")
        assert entries == []
    print("ok")


if __name__ == "__main__":
    main()
