#!/usr/bin/env python3
"""Each docket entry says who can carry out its action (`by`), and an entry whose item has a prepared draft
carries where it is sent from (`send`): uv run --with pyyaml python tests/test_docket_by.py (no network;
temp folders; the docket agent's reply is canned)."""

import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import docket  # noqa: E402
import lib  # noqa: E402

GMAIL = "https://mail.google.com/mail/?authuser=a@example.com#all?compose=thread-f:1%2Bmsg-a:r2"
SLACK_BODY = "# Reply\n\nNotes.\n\n## Slack draft\n\n```text\nhere it is:\n• one\n• two\n```\n\nMore notes.\n"


def main():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        data, desk = tmp / "data", tmp / "best" / "systems" / "desk"
        for mod in (lib, docket):
            mod.DATA, mod.DESK, mod.BEST = data, desk, tmp / "best"
            mod.now_local = lambda: datetime(2026, 11, 17, 9, 0, tzinfo=timezone.utc)  # a Tuesday
        (data / "dockets").mkdir(parents=True)
        g = desk / "generated" / "2026-11"
        items = {"mail-draft": ({"people": [], "why": "w", "next": "n", "drafted": "2026-11-16T10:00:00+00:00",
                                 "draft": GMAIL, "send_thread": "gmail/1"}, "Body.\n"),
                 "slack-draft": ({"people": [], "why": "w", "next": "n", "drafted": "2026-11-16T10:00:00+00:00",
                                  "draft": "slack", "send_thread": "slack/T00000000/D00000001/1795188579.129519"}, SLACK_BODY),
                 "slack-no-text": ({"people": [], "why": "w", "next": "n", "drafted": "2026-11-16T10:00:00+00:00",
                                    "draft": "slack", "send_thread": "slack/T000/C1"}, "Only notes.\n"),
                 "plain": ({"people": [], "why": "w", "next": "n"}, "Body.\n")}
        for slug, (fm, body) in items.items():
            lib.write_item(g / f"2026-11-15-{slug}.md", fm, body)
        ref = lambda slug: f"systems/desk/generated/2026-11/2026-11-15-{slug}.md"  # noqa: E731
        reply = {"entries": [
            {"refs": [{"ref": ref("mail-draft")}], "title": "Send the mail", "action": "send it", "rec": "do", "by": "agent", "section": "today"},
            {"refs": [{"ref": ref("slack-draft")}], "title": "Send the Slack reply", "action": "send it", "rec": "do", "section": "today"},
            {"refs": [{"ref": ref("slack-no-text")}], "title": "Drop the old draft", "action": "drop it", "rec": "skip", "by": "agent", "section": "today"},
            {"refs": [{"ref": ref("plain")}], "title": "Install it", "action": "install it", "rec": "do", "by": "agent", "section": "today"},
            {"refs": [{"ref": "mail:a", "url": "https://mail.google.com/a"}], "title": "Skim the prep", "rec": "do", "by": "you", "section": "today"},
            {"refs": [{"ref": "mail:b", "url": "https://mail.google.com/b"}], "title": "No by", "rec": "do", "section": "today"},
            {"refs": [{"ref": "mail:c", "url": "https://mail.google.com/c"}], "title": "Bad by", "rec": "do", "by": "someone", "section": "today"}]}
        seen = {}

        def run_claude(prompt, *a, **k):
            seen["prompt"] = prompt
            return json.dumps(reply), False, tmp / "log.json"
        docket.run_claude, docket.inbox, docket.filed_calls = run_claude, lambda: [], lambda since: []
        docket.live_state, docket.waiting_checks = lambda: {}, lambda write: {"closed": [], "waiting": []}  # no live checks in tests
        entries, _ = docket.build()
        by = {e["title"]: e for e in entries}
        # The brief asks for the field, and the agent is told which items have a draft.
        assert "`by`" in seen["prompt"] and '"draft": "slack"' in seen["prompt"], "the docket prompt lacks by or draft"
        # A prepared draft is Alejo's to send whatever the agent said, and carries where it is sent from.
        assert by["Send the mail"]["by"] == "deputy" and by["Send the mail"]["send"] == {"via": "gmail", "url": GMAIL}
        s = by["Send the Slack reply"]
        assert s["by"] == "deputy" and s["send"] == {"via": "slack", "team": "T00000000", "channel": "D00000001",
                                                  "thread_ts": "1795188579.129519", "workspace_url": "https://ai-uplift.slack.com",
                                                  "text": "here it is:\n• one\n• two"}, s
        # Dropping a drafted item is the agent's; a Slack draft with no "## Slack draft" block has no text.
        d = by["Drop the old draft"]
        assert d["by"] == "agent" and d["send"]["text"] is None and d["send"]["thread_ts"] is None and d["send"]["workspace_url"] is None, d
        assert by["Install it"]["by"] == "agent" and "send" not in by["Install it"]
        assert by["Skim the prep"]["by"] == "you" and "send" not in by["Skim the prep"]
        # No value, or one that isn't agent or you: the entry carries none and the page keeps the old behaviour.
        assert "by" not in by["No by"] and "by" not in by["Bad by"]
    print("ok")


if __name__ == "__main__":
    main()
