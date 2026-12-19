#!/usr/bin/env python3
"""The morning run's prompt is JSON built from item frontmatter, where YAML reads unquoted dates
as date objects. python3 tests/test_generate.py (no network; temp folders)."""

import json
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import generate  # noqa: E402
import lib  # noqa: E402


def main():
    with tempfile.TemporaryDirectory() as tmp:
        desk = Path(tmp) / "desk"
        generate.DESK = lib.DESK = desk
        month = desk / "generated" / "2026-11"
        month.mkdir(parents=True)
        # Written by hand, as the agents do: the dates are unquoted.
        (month / "2026-11-18-todo-share-transcript.md").write_text(
            "---\npeople: []\nwhy: he said he would\nnext: share it\ntodo: true\n"
            "said: 2026-11-18\ndue: 2026-11-21\n---\nBody.\n")
        (month / "2026-11-18-closed.md").write_text("---\nclosed: 2026-11-19\noutcome: done\n---\nBody.\n")
        items = generate.open_items()
        assert [i["path"] for i in items] == ["generated/2026-11/2026-11-18-todo-share-transcript.md"], items
        assert items[0]["due"] == "2026-11-21" and items[0]["said"] == "2026-11-18", items
        json.dumps({"open_items": items})  # what run() does with them

        # 30-day archiving leaves out snoozed items until 30 days after the snooze, and drafted sends.
        subprocess.run(["git", "init", "-q", str(desk)], check=True)
        old = desk / "generated" / "2026-09"
        for slug, extra in (("stale", ""), ("snoozed-ahead", "show_from: 2026-12-01\n"),
                            ("snoozed-lately", "show_from: 2026-11-01\n"), ("snoozed-long-ago", "show_from: 2026-10-01\n"),
                            ("drafted", "drafted: 2026-09-02T10:00:00+01:00\ndraft: slack\nsend_thread: slack/T/C/1\n")):
            f = old / f"2026-09-01-{slug}.md"
            lib.write_item(f, {"people": [], "why": "w", "next": "n"}, "Body.\n")
            f.write_text(f.read_text().replace("---\n\n", extra + "---\n\n", 1))
        subprocess.run(["git", "-C", str(desk), "add", "-A"], check=True)
        moved = generate.archive(date(2026, 11, 20))
        assert sorted(m.name for m in moved) == ["2026-09-01-snoozed-long-ago.md", "2026-09-01-stale.md"], moved
        assert (old / "2026-09-01-snoozed-ahead.md").exists() and (old / "2026-09-01-drafted.md").exists()
        assert lib.read_fm(desk / "generated" / "archive" / "2026-09" / "2026-09-01-stale.md")[0]["archived"] == date(2026, 11, 20)

        # A failed run still commits what it wrote, and leaves the conversations for the next one.
        lib.DATA = Path(tmp) / "data"
        lib.DATA.mkdir()
        lib.save("state.json", {"new_comms": ["comms/x.md"]})
        committed = []
        generate.desk_pull = generate.check_frontmatter = generate.commit_frictions = lambda *a, **k: None
        generate.desk_commit = lambda *a, **k: committed.append(a)
        generate.calendar_two_days = lambda: []
        generate.run_claude = lambda *a, **k: ("overloaded", True, Path("log.json"))
        try:
            generate.run()
            raise AssertionError("a failed generation didn't raise")
        except RuntimeError as e:
            assert "generation failed: overloaded" in str(e)
        assert len(committed) == 1 and lib.load("state.json")["new_comms"] == ["comms/x.md"]
    # Near its unit's time limit, a job starts no Claude run, so its own error path runs before systemd kills it.
    lib.TIME_LIMIT, lib.STARTED = 7200, lib.time.monotonic() - 7200 + lib.FINISH_MARGIN + 60
    try:
        lib.run_claude("x", [], ".", "generate")
        raise AssertionError("started a run with no time left")
    except TimeoutError as e:
        assert "no time left" in str(e)
    lib.TIME_LIMIT = 0
    assert lib.plain({"a": [lib.read_fm.__name__, {"b": None}], "n": 3}) == {"a": ["read_fm", {"b": None}], "n": 3}
    print("ok")


if __name__ == "__main__":
    main()
