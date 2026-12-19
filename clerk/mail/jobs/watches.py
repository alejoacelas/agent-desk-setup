#!/usr/bin/env python3
"""Watches: recurring checks that run on the server instead of in a session loop (friction
session-loops-invisible). A watch is a folder `watches/<id>/` in the mail data folder, beside the errands,
with `task.md` and `log.md`; the errands timer runs the ones that are due, with errands' access.

task.md starts with frontmatter:

  every    how often: `1d`, `12h`
  ends     the last London date it runs (YYYY-MM-DD); after it the runner closes the watch
  started  the London date it was made, so a watch that never ran can still be overdue

and its body says what to check, what the run may do, and when the watch is finished early.
log.md holds one entry per run, headed `## YYYY-MM-DD HH:MM` (London); an entry whose first line starts
with `ERROR` is a failed run, and one starting `NEEDS ALEJO` found something only he can do. A `done` file closes the watch, as for errands.

  watches.py due <dir> [<dir>...]   close ended watches, print the due ones' folders (run.sh errands)
  watches.py unlogged <epoch> <dir>...  add an ERROR entry to each due watch the run didn't log
  watches.py status                 every open watch's state as JSON (the docket's Running line)
"""

import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path("/home/agent/.local/share/gmail-review/watches")
LONDON = ZoneInfo("Europe/London")
# The errands timer fires every 3 hours from 09:30 to 21:30, so a run can come up to 3 hours early or,
# overnight, 12 hours late. Due within SLACK of the interval; overdue only after GRACE past it.
SLACK = timedelta(hours=3)
GRACE = timedelta(hours=12)
HEAD = re.compile(r"^## (\d{4}-\d{2}-\d{2} \d{2}:\d{2})", re.M)


def parse_every(s):
    m = re.fullmatch(r"\s*(\d+)\s*([hd])\s*", str(s or ""))
    if not m:
        return None
    return timedelta(hours=int(m.group(1)) * (24 if m.group(2) == "d" else 1))


def read_task(d):
    """The frontmatter of a watch's task.md, as plain strings, and its title (first # heading)."""
    text = (Path(d) / "task.md").read_text()
    fm = {}
    if text.startswith("---\n") and "\n---\n" in text[4:]:
        head, text = text[4:].split("\n---\n", 1)
        for line in head.splitlines():
            k, _, v = line.partition(":")
            if v.strip():
                fm[k.strip()] = v.strip().strip("'\"")
    title = next((l[2:].strip() for l in text.splitlines() if l.startswith("# ")), Path(d).name)
    return fm, title


def last_entry(d):
    """(London datetime, first line) of log.md's latest entry, or (None, None)."""
    f = Path(d) / "log.md"
    text = f.read_text() if f.exists() else ""
    heads = list(HEAD.finditer(text))
    if not heads:
        return None, None
    h = heads[-1]
    first = next((l.strip().lstrip("-* ").strip() for l in text[h.end():].splitlines() if l.strip()), "")
    return datetime.strptime(h.group(1), "%Y-%m-%d %H:%M").replace(tzinfo=LONDON), first


def state(d, now):
    """One watch's state at `now` (aware datetime): its title, interval, last run and result, and whether it
    is due, overdue (missed a run), errored, ended (past `ends`) or done."""
    d = Path(d)
    fm, title = read_task(d)
    every = parse_every(fm.get("every"))
    last, result = last_entry(d)
    today = now.astimezone(LONDON).date().isoformat()
    since = last or (datetime.fromisoformat(fm["started"]).replace(tzinfo=LONDON) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", fm.get("started", "")) else None)
    done = (d / "done").exists()
    ended = bool(fm.get("ends")) and today > fm["ends"]
    s = {"id": d.name, "dir": str(d), "title": title, "every": fm.get("every"), "ends": fm.get("ends"),
         "last": last.isoformat(timespec="minutes") if last else None, "result": result,
         "done": done, "ended": ended, "error": bool(result) and result.upper().startswith("ERROR"),
         "needs": bool(result) and result.upper().startswith("NEEDS ALEJO"),
         "bad_every": every is None}
    live = not done and not ended and every is not None
    s["due"] = live and (last is None or now - last >= every - min(SLACK, every / 2))
    s["overdue"] = live and since is not None and now - since > every + GRACE
    return s


def close_ended(d, now):
    """Write `done` with a final log entry once the watch's end date has passed."""
    d = Path(d)
    stamp = now.astimezone(LONDON).strftime("%Y-%m-%d %H:%M")
    with open(d / "log.md", "a") as f:
        f.write(f"\n## {stamp}\n\n- DONE: the end date ({read_task(d)[0].get('ends')}) has passed; closed by the runner.\n")
    (d / "done").touch()


def due(dirs, now):
    out = []
    for d in dirs:
        d = Path(d)
        if not (d / "task.md").exists() or (d / "done").exists():
            continue
        s = state(d, now)
        if s["ended"]:
            close_ended(d, now)
        elif s["due"]:
            out.append(str(d))
    return out


def unlogged(since, dirs, now):
    """A due watch whose log.md the run didn't touch gets an ERROR entry, so a failed run shows on the docket."""
    stamp = now.astimezone(LONDON).strftime("%Y-%m-%d %H:%M")
    for d in dirs:
        f = Path(d) / "log.md"
        if not f.exists() or f.stat().st_mtime < since:
            with open(f, "a") as fh:
                fh.write(f"\n## {stamp}\n\n- ERROR: the errands run didn't log a result for this watch; see its log in logs/.\n")


def status(root=ROOT, now=None):
    now = now or datetime.now(LONDON)
    out = []
    for d in sorted(Path(root).glob("*/")):
        if (d / "task.md").exists() and not (d / "done").exists():
            try:
                out.append(state(d, now))
            except (OSError, ValueError) as e:
                out.append({"id": d.name, "dir": str(d), "title": d.name, "error": True, "result": f"ERROR: unreadable task.md: {e}",
                            "overdue": False, "due": False, "done": False, "ended": False})
    return out


def main(argv):
    now = datetime.now(LONDON)
    if argv[:1] == ["due"]:
        print("\n".join(due(argv[1:], now)))
    elif argv[:1] == ["unlogged"]:
        unlogged(float(argv[1]), argv[2:], now)
    elif argv[:1] == ["status"]:
        print(json.dumps(status(), indent=1))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
