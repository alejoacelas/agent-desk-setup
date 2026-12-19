#!/usr/bin/env python3
"""The daily docket: at 8 am in his calendar's time zone, the docket is published on the docket page
(docket_page.py), where Alejo acts on each entry. Nothing is sent to Slack: the page shows what its
actions did, the reply runs' answers and any alerts.

desk-docket.timer runs this every 15 minutes; it publishes once a day, at the first run at or after
08:00 local time. `--test` publishes a docket labelled as a test now (dockets/<date>-test.json), without
marking the day done; `--dry-run` prints it instead; `--preview` saves it for the page with actions off.
A source record.py has alerted about heads the docket while it fails.
Each docket's numbered entries are saved in dockets/<date>.json for the page and replies.py.
"""

import argparse
import json
import re
import sys
import traceback
from datetime import datetime, timedelta
from pathlib import Path

import generate
import patterns
import sources
import until
from lib import (BEST, CONFIG, DATA, DESK, FRICTIONS, UTC, alert, alert_lines, calendar_tz, commit_frictions, desk_commit, docket_failure, gog, live_state, load, log, now_local, open_link,
                 job_result, mail_thread, pending_items, read_fm, stale_items, write_item, restricted_access, run_claude, save, timers, watch_states, HERE, MSGS_READ, GMAIL_READ)

MAIL_DATA = "/home/agent/.local/share/gmail-review"
MORNING_TRIES = 3  # morning generation attempts a day
# Doc comment notifications stay in Gmail for Alejo to answer there; the docket leaves them out
# (asked on the 2026-11-23 docket page).
GMAIL_ONLY_SENDERS = ("comments-noreply@docs.google.com",)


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
            if any(a in (r.get("from") or "") for a in GMAIL_ONLY_SENDERS):
                continue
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


def decided_mail(days=30):
    """Mail threads Alejo skipped, marked done or dropped in the last `days` days (page-decisions.json: the page's
    keys, written by replies.py, and decisions the reply runs record there), with each one's title, sender, subject
    and decision, so the docket can leave out new threads on the same matter. Records from before titles were
    kept take the title the docket showed and the sender from the sorter's week files."""
    since = (now_local().date() - timedelta(days=days)).isoformat()
    decided = {ref: d for ref, d in load("page-decisions.json", {}).items()
               if ref.startswith("mail:") and str(d.get("skip") or "") >= since}
    titles = {}
    if any(not d.get("title") for d in decided.values()):
        for f in sorted((DATA / "dockets").glob("*.json")):
            if f.stem[:10] < since:
                continue
            try:
                for e in json.loads(f.read_text()).get("entries") or []:
                    for r in e.get("refs") or []:
                        if r.get("ref") in decided and e.get("title"):
                            titles[r["ref"]] = e["title"]
            except (json.JSONDecodeError, OSError):
                continue
    out = []
    for ref, d in decided.items():
        known = {k: d.get(k) for k in ("from", "subject") if d.get(k)}
        if not known:
            known = {k: v for k, v in mail_thread(ref.split(":", 1)[1], MAIL_DATA).items() if k != "date" and v}
        out.append({"ref": ref, "title": d.get("title") or titles.get(ref), **known,
                    "decision": d.get("decision") or "skip", "decided": str(d["skip"])[:10]})
    return sorted(out, key=lambda x: x["decided"], reverse=True)


def weekly_day(now):
    return now.strftime("%A") == CONFIG.get("weekly_day", "Friday")


