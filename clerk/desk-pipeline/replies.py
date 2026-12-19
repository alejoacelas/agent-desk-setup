#!/usr/bin/env python3
"""Apply Alejo's actions on the docket page. Runs every 2 minutes from desk-replies.timer.

The page (docket_page.py) only queues actions, in page-actions/<docket>.json; this applies those at least a
minute old, on the dockets of the last 7 days and on the usage reviews' suggestions of the last two weeks
(patterns/<date>.json, whose go and instructions follow jobs/patterns.md). Skip, snooze and done are applied
here directly; go (the page's f, on an entry whose recommendation is do), instructions and messages typed
after / start a Claude Code run (jobs/reply.md). A deputy action records that Alejo handed the entry to the
deputy through its runner, which started that run and shows its answer; here it is only marked applied. What was done, and the run's answer, are shown on the page, in the docket's
answers strip (answers/<docket>.json, written with lib.post). Nothing is read from or posted to Slack.
"""

import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

from lib import (BEST, CONFIG, DATA, DESK, HERE, UTC, alert, check_frontmatter, commit_frictions, desk_commit, desk_pull, gog, live_state, load, lock, log,
                 mail_thread, now_local, open_link, pending_items, post, read_fm, run_claude, run_job, save, slugify, stopped_actions,
                 undated, unique_path, write_item)

MAIL_DATA = Path("/home/agent/.local/share/gmail-review")
UNDO_SECONDS = 60

ACCESS = ["--chrome", "--dangerously-skip-permissions"]


def stamp(at):
    return f"[{datetime.fromisoformat(at):%Y-%m-%d %H:%M} UTC]"


def history(name):
    """What Alejo asked on this docket's page before and what the runs answered, oldest first, so a
    correction can refer to an earlier answer."""
    out = []
    for x in load(f"answers/{name}.json", []):
        when = stamp(x["at"])
        if x.get("request"):
            out.append(f"{when} Alejo, on the page: {x['request']}")
        out.append(f"{when} Answer shown on the page: {x['text']}")
    return "\n\n".join(out) or "(nothing yet)"


class ReplyLoginExpired(RuntimeError):
    """Claude rejected the login before running any part of the instructions."""


def agent_run(d, name, request, on_answer):
    """Run jobs/reply.md (jobs/patterns.md for a usage review) on `request` and return its answer. `on_answer`
    gets the answer as soon as the run ends, before the commits, so a retry after a failed commit doesn't run
    the agent again. Raises when the run fails; what it wrote is committed either way."""
    desk_pull()
    brief = (HERE / "jobs/patterns.md").read_text() + "\n\nYou are the reply run: apply Alejo's actions on the suggestions below, " \
        "as \"Applying an approved suggestion\" says.\n\n## This usage review\n\n" if d.get("patterns") else \
        (HERE / "jobs/reply.md").read_text() + "\n\n## This docket\n\n"
    prompt = brief + json.dumps(
        {"date": d["date"], "test": d.get("test", False), "entries": d["entries"]}, indent=1, ensure_ascii=False) + \
        "\n\n## Live state\n\n" + json.dumps(live_state(), indent=1, ensure_ascii=False) + \
        "\n\n## Earlier on this page\n\n" + history(name) + request
    try:
        result, is_error, logf = run_claude(prompt, ACCESS, DESK, f"reply-{d['date']}")
        log(f"reply on {name}: {'ERROR ' if is_error else ''}{(result or '')[:200]}")
        if is_error or not result:
            error = f"the reply run failed (log {logf.name}): {(result or '')[-200:]}"
            if result == "Failed to authenticate: OAuth session expired and could not be refreshed":
                try:
                    run = json.loads(logf.read_text())
                except ValueError:
                    raise RuntimeError(error) from None
                if run.get("terminal_reason") == "api_error" and run.get("modelUsage") == {}:
                    raise ReplyLoginExpired(error)
            raise RuntimeError(error)
        on_answer(result.strip())
    finally:
        desk_commit(f"Apply Alejo's reply to the {d['date']} docket", ["."])  # a reply can touch any folder
        check_frontmatter(f"reply run on the {d['date']} docket")
        commit_frictions(f"reply to the {d['date']} docket")
    return result.strip()


