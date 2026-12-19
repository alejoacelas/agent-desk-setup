#!/usr/bin/env python3
"""The docket page lists mail the sorter archived (`summary` records) for the docket's day and the day before,
so a thread that never reached the inbox is still seen. python3 tests/test_filed_mail.py (no network; temp folder)."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import docket_page  # noqa: E402


def rec(tid, date, line):
    return {"thread_id": tid, "date": date, "from": "Ann <ann@example.org>", "line": line, "url": "https://mail.google.com/x", "label": "5 Paperwork"}


with tempfile.TemporaryDirectory() as tmp:
    docket_page.MAIL_DATA = Path(tmp)
    (Path(tmp) / "2026-12-04.json").write_text(json.dumps({
        "summary": [rec("a", "2026-11-30T15:54:18Z", "same day"), rec("b", "2026-11-29T09:00:00Z", "day before"),
                    rec("c", "2026-11-28T09:00:00Z", "too old")],
        "bulk": [rec("d", "2026-11-30T10:00:00Z", "marketing")],
        "inbox": [rec("e", "2026-11-30T11:00:00Z", "kept in inbox")]}))
    (Path(tmp) / "2026-12-11.json").write_text("not json")
    got = docket_page.filed("2026-11-30")
    assert [r["line"] for r in got] == ["same day", "day before"], got
    assert got[0]["from"] == "Ann <ann@example.org>" and got[0]["url"]
print("ok")