def filed_calls(since):
    """Calls filed since the previous docket that left questions open."""
    calls = []
    for f in sorted((DATA / "calls").glob("*.json")):
        try:
            c = json.loads(f.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        if c.get("status") != "done" or not c.get("questions") or not c.get("filed"):
            continue
        if since and datetime.fromisoformat(c["filed"]) < datetime.fromisoformat(since):
            continue
        calls.append({"title": c.get("title"), "participants": c.get("participants"), "ref": "systems/desk/" + c["summary"],
                      "url": open_link(DESK / c["summary"]), "gdoc": c.get("gdoc"), "questions": c["questions"]})
    return calls


def waiting_checks(write):
    """Run the `until:` check of every friction and item that waits on a condition (until.py). With `write`, the
    ones that pass are closed and committed, so they never reach the docket. A failure here never holds the docket up."""
    try:
        checks = until.apply(write=write)
    except Exception as e:
        traceback.print_exc()
        return {"closed": [], "waiting": [], "error": str(e)[:300]}
    if write and checks["closed"]:
        try:
            desk_commit("Close items whose until check passed", ["generated", "requested"])
            commit_frictions("the docket's until checks")
        except Exception as e:  # the next job's pull commits what is left
            log(f"until: closed entries not committed yet: {e}")
    return checks


def build(test=False, drop=False):
    """`drop`: close stale low-priority items (drop_if_stale) and entries whose `until:` check passed; only the
    real morning docket does."""
    now = now_local()
    checks = waiting_checks(write=drop)
    checked_out = {c["ref"] for c in checks["closed"]}
    items = [i for i in pending_items() if i["path"] not in checked_out]
    holds = page_holds()
    mail = [r for r in inbox() if f"mail:{r['thread_id']}" not in holds]
    last = load("state.json").get("last_docket")
    calls = filed_calls(last)
    prompt = (HERE / "jobs/docket.md").read_text() + "\n\n## This run\n\n" + json.dumps({
        "now": now.isoformat(timespec="minutes"),
        "weekly_day": weekly_day(now),
        "previous_docket": last,
        "mail_data_folder": MAIL_DATA,
        "frictions_log": str(FRICTIONS),
        "left_out_by_alejo": sorted(holds),
        "items": [{"ref": i["path"], **{k: i["fm"].get(k) for k in ("people", "why", "next", "from", "source", "recurring", "queued", "todo", "said", "due", "unasked", "draft", "related")},
                             "start": i["start"]} for i in items],
        "inbox": mail,
        "mail_decided": decided_mail(),
        "stale_dropped": stale_items(),
        "calls": calls,
        "checks": checks,
        "live": live_state(),
    }, indent=1, ensure_ascii=False, default=str)
    result, is_error, logf = run_claude(prompt, restricted_access(*MSGS_READ, *GMAIL_READ), DESK, "docket")
    m = re.search(r"\{.*\}", result or "", re.S)
    if is_error or not m:
        raise RuntimeError(f"docket agent failed; log {logf}: {(result or '')[-300:]}")
    out = json.loads(m.group(0))
    item_refs = {i["path"] for i in items}
    item_fm = {i["path"]: i["fm"] for i in items}
    entries, held = [], list(out.get("held") or [])
    seen = first_seen() if drop else {}
    stale_refs = {i["ref"] for i in stale_items()}  # a dropped item the agent brought back beside a new one
    for e in out.get("entries", []):
        is_todo = any((item_fm.get(r.get("ref")) or {}).get("todo") for r in e.get("refs") or [])
        if drop and not is_todo:
            e["refs"] = [r for r in e.get("refs") or [] if not drop_if_stale(e, r.get("ref"), item_fm, seen, now)]
            if not e["refs"]:
                continue
        if not is_todo and not weekly_day(now) and (e.get("weekly") or e.get("section") == "later"):
            # Nothing pressing: shown on the weekly day only, whatever the agent did with it.
            held += [r.get("ref") for r in e.get("refs") or [] if r.get("ref")]
            continue
        refs = [r for r in e.get("refs") or [] if r.get("ref") and r["ref"] not in holds]
        if not refs or not e.get("title"):
            continue
        for r in refs:
            if r["ref"] in item_refs or r["ref"].startswith("systems/desk/comms/") or r["ref"] in stale_refs:
                r["url"] = open_link(BEST / r["ref"])
            elif not str(r.get("url", "")).startswith("https://"):
                r["url"] = None
            add_session_link(r, item_fm.get(r["ref"]))
            add_page(r, item_fm.get(r["ref"]))
        rec = e.get("rec") if e.get("rec") in ("do", "skip", "defer") else "do"
        src = ("calls" if refs[0]["ref"] in {c["ref"] for c in calls}  # a call's summary sits in comms/ like any conversation
               else sources.source_of(refs[0]["ref"], item_fm.get(refs[0]["ref"])))
        if any((item_fm.get(r["ref"]) or {}).get("todo") for r in refs):
            e["section"], e["kind"] = "todo", "todo"  # what he said he'd do has its own section, whatever the agent chose
        elif all((item_fm.get(r["ref"]) or {}).get("unasked") for r in refs):
            e["section"] = "optional"  # a reply nobody asked him for goes below the fixes, whatever the agent chose
        kind = e.get("kind") if e.get("kind") in KINDS else ("send" if (item_fm.get(refs[0]["ref"]) or {}).get("draft")
                                                              else "ask" if (sources.get(src) or {}).get("type") == "ask" else "decision")
        verdict = {"do": "(do)", "skip": "(skip)", "defer": f"(defer to {e.get('snooze')})"}[rec]
        # Who carries out `action`: the agent's word, except that a prepared draft goes out through the deputy
        # (or Alejo sends it himself with the page's o).
        # Without a valid value the entry carries none, and the page treats it as dockets from before the field.
        send = next((s for s in (send_info(r["ref"], item_fm.get(r["ref"])) for r in refs) if s), None)
        by = "deputy" if send and rec == "do" else e.get("by") if e.get("by") in ("agent", "deputy", "you") else None
        entries.append({"n": len(entries) + 1, "refs": refs, "ref": refs[0]["ref"], "url": refs[0].get("url"),
                        "title": e["title"].strip(), "why": (e.get("why") or "").strip(),
                        "action": (e.get("action") or "").strip(), "rec": rec, "snooze": e.get("snooze"),
                        "detail": (e.get("detail") or "").strip(), "date": e.get("date"),
                        "section": e.get("section") if e.get("section") in SECTIONS else "week",
                        "weekly": bool(e.get("weekly")), "source": src, "kind": kind,
                        **({"by": by} if by else {}), **({"where": "mac"} if by == "deputy" and e.get("where") == "mac" else {}), **({"send": send} if send else {}),
                        # The plain-text line replies.py works from.
                        "line": f"{e['title'].strip()} · {(e.get('why') or '').strip()} · {(e.get('action') or '').strip()} {verdict}"})
    entries += watch_entries(holds, len(entries))
    entries += unit_entries(holds, len(entries))
    # Number in page order, so the numbers run down the page whatever order the agent returned.
    entries.sort(key=lambda e: SECTIONS.index(e["section"]))
    for i, e in enumerate(entries, 1):
        e["n"] = i
    return entries, held


STALE_DAYS = CONFIG.get("stale_days", 14)


def first_seen():
    """{ref: date of the first published docket that showed it}, from dockets/<date>.json (not tests or previews)."""
    seen = {}
    for f in sorted((DATA / "dockets").glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].json")):
        try:
            for e in json.loads(f.read_text()).get("entries") or []:
                for r in e.get("refs") or []:
                    seen.setdefault(r.get("ref"), f.stem)
        except (json.JSONDecodeError, OSError):
            continue
    return seen


def drop_if_stale(e, ref, item_fm, seen, now):
    """Close `ref` as dropped, and return True, when its entry is low priority (section `later` or `optional`,
    weekly, or an `unasked:` reply) and it has been on the docket STALE_DAYS or more since it first showed or
    since the snooze it came back from, with no decision from Alejo (Alejo, 2026-11-27 docket: "items that have
    been hanging there for a while just drop them"). The item keeps `stale: true`, so the generate and docket
    jobs can bring it back beside a later item on the same matter. Todos and fixes are never dropped this way."""
    fm = item_fm.get(ref)
    if fm is None or fm.get("todo") or fm.get("draft"):
        return False
    if not (e.get("section") in ("later", "optional") or e.get("weekly") or fm.get("unasked")):
        return False
    start = max(str(seen.get(ref) or "9"), str(fm.get("show_from") or ""))
    today = now.date()
    if start > (today - timedelta(days=STALE_DAYS)).isoformat():
        return False
    close_stale(ref, start, today)
    return True


def close_stale(ref, start, today):
    path = BEST / ref
    path = path / "README.md" if path.is_dir() else path
    fm, body = read_fm(path)
    if fm.get("closed"):
        return
    fm.update(closed=today.isoformat(), outcome="dropped", stale=True,
              reason=f"on the docket since {start} with no decision; dropped as stale (Alejo, 2026-11-27 docket)")
    write_item(path, fm, body)
    log(f"dropped stale {ref}")


def watch_entries(holds, n=0):
    """A fix entry for each watch that errored, missed a run or needs Alejo (lib.watch_states), whatever the agent wrote: the
    page's Running line lists the healthy ones, and only these need Alejo. Ref `watch:<id>`."""
    try:
        states = watch_states()
    except Exception as e:
        log(f"watches: {e}")
        return []
    out = []
    for w in states:
        ref = f"watch:{w['id']}"
        if not w["flag"] or ref in holds:
            continue
        last = f"last ran {w['last'].replace('T', ' ')[:16]}" if w.get("last") else "never ran"
        why = f"{w['flag']} (every {w.get('every')}, {last})" + (f": {w['result'][:160]}" if (w.get("error") or w.get("needs")) and w.get("result") else "")
        action = ("find why it failed, fix it and run it once now" if w.get("error")
                  else "do the step its last run left for you, or say how" if w.get("needs") else "find why it stopped and run it now")
        out.append({"n": n + len(out) + 1, "refs": [{"ref": ref, "url": None}], "ref": ref, "url": None,
                    "title": f"Watch · {w['title']}", "why": why, "action": action, "rec": "do", "snooze": None,
                    "detail": f"Folder {w['dir']}: task.md says what it does, log.md each run.", "date": None,
                    "section": "fix", "weekly": False, "source": "watches", "kind": "decision", "by": "agent",
                    "line": f"Watch · {w['title']} · {why} · {action} (do)"})
    return out


def unit_entries(holds, n=0, units=None, frictions_text=None):
    """A fix entry for each of the agent's timer units whose last run failed (lib.timers), ref `unit:<name>`: a
    receiver or sync job that fails feeds stale data to every run that reads it, and nothing else raises it.
    Skipped when an open friction already waits on that unit (`until: unit <name> ok`), which the docket raises."""
    try:
        units = timers() if units is None else units
        text = FRICTIONS.read_text() if frictions_text is None else frictions_text
    except Exception as e:
        log(f"units: {e}")
        return []
    out = []
    for u in units:
        ref = f"unit:{u['unit']}"
        if not u.get("failed") or ref in holds or f"until: unit {u['unit']} ok" in text:
            continue
        last = f"last ran {u['last'].replace('T', ' ')[:16]}" if u.get("last") else "never ran"
        why = f"its last run failed ({last}), so what it feeds is going stale"
        action = "find why it fails, fix it and run it once now"
        out.append({"n": n + len(out) + 1, "refs": [{"ref": ref, "url": None}], "ref": ref, "url": None,
                    "title": f"Unit · {u['unit']} failing", "why": why, "action": action, "rec": "do", "snooze": None,
                    "detail": f"journalctl --user -u {u['unit']} shows each run; its timer keeps retrying.", "date": None,
                    "section": "fix", "weekly": False, "source": "units", "kind": "notice", "by": "agent",
                    "line": f"Unit · {u['unit']} failing · {why} · {action} (do)"})
    return out


SECTIONS = ("today", "todo", "week", "later", "fix", "optional")
KINDS = ("decision", "send", "ask", "notice", "todo")


SLACK_DRAFT = re.compile(r"^## Slack draft[^\n]*\n+```[^\n]*\n(.*?)\n```", re.M | re.S)


def send_info(ref, fm):
    """Where an item's prepared draft is sent from, for the page's `o`: {"via": "gmail", "url": the draft} or
    {"via": "slack", "team", "channel", "thread_ts", "workspace_url", "text"}. From the item's `draft:` and
    `send_thread:` (written by the reply run that prepared it); the Slack text is the fenced block under the
    item's "## Slack draft" heading, None when the item has none. None for an item with no draft."""
    fm = fm or {}
    draft, thread = str(fm.get("draft") or ""), str(fm.get("send_thread") or "").split("/")
    if draft.startswith("https://mail.google.com/"):
        return {"via": "gmail", "url": draft}
    if draft == "slack" and thread[0] == "slack" and len(thread) >= 3:
        path = BEST / ref
        m = SLACK_DRAFT.search((path / "README.md" if path.is_dir() else path).read_text())
        url = next((w["url"] for w in CONFIG["slack_workspaces"].values() if w["team_id"] == thread[1]), None)
        return {"via": "slack", "team": thread[1], "channel": thread[2], "thread_ts": thread[3] if len(thread) > 3 else None,
                "workspace_url": url, "text": m.group(1).strip() if m else None}
    return None


# A BB session link (`bb later link`, from ~/best/systems/bb-plugin) opens a thread in the BB app on the Mac
# that runs BB. The prefix keeps a queued item from putting any other link, such
# as `javascript:`, on the page.
BB_LINK = "http://127.0.0.1:38886/api/v1/plugins/later/http/open?"
# The same thread on BB Connect (`bb later link --web`): opens in a browser on any device signed in to it.
BB_WEB_LINK = "https://host.example/threads/"


def add_session_link(ref, fm):
    """Carry a queued item's session link (`bb:` and `bb_web:`, written by the queue skill) onto its ref."""
    fm = fm or {}
    if str(fm.get("bb") or "").startswith(BB_LINK):
        ref["bb"] = fm["bb"]
    if str(fm.get("bb_web") or "").startswith(BB_WEB_LINK):
        ref["bb_web"] = fm["bb_web"]
    return ref


def add_page(ref, fm):
    """An item with `page:` (its review page on /o, e.g. `.../page.html&run=1`) opens that page from the docket instead
    of its folder: the entry's link and `o` go straight to it."""
    page = str((fm or {}).get("page") or "")
    if page.startswith(CONFIG["open_base"]):
        ref["url"], ref["page"] = page, True
    return ref


def page_url(name):
    return CONFIG["docket_page"] + "?d=" + name


def render(name, entries, held, test=False, alerts=()):
    """The docket as plain text, for --dry-run."""
    lines = [f"{'TEST docket' if test else 'Docket'} · {now_local():%A %-d %B} · {page_url(name)}", ""]
    lines += [*alerts, ""] if alerts else []
    for e in entries:
        bb = next((r["bb"] for r in e.get("refs") or [] if r.get("bb")), None)
        lines.append(f"{e['n']}. {e['line']}" + (f" · {e['url']}" if e.get("url") else "")
                     + (f" · work in BB: {bb}" if bb else ""))
    if held:
        lines.append(f"{len(held)} low-priority held for {CONFIG.get('weekly_day', 'Friday')}")
    return "\n".join(lines)


def publish(entries, held, test=False):
    """Save the docket where the page reads it. No message goes anywhere: Alejo opens the page (⌥D)."""
    now = now_local()
    name = f"{now.date()}{'-test' if test else ''}"
    save(f"dockets/{name}.json", {"date": now.date().isoformat(), "test": test, "entries": entries, "held": held,
                                  "sent_at": datetime.now(UTC).isoformat()})
    return name


def preview():
    """Build today's docket and save it as dockets/<date>-preview.json for the page, without sending anything.
    The page shows it with actions turned off."""
    entries, held = build()
    name = f"{now_local().date()}-preview"
    save(f"dockets/{name}.json", {"date": now_local().date().isoformat(), "preview": True, "entries": entries,
                                   "held": held})
    print(page_url(name))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true", help="publish a docket labelled as a test now")
    ap.add_argument("--dry-run", action="store_true", help="print today's docket instead of publishing it")
    ap.add_argument("--test-alerts", action="store_true", help="with --dry-run: head it with record.py --test-alerts' alerts")
    ap.add_argument("--preview", action="store_true", help="save today's docket for the page, actions off")
    ap.add_argument("--retry-morning", action="store_true",
                    help="retry unfinished morning generation before publishing today's docket")
    a = ap.parse_args()
    calendar_tz()
    if a.preview:
        preview()
        return 0
    if a.dry_run:
        entries, held = build()
        print(render(f"{now_local().date()}", entries, held, alerts=alert_lines(a.test_alerts)))
        print(json.dumps(entries, indent=1, ensure_ascii=False))
        return 0
    now = now_local()
    today = now.date().isoformat()
    st = load("state.json")
    st["tz"] = str(now.tzinfo)
    save("state.json", st)
    runs = load("docket-runs.json")
    status = runs.get(today, {})
    # Morning generation from 07:30, so the docket itself is ready at 08:00. A failed one is retried on the
    # next runs, up to MORNING_TRIES a day, but never while it would hold up a docket that is due.
    tries = status.get("generate_tries", 0)
    docket_due = now.hour >= CONFIG["docket_hour"] and st.get("docket_day") != today
    if (not a.test and now.hour * 60 + now.minute >= CONFIG["docket_hour"] * 60 - 30 and st.get("generated_day") != today
            and (a.retry_morning or (tries < MORNING_TRIES and not (tries and docket_due)))):
        status["generate_tries"] = tries + 1
        ok = False
        try:
            generate.run(morning=True)
            ok = True
        except Exception as e:
            traceback.print_exc()
            status["generate_error"] = str(e)[:300]
            job_result("generate-morning", e)
        else:
            status.pop("generate_error", None)
            job_result("generate-morning", None)
        review = sources.get("patterns")
        if review and sources.due(review.get("schedule"), now.date()) and not status.get("patterns_tried") \
                and not (DATA / "patterns" / f"{today}.json").exists():
            status["patterns_tried"] = True
            try:  # the usage review for the page's Patterns view; a failure never holds up the docket
                patterns.run()
                status.pop("patterns_error", None)
            except Exception as e:
                traceback.print_exc()
                status["patterns_error"] = str(e)[:300]
        if ok:
            st = load("state.json")
            st["generated_day"] = today
            save("state.json", st)
            if status.get("sent"):
                status["status"] = "ok"
        runs[today] = status
        save("docket-runs.json", runs)
    if not a.test and (now.hour < CONFIG["docket_hour"] or st.get("docket_day") == today):
        return
    try:
        entries, held = build(a.test, drop=not a.test)
        publish(entries, held, a.test)  # an empty docket too, so the page doesn't keep showing yesterday's
        status.pop("error", None)
        status.pop("error_notified", None)
        status.update(status="error" if status.get("generate_error") else "ok", entries=len(entries), sent=True)
    except Exception as e:
        traceback.print_exc()
        status.update(status="error", error=str(e)[:500])
        if not a.test and not status.get("error_notified"):  # tell Alejo once a day, keep retrying
            try:
                alert(docket_failure(str(e)[:300]), tracked=True)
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