# ---------- what a reply leaves for Alejo joins today's docket ----------

WAITING = re.compile(r"^Status:\s*waiting on you:\s*(.+)$", re.M | re.I)
REC = re.compile(r"\s*\((do|skip|defer(?: to ([0-9-]+))?)\)\s*$")


def pending_refs():
    return {i["path"] for i in pending_items()}


def file_waiting(messages, answer):
    """A / message whose answer ends `Status: waiting on you: <what>` and filed no item: a requested item queued
    today, so the step left for Alejo is a docket task and not only a line in the answers strip. Returns its ref."""
    m = WAITING.search(answer or "")
    if not m:
        return None
    today = now_local().date().isoformat()
    what = m.group(1).strip().rstrip(".")
    text = " / ".join(a["text"] for a in messages)
    path = unique_path(DESK / "requested" / today[:7], f"{today}-{slugify(what)}")
    write_item(path, {"people": [], "title": what[:1].upper() + what[1:], "why": f"you asked on the docket page: {text[:200]}",
                      "next": f"{what} (do)", "queued": today, "by": "you", "from_page": today},
               f"Alejo's message on the docket page:\n\n> {text}\n\nThe answer shown on the page:\n\n{answer.strip()}\n")
    return str(path.relative_to(BEST))


def entry_for(ref, fm, n):
    """A docket entry for an item a reply run left open, built from its frontmatter (no agent run): `title:` or the
    item's name, `why:`, and `next:` with its (do), (skip) or (defer to <date>)."""
    from docket import send_info  # docket imports the morning jobs; only needed here
    nxt = str(fm.get("next") or "").strip()
    m = REC.search(nxt)
    rec = "do" if not m else "skip" if m.group(1) == "skip" else "defer" if m.group(1).startswith("defer") else "do"
    action = REC.sub("", nxt) if m else nxt
    title = str(fm.get("title") or undated(Path(ref).stem.replace("README", Path(ref).parent.name)).replace("-", " ").capitalize())
    why = str(fm.get("why") or "").strip()
    send = send_info(ref, fm)
    by = "deputy" if send and rec == "do" else fm.get("by") if fm.get("by") in ("agent", "deputy", "you") else None
    verdict = {"do": "(do)", "skip": "(skip)", "defer": f"(defer to {m.group(2) if m else ''})"}[rec]
    url = open_link(BEST / ref)
    return {"n": n, "refs": [{"ref": ref, "url": url}], "ref": ref, "url": url, "title": title, "why": why, "action": action,
            "rec": rec, "snooze": (m.group(2) if m and m.group(2) else None), "detail": "", "date": now_local().date().isoformat(),
            "section": "today", "weekly": False, "source": "page", "kind": "send" if send else "todo" if fm.get("todo") else "decision",
            "added": datetime.now(UTC).isoformat(timespec="seconds"), **({"by": by} if by else {}), **({"where": "mac"} if by == "deputy" and fm.get("where") == "mac" else {}), **({"send": send} if send else {}),
            "line": f"{title} · {why} · {action} {verdict}"}


def add_to_docket(name, refs):
    """Append the items at `refs` (paths under systems/desk/, still pending) to today's docket as new entries, numbered after
    the last, so the numbers Alejo's earlier actions use don't move. Only today's real docket: an older day's page
    is history, and tomorrow's docket picks the items up anyway. Returns the entries added."""
    if name != now_local().date().isoformat() or not refs:
        return []
    pending = {i["path"]: i["fm"] for i in pending_items()}
    with lock("dockets", wait=60):
        d = load(f"dockets/{name}.json")
        shown = {r["ref"] for e in d.get("entries", []) for r in e.get("refs") or []}
        added = []
        for ref in refs:
            if ref in pending and ref not in shown:
                added.append(entry_for(ref, pending[ref], max([e["n"] for e in d["entries"]] + [0]) + 1))
                d["entries"].append(added[-1])
        if added:
            save(f"dockets/{name}.json", d)
    return added


# ---------- actions from the docket page ----------

def set_item(ref, **fields):
    path = BEST / ref
    path = path / "README.md" if path.is_dir() else path
    fm, body = read_fm(path)
    fm.update(fields)
    write_item(path, fm, body)


