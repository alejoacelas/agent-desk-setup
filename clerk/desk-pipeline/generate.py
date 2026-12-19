#!/usr/bin/env python3
"""Create generated items in systems/desk/generated.

generate.py            run the generation agent if recording brought new conversations
generate.py --morning  also: asks in sources/ due today, 30-day archiving,
                       and a generation pass even without new conversations that also reviews
                       every open item whose date, event or channel may have passed (run by docket.py)
"""

import argparse
import json
import subprocess
from datetime import date, timedelta

import sources

from lib import (CONFIG, stale_items, DESK, HERE, check_frontmatter, commit_frictions, desk_commit, desk_pull, gog, load, log, now_local,
                 plain, read_fm, FULL_ACCESS, run_claude, run_job, save, write_item)

REPO_URL = "https://github.com/alejoacelas/systems/blob/main/clerk/desk-pipeline/"


def recurring(today):
    """One generated item per ask in sources/ due today (`type: ask`, `schedule:`)."""
    made = []
    for src in sources.load_all():
        if src.get("type") != "ask" or not sources.due(src.get("schedule"), today):
            continue
        path = DESK / "generated" / f"{today:%Y-%m}" / f"{today}-{src['slug']}.md"
        if path.exists():
            continue
        item = src["body"].split("## Item", 1)[1].split("\n## ", 1)[0].strip()
        item = item.format(today=today, tomorrow=f"{today + timedelta(days=1):%A %-d %B}")
        link = REPO_URL + f"sources/{src['slug']}.md"
        write_item(path, {"people": [], "from": link, "source": src["slug"], "why": src["why"],
                          "next": src["next"]}, f"[from]({link})\n\n{item}")
        made.append(path)
    return made


def archive(today):
    """Items still open 30 days after they were created, or after the snooze (`show_from:`) that last brought
    them back, move to generated/archive/YYYY-MM/, which nothing reads again. Todos stay until done or
    dropped, and drafted sends until send detection sees them sent."""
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
        if fm.get("closed") or fm.get("todo") or fm.get("draft") or fm.get("send_thread"):
            continue
        start = created
        try:  # a snooze still ahead is a start in the future: kept
            start = max(created, date.fromisoformat(str(fm.get("show_from") or "")[:10]))
        except ValueError:
            pass
        if (today - start).days <= 30:
            continue
        fm["archived"] = today.isoformat()
        write_item(p, fm, body)
        dest = DESK / "generated" / "archive" / f.parent.name / f.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "-C", str(DESK), "mv", str(f), str(dest)], check=True)
        moved.append(dest)
    return moved


def open_items():
    """Open generated items (no `closed:`, no `draft:`), for the morning pass to bring up to date."""
    out = []
    for f in sorted((DESK / "generated").glob("20*/*")):
        p = f / "README.md" if f.is_dir() else f
        if not p.exists() or p.suffix != ".md":
            continue
        fm, _ = read_fm(p)
        if fm.get("closed") or fm.get("draft"):
            continue
        out.append({"path": str(p.relative_to(DESK)), "created": f.name[:10],
                    **{k: plain(fm[k]) for k in ("why", "next", "show_from", "todo", "said", "due") if fm.get(k)}})
    return out


def plans(today):
    """Alejo's plans from the Plans app on this server (ops/daily-plans, read-only API on 127.0.0.1:8770):
    the running page, which is today's plan, and the week plans of this week and last."""
    import urllib.request
    def get(path):
        try:
            with urllib.request.urlopen("http://127.0.0.1:8770" + path, timeout=20) as r:
                return r.read().decode()
        except Exception as e:
            log(f"plans {path}: {e}")
            return None
    monday = today - timedelta(days=today.weekday())
    return {"today_page": get("/api/page"),
            "this_week": get(f"/api/week?date={monday}"),
            "last_week": get(f"/api/week?date={monday - timedelta(days=7)}")}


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
    try:
        generation(morning)
    finally:  # what was written is committed even when the run failed, so it can't block the next pull
        desk_commit("Generated items from the agent server", ["."])  # a run with full access can touch any folder
        check_frontmatter("generation run")
        commit_frictions("generation run")


def generation(morning):
    st = load("state.json")
    today = now_local().date()
    if morning:
        recurring(today)
        archive(today)
    new = list(st.get("new_comms", []))
    if new or morning:
        prompt = (HERE / "jobs/generate.md").read_text() + "\n\n## This run\n\n" + json.dumps({
            "now": now_local().isoformat(timespec="minutes"),
            "new_or_changed_conversations": new,
            "calendar_next_two_days": calendar_two_days(),
            "last_generation": st.get("generated_at"),
            "stale_dropped": stale_items(),
            **({"open_items": open_items(), "plans": plans(today)} if morning else {}),
        }, indent=1, ensure_ascii=False)
        result, is_error, logf = run_claude(prompt, ["--chrome", *FULL_ACCESS, "--settings", str(HERE / "generate-settings.json")],
                                            DESK, "generate")
        log(f"generate: {'ERROR ' if is_error else ''}{result[-300:]}")
        if is_error:
            raise RuntimeError(f"generation failed: {result.strip()[-300:]} (log {logf.name})")
    cur = load("state.json")  # record.py may have added conversations meanwhile
    if new or morning:
        cur["new_comms"] = [p for p in cur.get("new_comms", []) if p not in new]
        cur["generated_at"] = now_local().isoformat(timespec="minutes")
    save("state.json", cur)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--morning", action="store_true")
    morning = ap.parse_args().morning
    run_job("generate", lambda: run(morning))
