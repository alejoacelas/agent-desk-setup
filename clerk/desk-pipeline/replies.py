#!/usr/bin/env python3
"""Apply Alejo's replies to dockets. Runs every 2 minutes from desk-replies.timer.

For each docket from the last 7 days, new messages from Alejo in its Slack thread start a
Claude Code run (jobs/reply.md) that applies them; its answer is posted in the thread.
Messages he posts in the DM itself, outside any thread, count as replies to the latest
docket; the answer then goes in that docket's thread and is also shown in the DM.

It also applies the actions Alejo queued on the docket page (docket_page.py) once they are a
minute old. Skip and snooze are applied here directly; go (on an entry whose recommendation is
do) and instructions start the same Claude Code run as a reply. What was done goes in the thread.
"""

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

from lib import (BEST, CONFIG, DATA, DESK, HERE, UTC, check_frontmatter, commit_frictions, desk_commit, desk_pull, dm, gog, load, lock, log,
                 now_local, read_fm, run_claude, run_job, save, slack, write_item)

MAIL_DATA = Path("/home/agent/.local/share/gmail-review")
UNDO_SECONDS = 60

ACCESS = ["--chrome", "--dangerously-skip-permissions"]


def mainline(m, d):
    return m.get("thread_ts", m["ts"]) != d["ts"]


def thread_text(msgs, me, d):
    out = []
    for m in msgs:
        who = "Alejo" if m.get("user") == me else "Clerk"
        where = " (in the DM, outside the thread)" if mainline(m, d) else ""
        out.append(f"[{datetime.fromtimestamp(float(m['ts']), UTC):%Y-%m-%d %H:%M} UTC] {who}{where}: {m.get('text', '')}")
    return "\n\n".join(out)


def agent_run(d, msgs, request, name):
    """Run jobs/reply.md on `request` and return its answer for the thread."""
    me = CONFIG["alejo_slack"]["team"]
    desk_pull()
    prompt = (HERE / "jobs/reply.md").read_text() + "\n\n## This docket\n\n" + json.dumps(
        {"date": d["date"], "test": d.get("test", False), "entries": d["entries"]}, indent=1, ensure_ascii=False) + \
        "\n\n## The thread so far\n\n" + thread_text(msgs, me, d) + request
    result, is_error, logf = run_claude(prompt, ACCESS, DESK, f"reply-{d['date']}")
    desk_commit(f"Apply Alejo's reply to the {d['date']} docket", ["."])  # a reply can touch any folder
    check_frontmatter(f"reply run on the {d['date']} docket")
    commit_frictions(f"reply to the {d['date']} docket")
    log(f"reply on {name}: {'ERROR ' if is_error else ''}{(result or '')[:200]}")
    if result and not is_error:
        return result.strip(), True
    return f"Something went wrong applying that (log {logf.name}). Nothing else changed; reply again to retry.", False


def handle(name, d, msgs, new):
    try:
        slack("slack-bot", "reactions.add", channel=d["channel"], timestamp=new[-1]["ts"], name="eyes")
    except Exception:
        pass
    answer, _ = agent_run(d, msgs, "\n\n## Alejo's new message(s) to apply\n\n" + "\n\n".join(m.get("text", "") for m in new),
                          name)
    dm(answer[:3900], thread_ts=d["ts"], broadcast=any(mainline(m, d) for m in new))


# ---------- actions from the docket page ----------

def set_item(ref, **fields):
    path = BEST / ref
    path = path / "README.md" if path.is_dir() else path
    fm, body = read_fm(path)
    fm.update(fields)
    write_item(path, fm, body)


def skip_or_snooze(entry, until=None):
    """Apply a skip (until None) or a snooze to every ref of an entry. Returns the refs it couldn't apply."""
    today = now_local().date().isoformat()
    decisions = load("page-decisions.json", {})
    failed = []
    for r in entry.get("refs") or [{"ref": entry["ref"]}]:
        ref = r["ref"]
        try:
            if ref.startswith(("desk/generated/", "desk/requested/")):
                if until:
                    set_item(ref, show_from=until)
                else:
                    set_item(ref, closed=today, outcome="dropped", reason="skipped on the docket page")
                continue
            if ref.startswith("mail:"):
                thread = ref.split(":", 1)[1]
                gog(CONFIG["calendar_account"], "gmail", "thread", "modify", thread, "--remove", "INBOX")
                if until:
                    # The sorter returns it to the inbox on that date (mail/jobs/sort.md).
                    snoozed = json.loads((MAIL_DATA / "snoozed.json").read_text()) if (MAIL_DATA / "snoozed.json").exists() else {}
                    snoozed[thread] = until
                    tmp = MAIL_DATA / "snoozed.json.tmp"
                    tmp.write_text(json.dumps(snoozed, indent=1))
                    tmp.replace(MAIL_DATA / "snoozed.json")
            decisions[ref] = {"until": until} if until else {"skip": today}
        except Exception as e:
            log(f"page action on {ref}: {e}")
            failed.append(ref)
    save("page-decisions.json", decisions)
    return failed