def skip_or_snooze(entry, until=None, done=False):
    """Apply a skip (until None), a snooze, or done (Alejo did it himself) to every ref of an entry.
    Returns the refs it couldn't apply."""
    today = now_local().date().isoformat()
    decisions = load("page-decisions.json", {})
    failed = []
    for r in entry.get("refs") or [{"ref": entry["ref"]}]:
        ref = r["ref"]
        try:
            if ref.startswith(("systems/desk/generated/", "systems/desk/requested/")):
                if until:
                    set_item(ref, show_from=until)
                elif done:
                    set_item(ref, closed=today, outcome="done", done_evidence="marked done on the docket page")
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
            if until:
                decisions[ref] = {"until": until}
            else:
                # Skip and done hold the thread out for good. A mail thread's title, sender and decision also
                # reach the next dockets (docket.decided_mail), which leave out later mail on the same matter.
                decisions[ref] = {"skip": today, "decision": "done" if done else "skip"}
                if ref.startswith("mail:"):
                    decisions[ref] |= {"title": entry.get("title"), **mail_thread(ref.split(":", 1)[1], MAIL_DATA)}
        except Exception as e:
            log(f"page action on {ref}: {e}")
            failed.append(ref)
    save("page-decisions.json", decisions)
    return failed


def followed(name, a):
    """The earlier answer in the strip that a / message follows up (Follow up on that answer), or None."""
    earlier, i = load(f"answers/{name}.json", []), a.get("follows_i")
    if not a.get("follows") or not isinstance(i, int) or not 0 <= i < len(earlier) or earlier[i].get("at") != a["follows"]:
        return None
    return earlier[i]


def describe(a, e, name=None):
    return _describe(a, e, name) + (
        f"\n(An earlier attempt at this was cut off: {a.get('last_error')}. Check what it already did, in desk, its git "
        f"log, Gmail drafts and wherever else it acts, and do no part of it twice.)" if a.get("attempts", 1) > 1 else "")


def _describe(a, e, name=None):
    if e is None:
        x = followed(name, a) if name else None
        if x:
            return (f"Alejo's follow-up on the docket page to his earlier request {stamp(x['at'])} (in Earlier on this "
                    f"page). Read it as continuing that request and its answer, not as a new topic.\n"
                    f"His earlier request: {x.get('request') or '(none: the answer was what the page did)'}\n"
                    f"The answer shown then: {x['text']}\n"
                    f"His follow-up: {a['text']}")
        return f"Alejo's message on the docket page, not about one entry: {a['text']}"
    if a["action"] == "instruct":
        return f"{e['n']}: Alejo's instruction on the docket page: {a['text']}"
    if e.get("source") == "patterns":
        return f"{e['n']}: Alejo approved this suggestion on the docket page: {e.get('action')} ({e.get('title')})."
    return f"{e['n']}: Alejo pressed go (f, do what's recommended) on the docket page: carry out the recommended action ({e.get('action') or e['line']})."


MAX_ATTEMPTS = 3
PROGRESS = ("status", "attempts", "last_error", "applied_at", "done_line", "answer")
CUT_OFF = "the reply run was cut off (killed or crashed) before it finished"


def save_progress(name, pairs):
    """Copy what this run did to `pairs` ((n, action)) into page-actions/<name>.json, so a run that dies
    later leaves a record of it: an action with `done_line` (a skip, snooze or done) or `answer` (the reply
    run's answer) was carried out, and a retry only finishes it: commits and shows the answer."""
    with lock("page-actions", wait=60):
        acts = load(f"page-actions/{name}.json", {})
        for n, a in pairs:
            for x in acts.get(n, []):
                if x["at"] == a["at"]:
                    x.update({k: a[k] for k in PROGRESS if k in a})
        save(f"page-actions/{name}.json", acts)


def retry_or_give_up(a, err):
    """An attempt at `a` failed: back to queued for the next run, or stopped after MAX_ATTEMPTS (returns True):
    failed, or applied when it was carried out and only the commits or the answer's posting kept failing."""
    a["last_error"] = str(err)[:500]
    if a.get("attempts", 0) >= MAX_ATTEMPTS:
        a["status"] = "applied" if "done_line" in a or "answer" in a else "failed"
        a["applied_at"] = datetime.now(UTC).isoformat()
        return True
    a["status"] = "queued"
    return False


