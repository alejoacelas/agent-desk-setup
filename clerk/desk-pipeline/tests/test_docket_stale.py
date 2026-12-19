#!/usr/bin/env python3
"""Low-priority entries left 14 days or more without a decision are dropped as stale, and come back beside a later
item on the same matter: uv run --with pyyaml python tests/test_docket_stale.py (no network; temp folders; the
docket agent's reply is canned)."""

import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import docket  # noqa: E402
import lib  # noqa: E402


def main():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        data, desk = tmp / "data", tmp / "best" / "systems" / "desk"
        for mod in (lib, docket):
            mod.DATA, mod.DESK, mod.BEST = data, desk, tmp / "best"
            mod.now_local = lambda: datetime(2026, 11, 27, 9, 0, tzinfo=timezone.utc)  # a Friday
        (data / "dockets").mkdir(parents=True)
        g = desk / "generated" / "2026-11"
        ref = lambda slug: f"systems/desk/generated/2026-11/2026-11-01-{slug}.md"  # noqa: E731
        slugs = {"old-later": {}, "new-later": {}, "old-unasked": {"unasked": True}, "old-todo": {"todo": True},
                 "old-today": {}, "snoozed": {"show_from": "2026-11-20"}}
        for slug, extra in slugs.items():
            lib.write_item(g / f"2026-11-01-{slug}.md", {"people": [], "why": "w", "next": "n", **extra}, "Body.\n")
        old = [ref(s) for s in slugs if s != "new-later"]
        (data / "dockets" / "2026-11-06.json").write_text(json.dumps({"entries": [{"refs": [{"ref": r}]} for r in old]}))
        (data / "dockets" / "2026-11-06-test.json").write_text(json.dumps({"entries": [{"refs": [{"ref": ref("new-later")}]}]}))
        (data / "dockets" / "2026-11-20.json").write_text(json.dumps({"entries": [{"refs": [{"ref": ref("new-later")}]}]}))
        e = lambda slug, section: {"refs": [{"ref": ref(slug)}], "title": slug, "rec": "do", "section": section}  # noqa: E731
        reply = {"entries": [e("old-later", "later"), e("new-later", "later"), e("old-unasked", "week"),
                             e("old-todo", "later"), e("old-today", "today"), e("snoozed", "later")]}
        docket.run_claude = lambda prompt, *a, **k: (json.dumps(reply), False, tmp / "log.json")
        docket.inbox, docket.filed_calls = lambda: [], lambda since: []
        docket.live_state, docket.waiting_checks = lambda: {}, lambda write: {"closed": [], "waiting": []}  # no live checks in tests
        # A preview or test docket drops nothing.
        entries, _ = docket.build()
        assert len(entries) == 6, [x["title"] for x in entries]
        entries, _ = docket.build(drop=True)
        titles = {x["title"] for x in entries}
        assert titles == {"new-later", "old-todo", "old-today", "snoozed"}, titles
        for slug in ("old-later", "old-unasked"):
            fm, _ = lib.read_fm(g / f"2026-11-01-{slug}.md")
            assert str(fm["closed"]) == "2026-11-27" and fm["outcome"] == "dropped" and fm["stale"] is True and "2026-11-06" in fm["reason"], fm
        # A dropped item is listed for the jobs, and the agent can bring it back beside a new item.
        assert {i["ref"] for i in lib.stale_items()} == {ref("old-later"), ref("old-unasked")}
        reply["entries"] = [{"refs": [{"ref": ref("new-later")}, {"ref": ref("old-later")}], "title": "together", "rec": "do", "section": "week"}]
        seen = {}
        docket.run_claude = lambda prompt, *a, **k: (seen.update(p=prompt) or json.dumps(reply), False, tmp / "log.json")
        entries, _ = docket.build(drop=True)
        assert '"stale_dropped"' in seen["p"] and ref("old-later") in seen["p"]
        assert [r["ref"] for r in entries[0]["refs"]] == [ref("new-later"), ref("old-later")] and entries[0]["refs"][1]["url"], entries
    print("ok")


if __name__ == "__main__":
    main()
