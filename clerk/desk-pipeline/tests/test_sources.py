#!/usr/bin/env python3
"""Source schedules and attribution: python3 tests/test_sources.py (no network)."""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sources  # noqa: E402

D = date


def main():
    assert sources.due("fri", D(2026, 11, 20)) and not sources.due("fri", D(2026, 11, 19))
    assert sources.due("mon, thu", D(2026, 11, 19))
    assert sources.due("daily", D(2026, 11, 19))
    assert sources.due("monthly 1", D(2026, 12, 1)) and not sources.due("monthly 1", D(2026, 12, 2))
    assert sources.due("monthly first fri", D(2026, 12, 4)) and not sources.due("monthly first fri", D(2026, 12, 11))
    assert sources.due("monthly last fri", D(2026, 11, 27)) and not sources.due("monthly last fri", D(2026, 11, 20))
    assert sources.due("every 2 weeks from 2026-11-20", D(2026, 12, 4))
    assert not sources.due("every 2 weeks from 2026-11-20", D(2026, 11, 27))
    assert sources.due("hourly 09:40-22:40", D(2026, 11, 19)) is None
    assert sources.next_due("monthly first fri", D(2026, 11, 17)) == D(2026, 12, 4)
    assert sources.next_due("when you queue", D(2026, 11, 17)) is None
    assert sources.source_of("systems/desk/generated/2026-11/x.md", {"recurring": "waitrose-order"}) == "waitrose-order"
    assert sources.source_of("systems/desk/generated/2026-11/x.md", {"source": "project-moves"}) == "project-moves"
    assert sources.source_of("systems/desk/generated/2026-11/x.md", {}) == "generated"
    assert sources.source_of("systems/desk/requested/2026-11/x.md", {}) == "queued"
    assert sources.source_of("mail:1a2b") == "mail" and sources.source_of("friction:new") == "frictions"
    assert sources.source_of("systems/desk/comms/2026-11/2026-11-09-call.md") == "conversations"
    for s in sources.load_all():  # every source file names a known type, and dated schedules parse
        assert s.get("type") in ("ask", "check", "stream", "ping", "rule"), s["slug"]
        if s["type"] in ("ask", "check", "rule"):
            assert sources.due(s.get("schedule"), D(2026, 11, 20)) is not None, s["slug"]
        if s["type"] == "ask":
            assert "## Item" in s["body"] and s.get("next"), s["slug"]
    print("ok")


if __name__ == "__main__":
    main()