def report_given_up(name, pairs, entries):
    """Show Alejo the actions stopped after MAX_ATTEMPTS: their errors in the docket's answers strip, and an alert."""
    if not pairs:
        return
    request = asked(pairs, entries)
    out = []
    for line, (_, a) in zip(request.split("\n"), pairs):
        if a["status"] == "applied":  # what it wrote is committed by the next job's pull
            out.append(f"{a.get('done_line') or a['answer']}\n({line}: done, but finishing the run failed "
                       f"{a.get('attempts')} times. Last error: {a.get('last_error')})")
        else:
            out.append(f"{line}: not done after {a.get('attempts')} tries. Last error: {a.get('last_error')}")
    waiting = any(a["status"] == "failed" for _, a in pairs)
    post("\n".join(out) + ("\nStatus: waiting on you: send it again to retry" if waiting else ""), name, request=request)
    alert(f"{len(pairs)} action(s) on the {name} docket page failed {MAX_ATTEMPTS} times and were stopped; that "
          f"docket's answers strip has the errors. See `journalctl --user -u desk-replies` as agent on the server.",
          stopped=stopped_actions(name, pairs))


def apply_page_actions(name, d):
    """Carry out the page's actions at least UNDO_SECONDS old, and at once those an earlier run didn't finish.
    An action cut off by an error, or by a run that died, goes back to queued for the next run, up to
    MAX_ATTEMPTS; then it is failed and its error shown to Alejo."""
    entries = {str(e["n"]): e for e in d["entries"]}
    given_up, ready = [], []
    with lock("page-actions", wait=60):
        acts = load(f"page-actions/{name}.json", {})
        for n, lst in acts.items():
            for a in lst:
                # main holds the replies lock, so the run that took this action died before finishing it.
                if a["status"] == "running" and retry_or_give_up(a, CUT_OFF):
                    given_up.append((n, a))
                if a["status"] == "queued" and (a.get("attempts") or (
                        datetime.now(UTC) - datetime.fromisoformat(a["at"])).total_seconds() >= UNDO_SECONDS):
                    a["status"], a["attempts"] = "running", a.get("attempts", 0) + 1
                    ready.append((n, a))
        save(f"page-actions/{name}.json", acts)
    report_given_up(name, given_up, entries)
    if not ready:
        return
    try:
        carry_out(name, d, ready, entries)
    except Exception as e:
        stopped = [(n, a) for n, a in ready if a["status"] == "running" and retry_or_give_up(a, f"{type(e).__name__}: {e}")]
        save_progress(name, ready)
        report_given_up(name, stopped, entries)
        raise


