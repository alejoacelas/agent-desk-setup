#!/usr/bin/env python3
"""Mirrors carry `synced:`, stamped only when the copy changes, and the calendar's day files follow the calendar,
removals included: uv run -q --with pyyaml python tests/test_calendar_sync.py (no network; temp folders; gog is canned)."""

import json
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import calendar_sync  # noqa: E402
import lib  # noqa: E402

CALL = {"id": "a1", "summary": "Call with Sam", "status": "confirmed", "htmlLink": "https://www.google.com/calendar/event?eid=a1",
        "start": {"dateTime": "2026-12-03T14:30:00Z"}, "end": {"dateTime": "2026-12-03T15:00:00Z"}, "updated": "2026-12-01T10:00:00.000Z",
        "attendees": [{"email": "sam@example.com", "responseStatus": "accepted"}, {"email": "you@example.com", "self": True, "responseStatus": "accepted"}],
        "conferenceData": {"entryPoints": [{"entryPointType": "video", "uri": "https://meet.google.com/abc"}]},
        "description": "Agenda:<br>1. <b>Intro</b>"}
SLEEP = {"id": "s1", "summary": "Sleep", "recurringEventId": "s", "start": {"dateTime": "2026-12-02T22:00:00Z"}, "end": {"dateTime": "2026-12-03T06:00:00Z"}}
TRIP = {"id": "t1", "summary": "Trip", "start": {"date": "2026-12-20"}, "end": {"date": "2026-12-23"}}
GONE = {"id": "g1", "summary": "Dropped", "status": "cancelled", "start": {"dateTime": "2026-12-05T10:00:00Z"}, "end": {"dateTime": "2026-12-05T11:00:00Z"}}


def test_stamp_synced():
    lib.synced_now = lambda: "2026-12-03T09:00:00+00:00"
    new = "---\npeople: []\nsource: gmail a@b.c\n---\n\n# Hi\n\nsynced: not frontmatter\n"
    first = lib.stamp_synced(new, None)
    assert first == "---\npeople: []\nsource: gmail a@b.c\nsynced: 2026-12-03T09:00:00+00:00\n---\n\n# Hi\n\nsynced: not frontmatter\n", first
    lib.synced_now = lambda: "2026-12-04T09:00:00+00:00"
    assert lib.stamp_synced(new, first) is None  # nothing changed: nothing rewritten, the stamp keeps its time
    assert "synced: 2026-12-04" in lib.stamp_synced(new, new)  # a copy from before the field gets it once
    assert "synced: 2026-12-04" in lib.stamp_synced(new.replace("# Hi", "# Hi again"), first)


def test_calendar():
    with tempfile.TemporaryDirectory() as t:
        desk = Path(t) / "desk"
        calendar_sync.DESK = desk
        calendar_sync.calendar_tz = lambda: ZoneInfo("Europe/London")
        calendar_sync.CONFIG = {"calendar_account": "you@example.com"}
        events, asked = [CALL, SLEEP, TRIP, GONE], []
        calendar_sync.gog = lambda account, *args, **k: (asked.append(args), json.dumps({"events": events}))[1]
        lib.synced_now = lambda: "2026-12-03T09:00:00+00:00"
        today = date(2026, 12, 3)
        written, removed = calendar_sync.sync(today)
        names = sorted(str(p.relative_to(desk)) for p in written)
        assert names == ["calendar/2026-12/2026-12-02.md", "calendar/2026-12/2026-12-03.md", "calendar/2026-12/2026-12-20.md"], names
        assert not removed and "--all-pages" in asked[0] and asked[0][asked[0].index("--from") + 1].startswith("2026-11-19T00:00"), asked
        day = (desk / "calendar/2026-12/2026-12-03.md").read_text()
        assert day.startswith("---\ndate: 2026-12-03\nsource: calendar you@example.com\ntz: Europe/London\nevents: 1\nsynced: 2026-12-03T09:00:00+00:00\n---\n"), day
        assert "# Calendar, Thursday 3 December 2026\n\n## 14:30–15:00 · Call with Sam" in day and "- with: sam@example.com (accepted)" in day and "- Alejo: accepted" in day
        assert "- where: https://meet.google.com/abc" in day and "Agenda: 1. Intro" in day and "- changed: 2026-12-01 10:00 UTC" in day, day
        assert "## 22:00–2026-12-03 06:00 · Sleep" in (desk / "calendar/2026-12/2026-12-02.md").read_text()
        assert "## All day to 2026-12-22 · Trip" in (desk / "calendar/2026-12/2026-12-20.md").read_text()
        lib.read_fm(desk / "calendar/2026-12/2026-12-03.md")  # the frontmatter parses

        # Nothing changed on the calendar: nothing is rewritten.
        lib.synced_now = lambda: "2026-12-03T10:00:00+00:00"
        assert calendar_sync.sync(today) == ([], [])
        # The call moves to Friday and the trip is cancelled: Thursday's file goes, Friday's appears, the trip's goes.
        moved = {**CALL, "start": {"dateTime": "2026-12-04T14:30:00Z"}, "end": {"dateTime": "2026-12-04T15:00:00Z"}}
        events[:] = [moved, SLEEP]
        written, removed = calendar_sync.sync(today)
        assert [p.name for p in written] == ["2026-12-04.md"] and sorted(p.name for p in removed) == ["2026-12-03.md", "2026-12-20.md"], (written, removed)
        assert "synced: 2026-12-03T10:00:00+00:00" in (desk / "calendar/2026-12/2026-12-04.md").read_text()
        # A day outside the window is history and stays as it last was.
        old = desk / "calendar/2026-10/2026-10-01.md"
        old.parent.mkdir(parents=True)
        old.write_text("---\ndate: 2026-10-01\n---\n")
        calendar_sync.sync(today)
        assert old.exists()


def test_writers_stamp():
    """Every job that copies something into desk stamps it."""
    here = Path(__file__).resolve().parent.parent
    record = (here / "record.py").read_text()
    assert record.count("stamp_synced(") == 4 and record.count("synced_now()") >= 2, "gmail, slack threads, notes, shared docs; slack runs and sent copies"
    assert "stamp_synced(" in (here / "links.py").read_text() and "synced_now()" in (here / "calls.py").read_text()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
