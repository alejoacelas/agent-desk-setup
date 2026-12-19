#!/usr/bin/env python3
"""A decision on a mail entry carries to later mail on the same matter (friction mail-decision-per-thread):
the page's skip and done keys record the entry's title, sender and decision, the docket agent gets the mail
decided in the last 30 days, and both briefs say what to do with them.
python3 tests/test_mail_decisions.py (no network; temp folders)."""

import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import docket  # noqa: E402
import lib  # noqa: E402
import replies  # noqa: E402


def main():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        data, mail = tmp / "data", tmp / "mail"
        (data / "dockets").mkdir(parents=True)
        mail.mkdir()
        for mod in (lib, replies, docket):
            mod.DATA = data
            mod.now_local = lambda: datetime(2026, 11, 23, 9, 0, tzinfo=timezone.utc)
        replies.MAIL_DATA, docket.MAIL_DATA = mail, str(mail)
        gog_calls = []
        replies.gog = lambda *a: gog_calls.append(a) or ""
        (mail / "2026-11-20.json").write_text(json.dumps({"inbox": [
            {"thread_id": "fr1", "from": "Freedom <noreply@example.org>", "subject": "Your renewal failed", "date": "2026-11-18T10:00:00Z"}],
            "summary": [{"thread_id": "old1", "from": "EE <noreply@example.org>", "subject": "Your bill", "date": "2026-11-10T10:00:00Z"}]}))

        # The page's skip and done keys keep the title, sender, subject and decision of a mail entry.
        failed = replies.skip_or_snooze({"title": "Freedom · renewal failed", "refs": [{"ref": "mail:fr1"}]}, done=True)
        assert not failed and gog_calls, (failed, gog_calls)
        dec = lib.load("page-decisions.json")
        assert dec["mail:fr1"] == {"skip": "2026-11-23", "decision": "done", "title": "Freedom · renewal failed",
                                   "from": "Freedom <noreply@example.org>", "subject": "Your renewal failed",
                                   "date": "2026-11-18T10:00:00Z"}, dec
        replies.skip_or_snooze({"title": "Unknown thread", "refs": [{"ref": "mail:zz"}]})
        assert lib.load("page-decisions.json")["mail:zz"] == {"skip": "2026-11-23", "decision": "skip", "title": "Unknown thread"}
        replies.skip_or_snooze({"title": "Snoozed", "refs": [{"ref": "mail:sn"}]}, until="2026-11-30")
        assert lib.load("page-decisions.json")["mail:sn"] == {"until": "2026-11-30"}
        assert json.loads((mail / "snoozed.json").read_text()) == {"sn": "2026-11-30"}

        # Older records (only a skip date) take the title the docket showed and the sender from the week files;
        # decisions over 30 days old and snoozes are left out.
        dec = lib.load("page-decisions.json")
        dec |= {"mail:old1": {"skip": "2026-11-12"}, "mail:ancient": {"skip": "2026-10-01"}}
        lib.save("page-decisions.json", dec)
        lib.save("dockets/2026-11-12.json", {"date": "2026-11-12", "entries": [
            {"n": 1, "title": "EE · bill ready", "refs": [{"ref": "mail:old1"}]}]})
        got = {x["ref"]: x for x in docket.decided_mail()}
        assert set(got) == {"mail:fr1", "mail:zz", "mail:old1"}, got
        assert got["mail:old1"] == {"ref": "mail:old1", "title": "EE · bill ready", "from": "EE <noreply@example.org>",
                                    "subject": "Your bill", "decision": "skip", "decided": "2026-11-12"}, got
        assert got["mail:fr1"]["decision"] == "done" and got["mail:fr1"]["from"] == "Freedom <noreply@example.org>"
        assert [x["ref"] for x in docket.decided_mail()][-1] == "mail:old1"  # newest decision first

        # The docket agent gets them under "This run", and never sees a held thread in its inbox.
        seen = {}
        docket.pending_items = lambda: []
        docket.inbox = lambda: []
        docket.live_state, docket.waiting_checks = lambda: {}, lambda write: {"closed": [], "waiting": []}  # no live checks in tests
        docket.run_claude = lambda prompt, *a: (seen.setdefault("prompt", prompt), '{"entries": []}', False, None)[1:]
        docket.build()
        run = json.loads(seen["prompt"].split("## This run\n\n", 1)[1])
        assert {x["ref"] for x in run["mail_decided"]} == {"mail:fr1", "mail:zz", "mail:old1"}, run

    here = Path(lib.HERE)
    brief = (here / "jobs" / "docket.md").read_text()
    assert "`mail_decided`" in brief and "new deadline or a new ask" in brief
    reply = (here / "jobs" / "reply.md").read_text()
    assert "page-decisions.json" in reply and "standing.md" in reply and "final notices" in reply
    agent = (here.parent / "mail" / "agent-brief.md").read_text()
    assert "will keep mailing" in agent
    print("ok")


if __name__ == "__main__":
    main()
