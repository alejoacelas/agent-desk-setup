#!/usr/bin/env python3
"""Process one Granola call: calls.py <note id> [--force] [--no-share] | calls.py <note id> --email-preview.

Runs jobs/call.md with Claude Code (the summarize-call skill's pipeline), commits the
files to desk, keeps its open questions for the next docket and emails Alejo, to himself
only, the doc with the links he could share (the skill's Step 10). A call recorded to share with
people who weren't on it is prepared for the guest's review and shared with a comment that Alejo
hasn't reviewed it; Alejo is asked on Slack to review it. It alerts him only when a call can't be filed. --email-preview prints a filed call's links email without sending it. record.py starts it in its own systemd unit for each new call. Its status is in calls/<note id>.json in the data folder.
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

from lib import (CONFIG, DESK, FULL_ACCESS, HERE, SHARE, UTC, alert, desk_commit, desk_pull, gog, granola,
                 load, log, read_fm, run_claude, save, slack_dm_alejo, synced_now, thread_index, write_item)

DOTFILES = Path.home() / "best/systems/dotfiles"
ALEJO = "you@example.com"  # the links email goes from and to this address only
MAX_SUGGESTED = 7


def links_email(status):
    """Subject and plain-text body of the links email for a filed call (references/call-links.md)."""
    links = status.get("links") or {}
    names = ", ".join(status.get("participants") or []) or status.get("title") or "your call"
    shared = "shared with " + ", ".join(status["shared_with"]) if status.get("shared_with") else "not shared"
    if status.get("to_share"):
        shared += ", with a comment that you haven't reviewed it for sharing yet"
    filed = (status.get("summary") or "").split("/")[-1][:10]
    lines = [f"Call doc: {status.get('title') or names}", f"{status['gdoc']} ({shared})"]
    any_private = False
    for key, head, cap in (("mentioned", "Mentioned in the call:", None),
                           ("suggested", "You could also share:", MAX_SUGGESTED),
                           ("collected", "Collected for you (unshared docs I made):", None)):
        items = [x for x in links.get(key) or [] if isinstance(x, dict) and x.get("url")][:cap]
        if not items:
            continue
        lines += ["", head]
        for x in items:
            any_private |= bool(x.get("private"))
            mark = " [private]" if x.get("private") else ""
            lines.append(f"- {x.get('title') or x['url']}{mark}: {x['url']}")
            if x.get("note"):
                lines.append(f"  {x['note']}")
    if any_private:
        lines += ["", "[private] means only you can open it so far: check its sharing before you pass it on."]
    return f"Links to share: call with {names}" + (f", {filed}" if filed else ""), "\n".join(lines) + "\n"


def send_links_email(status):
    subject, body = links_email(status)
    gog(ALEJO, "gmail", "send", "--to", ALEJO, "--subject", subject, "--body", body)


def review_message(status):
    """The Slack message asking Alejo to review a call doc that was recorded to share (references/share-prep.md)."""
    held = status["to_share"]
    names = ", ".join(status.get("participants") or []) or status.get("title") or "your call"
    emails = ", ".join(held.get("emails") or []) or "no email found"
    sent = ", ".join(status.get("shared_with") or [])
    where = (f"I shared its doc with {sent}, with a comment that you haven't reviewed it yet" if sent
             else "Its doc is not shared with anyone")
    return (f"The call with {names} looks recorded to share. {where}: {status['gdoc']}\n"
            f"Why: {held.get('evidence') or 'no reason given'}\n"
            f"It has {held.get('suggestions', 0)} suggested edits for what to cut and {held.get('flags', 0)} comments on lines "
            f"the guest may want out. Review it, then message the guest to go through it: {emails}")


def notify_if_final(note_id, status):
    """record.py retries a failed call once; after the last try, tell Alejo instead of giving up silently."""
    if status.get("attempts", 0) < 2:
        return
    reason = (status.get("reason") or "unknown error").strip().splitlines()[0][:200]
    try:
        alert(f"Call {status.get('title') or note_id!r} couldn't be filed after {status['attempts']} tries: {reason}. "
           f"File it with the summarize-call skill, or run `python3 calls.py {note_id} --force` as agent on the server.")
    except Exception as e:
        log(f"call {note_id}: failure alert failed: {e}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("note")
    ap.add_argument("--force", action="store_true", help="process even if old or already filed")
    ap.add_argument("--no-share", action="store_true", help="keep the doc private for this run")
    ap.add_argument("--email-preview", action="store_true", help="print a filed call's links email; send nothing")
    a = ap.parse_args()
    status_name = f"calls/{a.note}.json"
    status = load(status_name)
    if a.email_preview:
        if not status.get("gdoc"):
            sys.exit(f"call {a.note} has no filed doc in {status_name}")
        subject, body = links_email(status)
        print(f"To: {ALEJO}\nFrom: {ALEJO}\nSubject: {subject}\n\n{body}")
        return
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
    # The run has full access and also closes prep items: commit whatever it wrote, even when it failed, so
    # nothing is left to block the next job's pull.
    message = f"Partly filed call {a.note}: the run failed (agent server)"
    try:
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
        for p in sorted(sum_path.parent.glob("*.md")):  # the summary and transcript copy the Granola note: say when
            fm_p, body_p = read_fm(p)
            if str(fm_p.get("thread") or "") == a.note:
                fm_p["synced"] = synced_now()
                write_item(p, fm_p, body_p)
        names = ", ".join(out.get("participants") or []) or note.get("title")
        message = f"File call with {names} (agent server)"
    finally:
        desk_commit(message, ["."])
    # No alert: a filed call needs nothing from Alejo now. Its questions go to the next docket.
    shutil.rmtree(scratch, ignore_errors=True)
    status.update(gdoc=out["gdoc"], summary=out.get("summary"), shared_with=out.get("shared_with") or [],
                  participants=out.get("participants") or [], questions=out.get("questions") or [],
                  links=out.get("links") if isinstance(out.get("links"), dict) else {})
    held = out.get("to_share")
    status["to_share"] = held if isinstance(held, dict) else None
    if status["to_share"] and not status.get("review_asked"):
        try:  # a failure is an alert on the docket page, so the review request is never lost
            slack_dm_alejo(review_message(status))
            status["review_asked"] = datetime.now(UTC).isoformat(timespec="seconds")
        except Exception as e:
            log(f"call {a.note}: review message failed: {e}")
            alert(f"Slack message failed ({e}). " + review_message(status))
    if CONFIG.get("call_links_email", True) and not status.get("emailed"):
        try:  # after the doc is shared; a failure leaves the call filed and is kept in its status
            send_links_email(status)
            status["emailed"] = datetime.now(UTC).isoformat(timespec="seconds")
        except Exception as e:
            log(f"call {a.note}: links email failed: {e}")
            status["email_error"] = str(e)[:300]
    finish("done", filed=datetime.now(UTC).isoformat(timespec="seconds"), log=str(logf))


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
