#!/usr/bin/env python3
"""Watches (friction session-loops-invisible): the errands runner runs a watch when its interval has passed since
the last log entry, closes it after its end date, and the docket raises one that errored or missed a run.
python3 tests/test_watches.py (no network; temp folders)."""

import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mail/jobs"))
import docket  # noqa: E402
import lib  # noqa: E402
import watches  # noqa: E402

L = watches.LONDON


def at(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=L)


def make(root, wid, every="1d", ends="2026-12-04", log=None):
    d = root / wid
    d.mkdir()
    (d / "task.md").write_text(f"---\nevery: {every}\nends: {ends}\nstarted: 2026-11-24\n---\n\n# Check {wid}\n\nBody.\n")
    if log is not None:
        (d / "log.md").write_text(log)
    return d


def main():
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        new = make(root, "new")
        ran = make(root, "ran", log="# Log\n\n## 2026-11-24 09:41\n\n- Checked: 2 reactors, both added.\n")
        failed = make(root, "failed", log="## 2026-11-24 09:41\n\n- ERROR: Slack connector refused.\n")
        ended = make(root, "ended", ends="2026-11-23", log="## 2026-11-23 09:40\n\n- Fine.\n")
        bad = make(root, "bad", every="daily")
        needs = make(root, "needs", log="## 2026-11-25 09:41\n\n- NEEDS ALEJO: [name]'s email is hidden; ask him for it.\n")

        # A watch that never ran is due at once; a daily one is due again at the next day's first run
        # (09:30, under 24 h after a 09:41 entry) and not later the same day.
        assert watches.state(new, at("2026-11-24 12:30"))["due"]
        assert not watches.state(ran, at("2026-11-24 21:30"))["due"]
        assert watches.state(ran, at("2026-11-25 09:30"))["due"]
        assert watches.parse_every("12h").total_seconds() == 12 * 3600 and watches.parse_every("daily") is None

        # Overdue: more than interval + 12 h since the last entry (or since `started` when it never ran).
        assert not watches.state(ran, at("2026-11-25 21:30"))["overdue"]
        assert watches.state(ran, at("2026-11-25 21:42"))["overdue"]
        assert watches.state(new, at("2026-11-25 12:01"))["overdue"]
        s = watches.state(failed, at("2026-11-24 12:30"))
        assert s["error"] and s["result"].startswith("ERROR") and not s["overdue"], s

        # The runner's `due`: ended watches get a DONE entry and a done file; bad intervals never run.
        now = at("2026-11-25 09:30")
        due = watches.due([new, ran, failed, ended, bad], now)
        assert sorted(Path(d).name for d in due) == ["failed", "new", "ran"], due
        assert (ended / "done").exists() and "DONE:" in (ended / "log.md").read_text()

        # A due watch the run didn't log gets an ERROR entry; one it logged doesn't.
        since = time.time() - 1
        with open(ran / "log.md", "a") as f:
            f.write("\n## 2026-11-25 09:45\n\n- Checked: nobody new.\n")
        watches.unlogged(since, [new, ran], now)
        assert watches.last_entry(new)[1].startswith("ERROR"), watches.last_entry(new)
        assert watches.last_entry(ran)[1] == "Checked: nobody new."

        # The docket: a fix entry for each flagged watch (errored, missed a run, bad interval), none for healthy
        # ones, none for ones Alejo skipped; done watches aren't listed at all.
        states = lib.watch_states(root, at("2026-11-25 10:00"))
        assert {w["id"]: w["flag"] for w in states} == {"bad": "bad interval", "failed": "error", "new": "error",
                                                        "needs": "needs you", "ran": None}
        docket.watch_states = lambda: states
        es = docket.watch_entries({"watch:bad"}, n=3)
        assert [e["ref"] for e in es] == ["watch:failed", "watch:needs", "watch:new"], es
        assert all(e["section"] == "fix" and e["source"] == "watches" for e in es)
        assert es[0]["n"] == 4 and "Slack connector refused" in es[0]["why"], es[0]
        assert "[name]'s email is hidden" in es[1]["why"] and "step" in es[1]["action"], es[1]
    print("ok")


if __name__ == "__main__":
    main()


def test_unit_entries():
    """A failed agent unit becomes a fix entry, unless Alejo held it or an open friction already waits on it."""
    units = [{"unit": "whatsapp-receive", "last": "2026-12-04T12:01+00:00", "failed": True},
             {"unit": "signal-receive", "last": "2026-12-04T12:01+00:00", "failed": False},
             {"unit": "desk-links", "last": None, "failed": True},
             {"unit": "desk-record", "last": "2026-12-04T12:00+00:00", "failed": True}]
    es = docket.unit_entries({"unit:desk-record"}, n=2, units=units, frictions_text="- until: unit whatsapp-receive ok\n")
    assert [e["ref"] for e in es] == ["unit:desk-links"], es
    assert es[0]["n"] == 3 and es[0]["section"] == "fix" and "never ran" in es[0]["why"], es[0]
