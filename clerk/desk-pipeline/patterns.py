#!/usr/bin/env python3
"""The weekly usage review: statistics on how Alejo uses the docket (stats.py), plus what an agent finds in
them and the changes it suggests. Saved as patterns/<date>.json; the page's Patterns view shows it, and
Alejo takes or drops each suggestion there the way he does docket entries (replies.py applies them,
following jobs/patterns.md).

docket.py runs it in the morning run on the day sources/patterns.md names, before the docket.
  patterns.py        run it now
  patterns.py --dry  print the agent's answer without saving
"""

import argparse
import json
import re
import sys
from datetime import datetime

import sources
import stats
from lib import DATA, DESK, HERE, UTC, load, log, now_local, restricted_access, run_claude, save


def previous():
    """Earlier suggestions and what Alejo did with each, so the agent neither repeats a dropped one nor
    forgets one he snoozed."""
    out = []
    for f in sorted((DATA / "patterns").glob("*.json"))[-8:]:
        p = load(f"patterns/{f.name}")
        acts = load(f"page-actions/patterns-{f.stem}.json", {})
        for e in p.get("entries", []):
            done = [a for a in acts.get(str(e["n"]), []) if a.get("status") != "failed"]
            out.append({"date": p.get("date"), "title": e.get("title"), "action": e.get("action"),
                        "alejo": [f"{a['action']}" + (f" until {a['until']}" if a.get("until") else "")
                                  + (f": {a['text']}" if a.get("text") else "") for a in done] or "no action"})
    return out


def run(dry=False):
    today = now_local().date()
    s = stats.compute(30, today)
    srcs = [{k: v for k, v in x.items() if k in ("slug", "title", "type", "schedule", "runs", "why")}
            for x in sources.load_all()]
    prompt = (HERE / "jobs/patterns.md").read_text() + "\n\n## This run\n\n" + json.dumps({
        "today": today.isoformat(), "statistics": s, "sources": srcs, "previous_suggestions": previous(),
        "data_folder": str(DATA), "pipeline_folder": str(HERE),
    }, indent=1, ensure_ascii=False, default=str)
    result, is_error, logf = run_claude(prompt, restricted_access(), DESK, "patterns")
    m = re.search(r"\{.*\}", result or "", re.S)
    if is_error or not m:
        raise RuntimeError(f"patterns agent failed; log {logf}: {(result or '')[-300:]}")
    out = json.loads(m.group(0))
    entries = []
    for e in out.get("suggestions") or []:
        if not e.get("title") or not e.get("action"):
            continue
        n = len(entries) + 1
        rec = e.get("rec") if e.get("rec") in ("do", "skip", "defer") else "do"
        ref = f"pattern:{today}-{n}"
        entries.append({"n": n, "ref": ref, "refs": [{"ref": ref}], "title": e["title"].strip(),
                        "why": (e.get("why") or "").strip(), "action": e["action"].strip(), "rec": rec,
                        "snooze": e.get("snooze"), "detail": (e.get("detail") or "").strip(),
                        "files": [str(x) for x in e.get("files") or []], "date": today.isoformat(),
                        "section": "suggest", "kind": "decision", "source": "patterns",
                        "line": f"{e['title'].strip()} · {(e.get('why') or '').strip()} · {e['action'].strip()} ({rec})"})
    record = {"date": today.isoformat(), "patterns": True, "generated_at": datetime.now(UTC).isoformat(),
              "stats": s, "findings": [f for f in out.get("findings") or [] if f.get("title")], "entries": entries}
    if dry:
        print(json.dumps(record, indent=1, ensure_ascii=False, default=str))
        return record
    (DATA / "patterns").mkdir(exist_ok=True)
    save(f"patterns/{today}.json", record)
    log(f"patterns: {len(record['findings'])} findings, {len(entries)} suggestions")
    return record


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    run(a.dry)
    return 0


if __name__ == "__main__":
    sys.exit(main())
