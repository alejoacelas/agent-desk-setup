#!/usr/bin/env python3
"""Copy Alejo's calendar into desk, so agents read what is booked from a file that says when it was synced
instead of from an item's prose ("the call is on Thursday" stays in an item after the call moves).

calendar/YYYY-MM/YYYY-MM-DD.md, one file per day that has events, from the primary calendar of his personal
Google account (`calendar_account` in config.json), BACK days back to AHEAD days ahead. Each run rewrites the
days whose events changed and removes a day file once its events are gone, so the window always matches the
calendar; older files stay as they last were. Times are in the calendar's own time zone. `synced:` is when the
day's copy last changed; whether the job still runs is `live.py`'s `copy desk calendar` line.

desk-calendar.timer runs it hourly. `--dry-run` prints the day files and writes nothing.
"""

import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta

from lib import CONFIG, DESK, calendar_tz, desk_commit, desk_pull, gog, log, run_job, stamp_synced

BACK, AHEAD = 14, 60
FOLDER = "calendar"


def fetch(account, first, last, tz):
    """Every event from `first` to `last` (dates, inclusive), recurring ones as their single occurrences."""
    start = datetime.combine(first, datetime.min.time(), tz)
    end = datetime.combine(last + timedelta(days=1), datetime.min.time(), tz)
    out = json.loads(gog(account, "-j", "calendar", "events", "--from", start.isoformat(), "--to", end.isoformat(),
                         "--all-pages", "--max", "250"))
    return out.get("events") or []


def when(e, tz):
    """(day it is filed under, text for its heading, sort key). An all-day event has only dates."""
    s, f = e.get("start") or {}, e.get("end") or {}
    if s.get("date"):
        last = date.fromisoformat(f["date"]) - timedelta(days=1) if f.get("date") else None  # the end date is exclusive
        span = f" to {last.isoformat()}" if last and last.isoformat() != s["date"] else ""
        return s["date"], f"All day{span}", "00:00"
    a = datetime.fromisoformat(s["dateTime"].replace("Z", "+00:00")).astimezone(tz)
    b = datetime.fromisoformat(f["dateTime"].replace("Z", "+00:00")).astimezone(tz) if f.get("dateTime") else None
    ends = "" if not b else f"–{b:%H:%M}" if b.date() == a.date() else f"–{b:%Y-%m-%d %H:%M}"
    return a.date().isoformat(), f"{a:%H:%M}{ends}", f"{a:%H:%M}"


def one_line(text, limit=600):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def event_block(e, tz):
    _, clock, _ = when(e, tz)
    lines = [f"## {clock} · {one_line(e.get('summary') or '(no title)', 200)}", ""]
    guests = e.get("attendees") or []
    me = next((a for a in guests if a.get("self")), None)
    others = [f"{a.get('displayName') or a.get('email')} ({a.get('responseStatus') or 'no answer'})"
              for a in guests if not a.get("self") and not a.get("resource")]
    if others:
        lines.append("- with: " + ", ".join(others[:30]) + (f" and {len(others) - 30} more" if len(others) > 30 else ""))
    if me:
        lines.append(f"- Alejo: {me.get('responseStatus') or 'no answer'}")
    organizer = (e.get("organizer") or {})
    if organizer.get("email") and not organizer.get("self"):
        lines.append(f"- organised by: {organizer.get('displayName') or organizer['email']}")
    video = next((p.get("uri") for p in (e.get("conferenceData") or {}).get("entryPoints") or [] if p.get("entryPointType") == "video"), None)
    where = [x for x in (one_line(e.get("location"), 200), video) if x]
    if where:
        lines.append("- where: " + ", ".join(where))
    if e.get("status") and e["status"] != "confirmed":
        lines.append(f"- status: {e['status']}")
    if e.get("recurringEventId"):
        lines.append("- repeats")
    if e.get("htmlLink"):
        lines.append(f"- event: {e['htmlLink']}")
    if e.get("updated"):
        lines.append(f"- changed: {e['updated'][:16].replace('T', ' ')} UTC")
    if e.get("description"):
        lines += ["", one_line(e["description"])]
    return "\n".join(lines)


def render(day, events, account, tz):
    d = date.fromisoformat(day)
    events = sorted(events, key=lambda e: (when(e, tz)[2], e.get("summary") or "", e.get("id") or ""))
    head = ["---", f"date: {day}", f"source: calendar {account}", f"tz: {tz}", f"events: {len(events)}", "---", "",
            f"# Calendar, {d.strftime('%A')} {d.day} {d.strftime('%B %Y')}", "", ""]
    return "\n".join(head) + "\n\n".join(event_block(e, tz) for e in events) + "\n"


def sync(today=None, dry_run=False):
    """Bring the window's day files in line with the calendar. Returns (written, removed) paths."""
    tz = calendar_tz()
    account = CONFIG["calendar_account"]
    today = today or datetime.now(tz).date()
    first, last = today - timedelta(days=BACK), today + timedelta(days=AHEAD)
    by_day = {}
    for e in fetch(account, first, last, tz):
        if e.get("status") == "cancelled" or not (e.get("start") or {}):
            continue
        by_day.setdefault(when(e, tz)[0], []).append(e)
    written, removed = [], []
    day = first
    while day <= last:
        name = day.isoformat()
        path = DESK / FOLDER / name[:7] / f"{name}.md"
        events = by_day.get(name)
        if dry_run:
            if events:
                print(render(name, events, account, tz))
        elif events:
            text = stamp_synced(render(name, events, account, tz), path.read_text() if path.exists() else None)
            if text:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
                written.append(path)
        elif path.exists():  # the day's events were moved or deleted: the copy must not keep saying otherwise
            path.unlink()
            removed.append(path)
        day += timedelta(days=1)
    return written, removed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="print the day files; write and commit nothing")
    a = ap.parse_args()
    if a.dry_run:
        sync(dry_run=True)
        return 0
    desk_pull()
    written, removed = sync()
    log(f"calendar: {len(written)} day file(s) updated, {len(removed)} removed")
    if written or removed:
        desk_commit(f"Calendar: {len(written)} day file(s) updated, {len(removed)} removed", [FOLDER])
    return 0


if __name__ == "__main__":
    sys.exit(run_job("calendar", main))
