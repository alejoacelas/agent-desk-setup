#!/usr/bin/env python3
"""The daily docket: at 8 am in his calendar's time zone, Alejo gets a Slack DM linking to the docket page
(docket_page.py), where he acts on each entry. What those actions did is posted in the DM's thread.

desk-docket.timer runs this every 15 minutes; it sends once a day, at the first run at or after
08:00 local time. `--test` sends a docket labelled as a test now, without marking the day done;
`--dry-run` prints it instead; `--preview` saves it for the page without sending. A source record.py has alerted about heads the docket while it fails.
Each docket's numbered entries are saved in dockets/<date>.json for replies.py.
"""

import argparse
import json
import re
import sys
import traceback
from datetime import datetime, timedelta
from pathlib import Path

import generate
from lib import (CONFIG, DATA, DESK, FRICTIONS, UTC, alert_lines, calendar_tz, dm, gog, load, log, now_local, open_link,
                 job_result, pending_items, restricted_access, run_claude, save, HERE)

MAIL_DATA = "/home/agent/.local/share/gmail-review"


def inbox(days=14):
    """Mail the sorter kept for Alejo: the `inbox` records in its week files from the last `days` days,
    each marked with whether the thread is still in the Gmail inbox (Alejo or the sorter may have
    archived it since). The sorter's list, not Gmail's inbox, so old mail it never sorted stays out."""
    since = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    records = {}
    for f in sorted(Path(MAIL_DATA).glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].json")):
        try:
            week = json.loads(f.read_text())
        except (json.JSONDecodeError, OSError) as e:
            log(f"inbox: {f.name}: {e}")
            continue
        for r in week.get("inbox") or []:
            if r.get("thread_id") and (r.get("date") or "") >= since:
                records[r["thread_id"]] = {k: r.get(k) for k in ("thread_id", "from", "subject", "date", "line", "reason", "url")}
    try:
        found = json.loads(gog(CONFIG["calendar_account"], "-j", "gmail", "search", "in:inbox", "--max", "100"))
        in_inbox = {t["id"] for t in found.get("threads") or []}
    except RuntimeError as e:
        log(f"inbox: {e}")
        in_inbox = None
    for r in records.values():
        r["in_gmail_inbox"] = None if in_inbox is None else r["thread_id"] in in_inbox
    return sorted(records.values(), key=lambda r: r["date"] or "", reverse=True)


def page_holds():
    """Mail refs Alejo skipped or snoozed on the docket page (page-decisions.json, written by replies.py once
    the action is applied): skipped refs stay out for good, snoozed ones until their date."""
    today = now_local().date().isoformat()
    out = set()
    for ref, d in load("page-decisions.json", {}).items():
        if d.get("skip") or (d.get("until") or "") > today:
            out.add(ref)
    return out


def weekly_day(now):
    return now.strftime("%A") == CONFIG.get("weekly_day", "Friday")


def build(test=False):
    now = now_local()
    items = pending_items()
    holds = page_holds()
    mail = [r for r in inbox() if f"mail:{r['thread_id']}" not in holds]
    last = load("state.json").get("last_docket")
    prompt = (HERE / "jobs/docket.md").read_text() + "\n\n## This run\n\n" + json.dumps({
        "now": now.isoformat(timespec="minutes"),
        "weekly_day": weekly_day(now),
        "previous_docket": last,
        "mail_data_folder": MAIL_DATA,
        "frictions_log": str(FRICTIONS),
        "left_out_by_alejo": sorted(holds),
        "items": [{"ref": i["path"], **{k: i["fm"].get(k) for k in ("people", "why", "next", "from", "recurring", "queued")},
                             "start": i["start"]} for i in items],
        "inbox": mail,
    }, indent=1, ensure_ascii=False, default=str)
    result, is_error, logf = run_claude(prompt, restricted_access(), DESK, "docket")
    m = re.search(r"\{.*\}", result or "", re.S)
    if is_error or not m:
        raise RuntimeError(f"docket agent failed; log {logf}: {(result or '')[-300:]}")
    out = json.loads(m.group(0))
    item_refs = {i["path"] for i in items}
    entries, held = [], list(out.get("held") or [])
    for e in out.get("entries", []):
        if not weekly_day(now) and (e.get("weekly") or e.get("section") == "later"):
            # Nothing pressing: shown on the weekly day only, whatever the agent did with it.
            held += [r.get("ref") for r in e.get("refs") or [] if r.get("ref")]
            continue
        refs = [r for r in e.get("refs") or [] if r.get("ref") and r["ref"] not in holds]
        if not refs or not e.get("title"):
            continue
        for r in refs:
            if r["ref"] in item_refs:
                r["url"] = open_link(DESK.parent / r["ref"])
            elif not str(r.get("url", "")).startswith("https://"):
                r["url"] = None
        rec = e.get("rec") if e.get("rec") in ("do", "skip", "defer") else "do"
        verdict = {"do": "(do)", "skip": "(skip)", "defer": f"(defer to {e.get('snooze')})"}[rec]
        entries.append({"n": len(entries) + 1, "refs": refs, "ref": refs[0]["ref"], "url": refs[0].get("url"),
                        "title": e["title"].strip(), "why": (e.get("why") or "").strip(),
                        "action": (e.get("action") or "").strip(), "rec": rec, "snooze": e.get("snooze"),
                        "detail": (e.get("detail") or "").strip(), "date": e.get("date"),
                        "section": e.get("section") if e.get("section") in SECTIONS else "week",
                        "weekly": bool(e.get("weekly")),
                        # The plain-text line replies.py and plain Slack replies work from.
                        "line": f"{e['title'].strip()} · {(e.get('why') or '').strip()} · {(e.get('action') or '').strip()} {verdict}"})
    return entries, out.get("mail_note", ""), held


