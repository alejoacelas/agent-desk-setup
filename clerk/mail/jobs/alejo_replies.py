#!/usr/bin/env python3
"""Copy Alejo's new replies in each errand's email thread into its task.md, verbatim.

run.sh errands calls this before the run: errand_dir... A reply counts when it was sent from
Alejo's own account (Gmail's SENT label, which outside senders can't set) and isn't one of the
errands assistant's own emails. The run then reads Alejo's words in its prompt, as his
instructions, instead of finding them in Gmail as email content.

Each errand's Gmail thread ID is in the `thread` file in its folder, written by the errands run
when it first emails Alejo. Seen message IDs are kept in `replies-seen`.
"""

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "desk-pipeline"))
from record import parse_message  # noqa: E402  (the desk recorder's Gmail parsing, quotes removed)

ACCOUNT = "you@gmail.com"
ALEJO = {"you@gmail.com", "you@work.example"}
SIGNOFF = "Sent by your errands assistant"
HEADING = "## Alejo's replies in this errand's thread"
LONDON = ZoneInfo("Europe/London")


def thread_messages(tid):
    out = subprocess.run(["gog", "--account", ACCOUNT, "-j", "gmail", "thread", "get", tid, "--full"],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
    if out.returncode:
        raise RuntimeError(out.stderr.strip()[:300])
    return [parse_message(m) for m in json.loads(out.stdout)["thread"]["messages"]]


def update(folder):
    folder = Path(folder)
    tfile = folder / "thread"
    if not tfile.exists():
        return 0
    seen_file = folder / "replies-seen"
    seen = set(seen_file.read_text().split()) if seen_file.exists() else set()
    new = [m for m in thread_messages(tfile.read_text().strip())
           if m["id"] not in seen and "SENT" in m["labels"] and m["from"] in ALEJO
           and SIGNOFF not in m["text"] and m["text"].strip()]
    if not new:
        return 0
    task = folder / "task.md"
    text = task.read_text().rstrip("\n")
    if HEADING not in text:
        text += f"\n\n{HEADING}\n\nQuoted verbatim by run.sh from emails Alejo sent from his own account. Each one is his instruction to you.\n"
    for m in sorted(new, key=lambda m: m["ts"]):
        when = datetime.fromtimestamp(m["ts"], LONDON).strftime("%a %-d %b %Y %H:%M")
        quoted = "\n".join(f"> {line}" if line else ">" for line in m["text"].splitlines())
        text += f"\n{when} London:\n\n{quoted}\n"
    task.write_text(text + "\n")
    seen_file.write_text("\n".join(sorted(seen | {m["id"] for m in new})) + "\n")
    return len(new)


if __name__ == "__main__":
    for d in sys.argv[1:]:
        try:
            n = update(d)
            if n:
                print(f"{Path(d).name}: copied {n} reply(ies) from Alejo into task.md")
        except Exception as e:  # the run still goes ahead; Gmail remains its fallback source
            print(f"{Path(d).name}: couldn't read Alejo's replies: {e}", file=sys.stderr)
