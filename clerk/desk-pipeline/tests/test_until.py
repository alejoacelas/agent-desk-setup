#!/usr/bin/env python3
"""A friction or item that waits on a condition names it in `until:`; the docket job closes it when the check
passes, and it stays out of the docket: uv run -q --with pyyaml python tests/test_until.py (no network; temp
folders; the broker's status, Gmail and systemd are canned)."""

import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import docket  # noqa: E402
import lib  # noqa: E402
import live  # noqa: E402
import until  # noqa: E402

LOG = """# Frictions

Header text.

## 2026-11-20 xai-no-route

- status: open
- until: route xai live
- seen: 20 Nov reply run
- what: the bookmark search has no xAI key.
- fix: Alejo saves item `xai` in `server-agents`.

## 2026-11-21 vercel-no-route

- status: open
- until: route vercel live
- what: no Vercel route.

## 2026-12-02 chrome-tab-handoff-lost

- status: open
- what: no check; Alejo decides.

## 2026-11-01 old

- status: fixed 2026-11-02 (done)
- until: route xai live
"""


def main():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        data, desk = tmp / "data", tmp / "best" / "systems" / "desk"
        for mod in (lib, docket):
            mod.DATA, mod.DESK, mod.BEST = data, desk, tmp / "best"
            mod.now_local = lambda: datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
        lib.FRICTIONS = tmp / "frictions.md"
        lib.FRICTIONS.write_text(LOG)
        (data / "dockets").mkdir(parents=True)
        live.broker_status = lambda timeout=5: {"xai": {"state": "live", "reason": None},
                                                "mac-run": {"state": "readable", "reason": None},
                                                "slack-x": {"state": "rejected", "reason": "probe got 401"}}
        live.unit_states = lambda units: {"signal-receive": ("success", "Thu"), "whatsapp-receive": ("exit-code", "Thu")}
        sent = {"thread": {"messages": [{"labelIds": ["INBOX"], "internalDate": "1796009426000"},
                                         {"labelIds": ["SENT"], "internalDate": "1796299930000"}]}}  # sent 3 Dec 2026
        lib.gog = lambda account, *args, timeout=300: json.dumps(sent)
        lib.CONFIG["gmail_accounts"] = ["a@example.com"]

        # Each kind of check, passing, failing and unknown.
        marker = tmp / "marker"
        assert until.check("route xai live")[0] is True
        assert until.check("route mac-run live")[0] is True  # a route with no probe is readable at best
        assert until.check("route slack-x live") == (False, "/_status reports `slack-x` rejected (probe got 401)")
        assert until.check("route vercel live") == (False, "/_status lists no route `vercel`")
        assert until.check(f"file {marker} exists")[0] is False
        assert until.check("unit signal-receive ok")[0] is True and until.check("unit whatsapp-receive ok")[0] is False
        assert until.check("unit nope ok")[0] is None
        assert until.check("gmail sent abc", "2026-11-30")[0] is True
        assert until.check("gmail sent abc", "2026-12-04")[0] is False  # his message is from before the entry
        assert until.check("when Alejo feels like it")[0] is None and "route <name> live" in until.check("nonsense")[1]

        def gone(*a, **k):
            raise OSError("connection refused")
        keep, live.broker_status = live.broker_status, gone
        assert until.check("route xai live")[0] is None  # an unanswered check closes nothing
        live.broker_status = keep

        g = desk / "generated" / "2026-12"
        lib.write_item(g / "2026-12-01-install-reader.md", {"people": [], "why": "w", "next": "install it (do)", "until": f"file {marker} exists"}, "Body.\n")
        lib.write_item(g / "2026-12-02-plain.md", {"people": [], "why": "w", "next": "n"}, "Body.\n")
        ref = "systems/desk/generated/2026-12/2026-12-01-install-reader.md"

        # A dry run (preview, test docket) reports and writes nothing.
        out = until.apply(write=False)
        assert [c["ref"] for c in out["closed"]] == ["friction:2026-11-20-xai-no-route"], out
        assert {c["ref"] for c in out["waiting"]} == {"friction:2026-11-21-vercel-no-route", ref}, out
        assert lib.FRICTIONS.read_text() == LOG

        # The real docket closes what passed, with the check's result, and leaves the rest as written.
        seen = {}
        docket.run_claude = lambda prompt, *a, **k: (seen.update(p=prompt) or '{"entries": []}', False, tmp / "log.json")
        docket.inbox, docket.filed_calls, docket.live_state = lambda: [], lambda since: [], lambda: {"route xai": "ok: live"}
        committed = []
        docket.desk_commit = lambda message, paths: committed.append(message)
        docket.commit_frictions = lambda which: committed.append(which)
        docket.build(drop=True)
        text = lib.FRICTIONS.read_text()
        assert "- status: fixed 2026-12-03 (closed by its check, `route xai live`: /_status reports `xai` live)\n- until: route xai live\n- seen: 20 Nov" in text, text
        assert text.count("- status: open") == 2 and "- status: fixed 2026-11-02 (done)" in text, text
        assert len(committed) == 2, committed
        run = json.loads(seen["p"].split("## This run\n\n", 1)[1])
        assert [c["ref"] for c in run["checks"]["closed"]] == ["friction:2026-11-20-xai-no-route"], run["checks"]
        assert {c["ref"] for c in run["checks"]["waiting"]} == {"friction:2026-11-21-vercel-no-route", ref}, run["checks"]
        assert run["live"] == {"route xai": "ok: live"} and {i["ref"] for i in run["items"]} == {ref, ref.replace("01-install-reader", "02-plain")}

        # Once the item's condition holds, the next docket closes it and no longer lists it.
        marker.write_text("x")
        docket.build(drop=True)
        fm, _ = lib.read_fm(g / "2026-12-01-install-reader.md")
        assert str(fm["closed"]) == "2026-12-03" and fm["outcome"] == "done" and "closed by its check" in fm["done_evidence"], fm
        run = json.loads(seen["p"].split("## This run\n\n", 1)[1])
        assert [i["ref"] for i in run["items"]] == [ref.replace("01-install-reader", "02-plain")], run["items"]
        assert [c["ref"] for c in run["checks"]["closed"]] == [ref] and len(run["checks"]["waiting"]) == 1

        # A check that breaks never holds the docket up.
        until.apply = gone
        docket.build(drop=True)
        assert json.loads(seen["p"].split("## This run\n\n", 1)[1])["checks"]["error"]

    # The briefs say how to write one, and the frictions log's header names the line.
    here = Path(__file__).resolve().parent.parent
    assert "until:" in (here / "jobs/reply.md").read_text() and "until" in (here / "jobs/docket.md").read_text()
    assert "- until:" in (here.parent / "frictions.md").read_text().split("\n## ", 1)[0]
    print("ok")


if __name__ == "__main__":
    main()
