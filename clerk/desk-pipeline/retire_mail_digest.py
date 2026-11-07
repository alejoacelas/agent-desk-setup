#!/usr/bin/env python3
"""Retire the mail digest once the docket has run cleanly on 1, 2 and 3 November 2026.

Runs once, as alejo, from desk-retire-mail-digest.timer on 4 November. If all three docket runs
succeeded it: stops the mail digest's 07:00 run (gmail-digest.timer) and keeps a 07:00 sort in its
place (gmail-sort-morning.timer); takes the review page off https://agent-server.../mail. The
review page's process keeps running, because it also watches for mail Alejo forwards to
you+ai@gmail.com; the docket reports those. Either way it DMs Alejo the outcome.
"""

import json
import os
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

DAYS = ["2026-11-01", "2026-11-02", "2026-11-03"]
DATA = Path("/home/agent/.local/share/desk-pipeline")
AGENT_UID = subprocess.run(["id", "-u", "agent"], capture_output=True, text=True).stdout.strip()


def agent_systemctl(*args):
    return subprocess.run(["sudo", "-u", "agent", f"XDG_RUNTIME_DIR=/run/user/{AGENT_UID}", "systemctl", "--user", *args],
                          capture_output=True, text=True)


def dm(text):
    channel = json.loads((DATA / "state.json").read_text())["dm_channel"]
    data = urllib.parse.urlencode({"channel": channel, "text": text}).encode()
    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790/slack-bot/chat.postMessage", data=data), timeout=30)


def main():
    runs = json.loads((DATA / "docket-runs.json").read_text()) if (DATA / "docket-runs.json").exists() else {}
    bad = [f"{d}: {runs.get(d, {}).get('error') or runs.get(d, {}).get('generate_error') or 'no run recorded'}"
           for d in DAYS if runs.get(d, {}).get("status") != "ok"]
    if bad:
        dm("Mail digest not retired: the docket didn't run cleanly on " + "; ".join(bad) +
           ". It keeps running at 07:00. To retire it by hand, run "
           "`python3 /home/agent/work/clerk/desk-pipeline/retire_mail_digest.py --force` as alejo on the server.")
        return 1
    steps = [
        agent_systemctl("disable", "--now", "gmail-digest.timer"),
        agent_systemctl("enable", "--now", "gmail-sort-morning.timer"),
        subprocess.run(["sudo", "tailscale", "serve", "--https=443", "--set-path=/mail", "off"], capture_output=True, text=True),
    ]
    failed = [s.stderr.strip()[:200] for s in steps if s.returncode]
    dm("Mail digest retired: the docket ran cleanly on 1–3 Nov. The 07:00 mail digest run is off "
       "(Gmail still sorts at 07:00), and the review page is off /mail; mail needing you is in the docket."
       + (" Some steps failed: " + "; ".join(failed) if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    import sys
    if "--force" in sys.argv:
        DAYS.clear()
    sys.exit(main())