SECTIONS = ("today", "week", "later", "fix")


def page_url(name):
    return CONFIG["docket_page"] + "?d=" + name


def render(name, entries, mail_note, held, test=False, alerts=()):
    head = f"*{'TEST docket, not the 8 am one' if test else 'Docket'} · {now_local():%A %-d %B}*"
    lines = [head, ""] + ([*alerts, ""] if alerts else [])
    count = f"{len(entries)} {'entry' if len(entries) == 1 else 'entries'}"
    if held:
        count += f", {len(held)} low-priority held for {CONFIG.get('weekly_day', 'Friday')}"
    if CONFIG.get("docket_page_dm"):
        lines.append(f"<{page_url(name)}|Open the docket> · {count}")
    else:  # numbered lines in the DM itself, until the page takes over
        lines += [f"{e['n']}. {e['line']}" + (f" · <{e['url']}|open>" if e.get("url") else "") for e in entries]
        lines += ["", f"<{page_url(name)}|Same docket on the page> · {count}"]
    if mail_note:
        lines += ["", mail_note]
    lines += ["", "_What the page's actions did is posted in this thread. You can also reply here in plain words._"]
    return "\n".join(lines)


def send(entries, mail_note, held, test=False):
    now = now_local()
    name = f"{now.date()}{'-test' if test else ''}"
    record = {"date": now.date().isoformat(), "test": test, "channel": load("state.json")["dm_channel"],
              "entries": entries, "held": held, "mail_note": mail_note}
    save(f"dockets/{name}.json", record)  # before the DM, so the page works as soon as the link arrives
    ts = dm(render(name, entries, mail_note, held, test, alert_lines()))
    record.update(ts=ts, sent_at=datetime.now(UTC).isoformat(), handled=ts)
    save(f"dockets/{name}.json", record)
    return ts


def preview():
    """Build today's docket and save it as dockets/<date>-preview.json for the page, without sending anything.
    The page shows it with actions turned off."""
    entries, note, held = build()
    name = f"{now_local().date()}-preview"
    save(f"dockets/{name}.json", {"date": now_local().date().isoformat(), "preview": True, "entries": entries,
                                   "held": held, "mail_note": note})
    print(page_url(name))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true", help="send a docket labelled as a test now")
    ap.add_argument("--dry-run", action="store_true", help="print today's docket instead of sending it")
    ap.add_argument("--test-alerts", action="store_true", help="with --dry-run: head it with record.py --test-alerts' alerts")
    ap.add_argument("--preview", action="store_true", help="save today's docket for the page, actions off, without sending")
    a = ap.parse_args()
    calendar_tz()
    if a.preview:
        preview()
        return 0
    if a.dry_run:
        entries, note, held = build()
        print(render(f"{now_local().date()}", entries, note, held, alerts=alert_lines(a.test_alerts)))
        print(json.dumps(entries, indent=1, ensure_ascii=False))
        return 0
    now = now_local()
    today = now.date().isoformat()
    st = load("state.json")
    st["tz"] = str(now.tzinfo)
    save("state.json", st)
    runs = load("docket-runs.json")
    status = runs.get(today, {})
    # Morning generation from 07:30, so the docket itself goes out at 08:00.
    if not a.test and now.hour * 60 + now.minute >= CONFIG["docket_hour"] * 60 - 30 and st.get("generated_day") != today:
        try:
            generate.run(morning=True)
            status.pop("generate_error", None)
            job_result("generate", None)
        except Exception as e:
            traceback.print_exc()
            status["generate_error"] = str(e)[:300]
            job_result("generate", e)
        st = load("state.json")
        st["generated_day"] = today
        save("state.json", st)
        runs[today] = status
        save("docket-runs.json", runs)
    if not a.test and (now.hour < CONFIG["docket_hour"] or st.get("docket_day") == today):
        return
    try:
        entries, note, held = build(a.test)
        sent = bool(entries or alert_lines() or a.test)
        if sent:
            send(entries, note, held, a.test)
        status.update(status="error" if status.get("generate_error") else "ok", entries=len(entries), sent=sent)
    except Exception as e:
        traceback.print_exc()
        status.update(status="error", error=str(e)[:500])
        if not a.test and not status.get("error_notified"):  # tell Alejo once a day, keep retrying
            try:
                dm(f"The 8 am docket failed: {str(e)[:300]}. It retries every 15 minutes.")
                status["error_notified"] = True
            except Exception:
                pass
    status["at"] = datetime.now(UTC).isoformat()
    if a.test:
        log(f"test docket: {status}")
        return 0 if status["status"] == "ok" else 1
    runs[today] = status
    save("docket-runs.json", runs)
    if status.get("sent") or status["status"] == "ok":
        st = load("state.json")
        st["docket_day"] = today
        st["last_docket"] = now.isoformat(timespec="minutes")
        save("state.json", st)
    return 0 if status["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
