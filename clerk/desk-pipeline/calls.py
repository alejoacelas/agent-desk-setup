#!/usr/bin/env python3
"""Process one Granola call: calls.py <note id> [--force] [--no-share].

Runs jobs/call.md with Claude Code (the summarize-call skill's pipeline), commits the
files to desk and sends Alejo a short Slack DM with the doc link. record.py starts it in
its own systemd unit for each new call. Its status is in calls/<note id>.json in the data folder.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from lib import (CONFIG, DESK, FULL_ACCESS, HERE, SHARE, UTC, desk_commit, desk_pull, dm, granola,
                 load, log, open_link, read_fm, run_claude, save, thread_index)

DOTFILES = Path.home() / "best/stash/dotfiles"


def notify_if_final(note_id, status):
    """record.py retries a failed call once; after the last try, tell Alejo instead of giving up silently."""
    if status.get("attempts", 0) < 2:
        return
    reason = (status.get("reason") or "unknown error").strip().splitlines()[0][:200]
    try:
        dm(f"Call {status.get('title') or note_id!r} couldn't be filed after {status['attempts']} tries: {reason}. "
           f"File it with the summarize-call skill, or run `python3 calls.py {note_id} --force` as agent on the server.")
    except Exception as e:
        log(f"call {note_id}: failure DM failed: {e}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("note")
    ap.add_argument("--force", action="store_true", help="process even if old or already filed")
    ap.add_argument("--no-share", action="store_true", help="keep the doc private for this run")
    a = ap.parse_args()
    status_name = f"calls/{a.note}.json"
    status = load(status_name)
    status["attempts"] = status.get("attempts", 0) + 1
    status["started"] = datetime.now(UTC).isoformat()
    save(status_name, {**status, "status": "running"})  # so a crash still counts as an attempt

    def finish(state, **extra):
        status.update(status=state, **extra)
        save(status_name, status)
        log(f"call {a.note}: {state} {extra}")
        if state == "failed":
            notify_if_final(a.note, status)

    note = granola(f"notes/{a.note}", include="transcript")
    status["title"] = note.get("title")
    event = note.get("calendar_event") or {}
    when = event.get("scheduled_start_time") or note.get("created_at")
    if not a.force:
        if datetime.fromisoformat(when.replace("Z", "+00:00")) < datetime.now(UTC) - timedelta(days=3):
            return finish("skipped", reason=f"call on {when[:10]} is over three days old")
        desk_pull()
        if a.note in thread_index():
            return finish("skipped", reason="already filed")
    if not note.get("transcript"):
        return finish("failed", reason="no transcript yet")

    subprocess.run(["git", "-C", str(DOTFILES), "pull", "-q", "--ff-only"], capture_output=True)
    scratch = SHARE / "calls" / a.note
    scratch.mkdir(parents=True, exist_ok=True)
    share = CONFIG["share_call_docs"] and not a.no_share
    attendees = note.get("attendees") or []
    invitees = event.get("invitees") or []
    prompt = (HERE / "jobs/call.md").read_text() + f"""

## This call

- Granola note id: {a.note}
- Granola web URL: {note.get('web_url')}
- Title: {note.get('title')}
- Scheduled: {when}
- Attendees in Granola: {json.dumps(attendees, ensure_ascii=False)}
- Calendar invitees: {json.dumps(invitees, ensure_ascii=False)}; organiser: {event.get('organiser')}
- Scratch folder for files passed to gog: {scratch}
- Sharing: {'on' if share else 'off'}
"""
    os.environ["GRANOLA_API_BASE"] = "http://127.0.0.1:8790/granola/v1"
    result, is_error, logf = run_claude(prompt, FULL_ACCESS, DESK, f"call-{a.note}")
    m = re.search(r"\{.*\}", result or "", re.S)
    try:
        out = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        out = {}
    sum_path = DESK / out.get("summary", "-")
    if is_error or not out.get("gdoc") or not sum_path.is_file():
        return finish("failed", reason=(result or "")[-500:], log=str(logf))
    fm, _ = read_fm(sum_path)
    if not fm.get("gdoc"):
        return finish("failed", reason="summary has no gdoc:", log=str(logf))

    names = ", ".join(out.get("participants") or []) or note.get("title")
    desk_commit(f"File call with {names} (agent server)", ["comms", "people"])
    shared = out.get("shared_with") or []
    lines = [f"Call with {names} filed: <{out['gdoc']}|Google Doc> · <{open_link(sum_path)}|summary>"]
    lines.append(f"Shared with {', '.join(shared)}; Google emailed them." if shared
                 else "Not shared with anyone." if not share else "Not shared: no confirmed email.")
    for q in out.get("questions") or []:
        lines.append(f"• {q}")
    dm("\n".join(lines))
    shutil.rmtree(scratch, ignore_errors=True)
    finish("done", gdoc=out["gdoc"], summary=out.get("summary"), shared_with=shared, log=str(logf))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # mark the run failed, so record.py retries it
        note_id = next(x for x in sys.argv[1:] if not x.startswith("-"))
        st = load(f"calls/{note_id}.json")
        st.update(status="failed", reason=f"{type(e).__name__}: {e}"[:500])
        save(f"calls/{note_id}.json", st)
        notify_if_final(note_id, st)
        raise
