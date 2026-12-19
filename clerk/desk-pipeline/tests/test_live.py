#!/usr/bin/env python3
"""The live snapshot reports what each check found, in one line that starts ok, down, stale or unknown, and reaches
the docket and reply runs' context: uv run -q --with pyyaml python tests/test_live.py (no network; the checks'
inputs are canned)."""

import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import live  # noqa: E402

STATUS = {"xai": {"state": "live", "reason": None, "source": "vault"},
          "mac-run": {"state": "readable", "reason": None},
          "slack-ai-uplift": {"state": "rejected", "reason": "probe got 401"},
          "vercel": {"state": "unreadable", "reason": "no field `credential`"}}


def test_routes():
    got = live.routes(STATUS)
    assert got["route xai"].startswith("ok: live"), got
    assert got["route mac-run"].startswith("ok: readable"), got  # no probe: readable is its best state
    assert got["route slack-ai-uplift"] == "down: rejected (probe got 401)", got
    assert got["route vercel"].startswith("down: unreadable"), got


def test_copies():
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "visits.json"
        f.write_text("[]")
        now = time.time()
        assert live.export_line(f, 3, "the Mac").startswith("ok: copied 0 min ago")
        os.utime(f, (now - 9 * 3600, now - 9 * 3600))
        line = live.export_line(f, 3, "the Mac's hourly job")
        assert line.startswith("stale: last copied 9 h ago by the Mac's hourly job"), line
        assert live.export_line(Path(t) / "gone.json", 3, "x").startswith("down: ")
    assert live.age(50 * 60) == "50 min" and live.age(65 * 3600) == "2 d 17 h"


def test_units():
    then = datetime(2026, 12, 3, 17, 30, tzinfo=timezone.utc)
    assert live.unit_line(("success", "Thu 2026-12-03 17:01:24 UTC"), now=then).startswith("ok: its last run succeeded")
    line = live.unit_line(("exit-code", "Thu 2026-12-03 17:04:02 UTC"))
    assert line == "down: its last run failed, exit-code (last run ended Thu 2026-12-03 17:04:02 UTC)", line
    assert live.unit_line(None).startswith("unknown")
    # systemd says Result=success for a unit that never ran: that is no evidence (friction live-ok-without-run)
    assert live.unit_line(("success", None)).startswith("unknown: it hasn't run since boot"), live.unit_line(("success", None))
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    assert live.unit_line(("success", "Fri 2026-12-04 11:50:00 UTC"), now=now).startswith("ok")
    line = live.unit_line(("success", "Thu 2026-12-03 23:01:00 UTC"), now=now)
    assert line.startswith("stale: its last run succeeded but ended 12 h ago"), line


def test_chrome_logins():
    log = "# Log\n\n## 2026-12-02 21:31\n\nnot due: Waitrose next checked 2026-12-03 evening.\n"
    assert live.chrome_logins(log).startswith("unknown: no site checked yet; latest entry 2026-12-02 21:31"), live.chrome_logins(log)
    log += "\n## 2026-12-03 18:30\n\nWaitrose: signed in.\n\n## 2026-12-04 09:30\n\nnot due: Waitrose.\n"
    assert live.chrome_logins(log) == "ok: Waitrose: signed in. (checked 2026-12-03 18:30 London)", live.chrome_logins(log)
    log += "\n## 2026-12-10 18:30\n\nNEEDS ALEJO: sign in to Waitrose in the main Mac's Chrome before Friday's order\n"
    assert live.chrome_logins(log).startswith("down: NEEDS ALEJO: sign in to Waitrose"), live.chrome_logins(log)
    assert live.chrome_logins("").startswith("unknown")
    log = "## 2026-12-10 18:30\n\nWaitrose: signed in.\n\n## 2026-12-17 18:30\n\nERROR: Waitrose's chrome_login URL returns a 404\n"
    assert live.chrome_logins(log).startswith("unknown: ERROR: Waitrose's chrome_login URL"), live.chrome_logins(log)


def test_chrome():
    main, other = {"deviceId": live.MAIN_MAC_CHROME, "name": "Browser 2"}, {"deviceId": "11111111-1111-1111-1111-111111111111", "name": "Browser 1"}
    assert live.chrome_line([], None).startswith("down: no browser connected")
    assert live.chrome_line([other], None).startswith("down: the main Mac's Chrome (00000000-0000-0000-0000-000000000000"), live.chrome_line([other], None)
    assert live.chrome_line([other, main], True).startswith("ok: the main Mac's extension answers"), live.chrome_line([other, main], True)
    line = live.chrome_line([main], False, 15)
    assert line.startswith("down: the main Mac's Chrome is connected but") and "in 15 s" in line, line


def test_deputy_runner():
    assert live.listening("LISTEN 0 5 127.0.0.1:8791 0.0.0.0:*\n").startswith("ok: listening")
    assert live.listening("").startswith("down: nothing listens")


def test_snapshot_never_raises_and_names_every_check():
    """With no broker, no systemd and no tools (a Mac, or a broken server) every line still says what it found."""
    live.BIN, live.BROKER = Path("/nonexistent"), "http://127.0.0.1:9"
    live.CONFIG = {"gmail_accounts": ["a@example.com"], "login_watch": "none"}
    snap = live.snapshot()
    for name in ("checked", "broker", "gh", "svc", "tg", "gog a@example.com", "mac-run", "deputy runner", "chrome", "chrome logins", "render-page",
                 "copy chrome-history", "copy bb", "copy signal-archive", "copy whatsapp-archive", "copy desk conversations",
                 "copy desk links", "copy desk calendar", "agent units"):
        assert name in snap, (name, snap)
    for name, line in snap.items():
        assert name == "checked" or line.split(":")[0] in ("ok", "down", "stale", "unknown"), (name, line)
    assert snap["broker"].startswith("down") and snap["gh"].startswith("down") and snap["mac-run"].startswith("down"), snap


def test_runs_get_the_snapshot():
    """The docket's "This run" and the reply run's prompt both carry it."""
    assert '"live": live_state()' in (HERE / "docket.py").read_text()
    assert '"\\n\\n## Live state\\n\\n" + json.dumps(live_state()' in (HERE / "replies.py").read_text()
    for brief in ("docket.md", "reply.md"):
        assert "live" in (HERE / "jobs" / brief).read_text().lower(), brief
    import lib
    lib_live = lib.live_state()
    assert isinstance(lib_live, dict) and json.dumps(lib_live)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