def describe(a, e):
    if a["action"] == "instruct":
        return f"{e['n']}: Alejo's instruction on the docket page: {a['text']}"
    return f"{e['n']}: Alejo pressed go on the docket page: carry out the recommended action ({e.get('action') or e['line']})."


def apply_page_actions(name, d, msgs):
    with lock("page-actions", wait=60):
        acts = load(f"page-actions/{name}.json", {})
        ready = []
        for n, lst in acts.items():
            for a in lst:
                if a["status"] == "queued" and (datetime.now(UTC) - datetime.fromisoformat(a["at"])).total_seconds() >= UNDO_SECONDS:
                    a["status"] = "running"
                    ready.append((n, a))
        save(f"page-actions/{name}.json", acts)
    if not ready:
        return
    desk_pull()
    entries = {str(e["n"]): e for e in d["entries"]}
    lines, for_agent = [], []
    for n, a in sorted(ready, key=lambda x: (int(x[0]), x[1]["at"])):
        e = entries[n]
        kind = a["action"]
        if kind == "go":
            kind = {"skip": "skip", "defer": "snooze"}.get(e.get("rec"), "go")
        if kind in ("skip", "snooze"):
            until = None
            if kind == "snooze":
                until = a.get("until") or e.get("snooze") or (now_local().date() + timedelta(days=7)).isoformat()
            failed = skip_or_snooze(e, until)
            verb = f"snoozed to {datetime.fromisoformat(until):%a %-d %b}" if until else "skipped"
            lines.append(f"{n}. {verb}" + (f" (couldn't apply to {', '.join(failed)}; see the log)" if failed else ""))
            a["result"] = "failed" if failed else "applied"
        else:
            for_agent.append((n, a, e))
    if lines:
        desk_commit(f"Apply docket page actions on the {d['date']} docket", ["generated", "requested"])
    answer = "\n".join(lines)
    if for_agent:
        request = "\n\n## Alejo's actions on the docket page to apply\n\n" + "\n".join(describe(a, e) for _, a, e in for_agent)
        text, ok = agent_run(d, msgs, request, name)
        answer = (answer + "\n" + text).strip()
        for _, a, _ in for_agent:
            a["result"] = "applied" if ok else "failed"
    with lock("page-actions", wait=60):
        acts = load(f"page-actions/{name}.json", {})
        for n, a in ready:
            for x in acts.get(n, []):
                if x["at"] == a["at"] and x["status"] == "running":
                    x["status"] = a["result"]
                    x["applied_at"] = datetime.now(UTC).isoformat()
        save(f"page-actions/{name}.json", acts)
    dm(answer[:3900], thread_ts=d["ts"])


def main():
    me = CONFIG["alejo_slack"]["team"]
    cutoff = (datetime.now(UTC) - timedelta(days=7)).date().isoformat()
    try:
        ctx = lock("replies", wait=0)
        ctx.__enter__()
    except TimeoutError:
        return
    dockets = [(f, json.loads(f.read_text())) for f in sorted((DATA / "dockets").glob("*.json")) if f.stem[:10] >= cutoff]
    dockets = [(f, d) for f, d in dockets if d.get("ts")]  # previews, and a docket whose DM is still being sent
    latest = max((d["ts"] for _, d in dockets), key=float, default=None)
    for f, d in dockets:
        msgs = slack("slack-bot", "conversations.replies", channel=d["channel"], ts=d["ts"], limit=200)["messages"]
        if d["ts"] == latest:
            # Top-level messages in the DM since the docket; replies to other posts stay out.
            top = slack("slack-bot", "conversations.history", channel=d["channel"], oldest=d["ts"], limit=200)["messages"]
            msgs = sorted(msgs + [m for m in top if "thread_ts" not in m or m["thread_ts"] == m["ts"] != d["ts"]],
                          key=lambda m: float(m["ts"]))
        new = [m for m in msgs if m.get("user") == me and float(m["ts"]) > float(d.get("handled", d["ts"]))]
        if new:
            d["handled"] = new[-1]["ts"]  # mark first, so a crash never applies a reply twice
            save(f"dockets/{f.name}", d)
            handle(f.stem, d, msgs, new)
        apply_page_actions(f.stem, d, msgs)


if __name__ == "__main__":
    sys.exit(run_job("replies", main))