def carry_out(name, d, ready, entries):
    desk_pull()
    lines, answers, for_agent, retry = [], [], [], []
    for n, a in sorted(ready, key=lambda x: (x[0] == "prompt", int(x[0]) if x[0].isdigit() else 0, x[1]["at"])):
        if "done_line" in a or "answer" in a:  # carried out by an attempt that died before finishing
            (lines if "done_line" in a else answers).append(a.get("done_line") or a["answer"])
            continue
        e = entries.get(n)
        if e is None:  # a message typed after / on the page
            for_agent.append((n, a, None))
            continue
        kind = a["action"]
        if kind == "go":
            kind = {"skip": "skip", "defer": "snooze"}.get(e.get("rec"), "go")
        if kind == "deputy":  # the runner started the run after Alejo confirmed on its panel; nothing to run here
            a["done_line"] = f"{n}. handed to the deputy (run {a.get('run')})"
            lines.append(a["done_line"])
        elif kind in ("skip", "snooze", "done"):
            until = None
            if kind == "snooze":
                until = a.get("until") or e.get("snooze") or (now_local().date() + timedelta(days=7)).isoformat()
            failed = skip_or_snooze(e, until, done=kind == "done")
            if failed:  # tried again: applying it twice only rewrites the same fields on the refs that worked
                retry.append((n, a, f"couldn't apply to {', '.join(failed)}; see the journal"))
                continue
            verb = f"snoozed to {datetime.fromisoformat(until):%a %-d %b}" if until else "marked done" if kind == "done" else "skipped"
            a["done_line"] = f"{n}. {verb}"
            lines.append(a["done_line"])
        else:
            for_agent.append((n, a, e))
    save_progress(name, ready)
    if lines and not d.get("patterns"):
        desk_commit(f"Apply docket page actions on the {d['date']} docket", ["generated", "requested"])
    login_error = None
    if for_agent:
        request = "\n\n## Alejo's actions on the docket page to apply\n\n" + "\n".join(describe(a, e, name) for _, a, e in for_agent)

        def got(text):
            for _, a, _ in for_agent:
                a["answer"] = text
            save_progress(name, ready)
        before = pending_refs()
        try:
            answers.append(agent_run(d, name, request, got))
            # What the run left waiting on Alejo becomes a task on today's docket, not only a line in the strip
            # (asked on the 2026-11-24 docket page): the items it filed, or one filed here from its status line.
            new = sorted(pending_refs() - before)
            messages = [a for _, a, e in for_agent if e is None]
            if not new and messages and not d.get("patterns"):
                new = [r for r in [file_waiting(messages, answers[-1])] if r]
                if new:
                    desk_commit(f"Queue what the reply on the {d['date']} docket left for Alejo", ["requested"])
            added = add_to_docket(name, new)
            if added:  # above the status line, which stays last
                lines_ = answers[-1].rstrip().split("\n")
                at = len(lines_) - 1 if lines_[-1].startswith("Status:") else len(lines_)
                lines_.insert(at, "On the docket now: " + ", ".join(f"{e['n']}. {e['title']}" for e in added))
                answers[-1] = "\n".join(lines_)
        except ReplyLoginExpired as e:
            # No model ran. Keep the instructions pending, and finish any local actions in the same batch.
            login_error = e
            for _, a, _ in for_agent:
                a.update(status="queued", attempts=a["attempts"] - 1, last_error=str(e))
            save_progress(name, ready)
    done = [(n, a) for n, a in ready if "done_line" in a or "answer" in a]
    if done:
        post("\n".join(lines + list(dict.fromkeys(answers))), name, kind="answer" if answers else "notice",
             request=asked(done, entries))
    for _, a in done:
        a["status"], a["applied_at"] = "applied", datetime.now(UTC).isoformat()
    stopped = [(n, a) for n, a, err in retry if retry_or_give_up(a, err)]
    save_progress(name, ready)
    report_given_up(name, stopped, entries)
    if login_error:
        raise login_error


def asked(ready, entries):
    """What Alejo did on the page, one line per action, for the answers strip and later runs' history."""
    out = []
    for n, a in ready:
        e = entries.get(n)
        what = {"go": "go", "skip": "skip", "snooze": f"snooze to {a.get('until')}", "done": "done", "deputy": "hand to the deputy",
                "instruct": f"\u201c{a.get('text')}\u201d"}.get(a["action"], a["action"])
        out.append(f"{n}. {what}" + (f" ({e.get('title')})" if e and a["action"] != "instruct" else "")
                   if e else f"Follow-up to {stamp(a['follows'])}: \u201c{a.get('text')}\u201d" if a.get("follows")
                   else f"Message: \u201c{a.get('text')}\u201d")
    return "\n".join(out)


def main():
    cutoff = (datetime.now(UTC) - timedelta(days=7)).date().isoformat()
    try:
        ctx = lock("replies", wait=0)
        ctx.__enter__()
    except TimeoutError:
        return
    for f in sorted((DATA / "dockets").glob("*.json")):
        if f.stem[:10] < cutoff:
            continue
        d = json.loads(f.read_text())
        if not d.get("preview"):
            apply_page_actions(f.stem, d)
    for f in sorted((DATA / "patterns").glob("*.json")):
        if f.stem >= (datetime.now(UTC) - timedelta(days=14)).date().isoformat():
            apply_page_actions(f"patterns-{f.stem}", json.loads(f.read_text()))


if __name__ == "__main__":
    sys.exit(run_job("replies", main))
