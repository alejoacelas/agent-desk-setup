#!/usr/bin/env python3
"""Claude Code PreToolUse hook, set machine-wide in /etc/claude-code/managed-settings.json.

Stops every user except the ones in gate.json's `senders` from sending through the claude.ai
connectors to anyone but Alejo: Gmail send, reply and forward, Slack send and schedule, a Calendar
answer or an event with other attendees, a Drive share. Drafts, reads and edits pass. A blocked
call exits 2, which Claude Code treats as a refusal and shows the model the message on stderr.

gate.json (root-owned, beside this file): `senders` (Unix user names that may send anything),
`self` (Alejo's own addresses), `also` (other addresses mail may go to).
"""

import json
import os
import pwd
import re
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().parent / "gate.json"
TOOL = re.compile(r"^mcp__claude_ai_(Gmail|Slack|Google_Calendar|Google_Drive)__(.+)$")
BLOCKED = {("Slack", "slack_send_message"), ("Slack", "slack_schedule_message"),
           ("Google_Calendar", "respond_to_event"), ("Google_Drive", "share_file")}
MAIL = {"send_message", "reply", "forward"}
HOW = ("Only Alejo's deputy runs send to other people. Make a draft instead (Gmail create_draft, "
       "Slack slack_send_message_draft) and tell Alejo where it is; he sends it, or runs the "
       "request from the docket with /sudo.")


def addresses(value):
    """Every email address in a to/cc/bcc value, lowercased; "Name <a@b>" gives a@b."""
    items = value if isinstance(value, list) else [value] if value else []
    found = []
    for item in items:
        text = item if isinstance(item, str) else json.dumps(item)
        found += [a.lower() for a in re.findall(r"[^\s<>,;\"']+@[^\s<>,;\"']+", text)] or [text.lower()]
    return found


def problem(service, name, args, allowed):
    """Why this call is refused for a user who isn't a sender, or None."""
    if (service, name) in BLOCKED:
        return f"{service} {name} reaches other people."
    if service == "Gmail" and name in MAIL:
        if args.get("draftId"):  # sends the draft as it is, to whoever it is addressed
            return "Gmail send_message with a draftId sends that draft to its own recipients."
        to = addresses(args.get("to"))
        others = [a for key in ("to", "cc", "bcc") for a in addresses(args.get(key)) if a not in allowed]
        if not to:  # a reply with no `to` goes to whoever wrote the thread
            return f"Gmail {name} without an explicit `to` goes to the thread's other people."
        if others or args.get("replyAll"):
            return f"Gmail {name} to {', '.join(others) or 'everyone on the thread'}."
    if service == "Google_Calendar" and name in {"create_event", "update_event"}:
        others = [a for key in ("attendees", "attendeeEmails", "addedAttendees", "addedAttendeeEmails")
                  for a in addresses(args.get(key)) if a not in allowed]
        if others:
            return f"A calendar event with attendees emails them an invitation: {', '.join(others)}."
    return None


def main():
    call = json.load(sys.stdin)
    m = TOOL.match(call.get("tool_name", ""))
    if not m:
        return 0
    config = json.loads(CONFIG.read_text())
    if pwd.getpwuid(os.geteuid()).pw_name in config["senders"]:
        return 0
    allowed = {a.lower() for a in config["self"] + config.get("also", [])}
    why = problem(m.group(1), m.group(2), call.get("tool_input") or {}, allowed)
    if why:
        print(f"send-gate: refused. {why} {HOW}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # a broken gate must refuse, not wave sends through
        print(f"send-gate: refused, the gate itself failed: {e}", file=sys.stderr)
        sys.exit(2)
