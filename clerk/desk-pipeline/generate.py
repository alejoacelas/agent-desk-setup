#!/usr/bin/env python3
"""Create generated items in desk/generated.

generate.py            run the generation agent if recording brought new conversations
generate.py --morning  also: recurring tasks due today, review-by-editing, 30-day archiving,
                       and a generation pass even without new conversations (run by docket.py)
"""

import argparse
import json
import subprocess
import sys
from datetime import date, timedelta

from lib import (CONFIG, DESK, HERE, check_frontmatter, commit_frictions, desk_commit, desk_pull, gog, load, log, now_local,
                 read_fm, FULL_ACCESS, run_claude, run_job, save, write_item)

REPO_URL = "https://github.com/you/2026-11-clerk/blob/main/desk-pipeline/"
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def recurring(today):
    """One generated item per recurring task due today (recurring/*.md, `days:`)."""
    made = []
    for brief in sorted((HERE / "recurring").glob("*.md")):
        fm, body = read_fm(brief)
        if DAYS[today.weekday()] not in fm.get("days", []):
            continue
        path = DESK / "generated" / f"{today:%Y-%m}" / f"{today}-{fm['slug']}.md"
        if path.exists():
            continue
        item = body.split("## Item", 1)[1].split("\n## ", 1)[0].strip()
        item = item.format(today=today, tomorrow=f"{today + timedelta(days=1):%A %-d %B}")
        link = REPO_URL + f"recurring/{brief.name}"
        write_item(path, {"people": [], "from": link, "recurring": fm["slug"], "why": fm["why"], "next": fm["next"]},
                   f"[from]({link})\n\n{item}")
        made.append(path)
    return made


def archive(today):
    """Items still open after 30 days move to generated/archive/YYYY-MM/."""
    moved = []
    for f in sorted((DESK / "generated").glob("20*/*")):
        p = f / "README.md" if f.is_dir() else f
        if not p.exists() or p.suffix != ".md":
            continue
        fm, body = read_fm(p)
        try:
            created = date.fromisoformat(f.name[:10])
        except ValueError:
            continue
        if fm.get("closed") or (today - created).days <= 30:
            continue
        fm["archived"] = today.isoformat()
        write_item(p, fm, body)
        dest = DESK / "generated" / "archive" / f.parent.name / f.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "-C", str(DESK), "mv", str(f), str(dest)], check=True)
        moved.append(dest)
    return moved


def calendar_two_days():
    start = now_local()
    out = []
    for account in CONFIG["gmail_accounts"]:
        try:
            ev = json.loads(gog(account, "-j", "calendar", "events", "--from", start.isoformat(),
                                "--to", (start + timedelta(days=2)).isoformat()))
            for e in ev.get("events", []):
                me = next((a for a in e.get("attendees") or [] if a.get("self")), {})
                if me.get("responseStatus") == "declined":
                    continue  # Alejo goes to every event he hasn't declined; a decline means he won't
                out.append({"account": account, "summary": e.get("summary"),
                            "start": (e.get("start") or {}).get("dateTime") or (e.get("start") or {}).get("date"),
                            "my_response": me.get("responseStatus"),
                            "attendees": [a.get("email") for a in e.get("attendees") or []][:12]})
        except Exception as e:
            log(f"calendar {account}: {e}")
    return out


def run(morning=False):
    desk_pull()
    st = load("state.json")
    today = now_local().date()
    touched = []
    if morning:
        touched += recurring(today) + archive(today)
    new = list(st.get("new_comms", []))
    if new or morning:
        prompt = (HERE / "jobs/generate.md").read_text() + "\n\n## This run\n\n" + json.dumps({
            "now": now_local().isoformat(timespec="minutes"),
            "new_or_changed_conversations": new,
            "calendar_next_two_days": calendar_two_days(),
            "last_generation": st.get("generated_at"),
        }, indent=1, ensure_ascii=False)
        result, is_error, logf = run_claude(prompt, ["--chrome", *FULL_ACCESS, "--settings", str(HERE / "generate-settings.json")],
                                            DESK, "generate")
        log(f"generate: {'ERROR ' if is_error else ''}{result[-300:]}")
        if is_error:
            raise RuntimeError(f"generation failed; log {logf}")
    cur = load("state.json")  # record.py may have added conversations meanwhile
    if new or morning:
        cur["new_comms"] = [p for p in cur.get("new_comms", []) if p not in new]
        cur["generated_at"] = now_local().isoformat(timespec="minutes")
    save("state.json", cur)
    desk_commit("Generated items from the agent server", ["."])  # a run with full access can touch any folder
    check_frontmatter("generation run")
    commit_frictions("generation run")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--morning", action="store_true")
    morning = ap.parse_args().morning
    run_job("generate", lambda: run(morning))
