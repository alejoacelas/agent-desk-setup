#!/usr/bin/env python3
"""The weekly mail roundup: one sentence for each thread of the week to Friday 12:00 London that the mail sorter filed
without Alejo seeing it and that he might have wanted to see, grouped into sections. The docket page shows it
at the foot of that day's docket (Alejo, 2026-12-07, after a reply was archived unseen).

mail_roundup.py                    write roundups/<today>.json in the data folder
mail_roundup.py --day 2026-11-27   the roundup for the seven days up to 12:00 London on that day
mail_roundup.py --dry-run          print it and write nothing
"""

import argparse
import json
import re
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path

from lib import DESK, HERE, log, now_local, restricted_access, run_claude, run_job, save

MAIL_DATA = Path("/home/agent/.local/share/gmail-review")
FILED = ("summary", "bulk", "deleted")  # what left the inbox; `calls` is automated call mail
FIELDS = ("thread_id", "date", "from", "subject", "label", "line", "excerpt")
FIRST = ("people", "event", "money")  # sections Alejo wants at the top, in this order (2026-12-07)
LONDON = ZoneInfo("Europe/London")


def in_week(day):
    """A test for a record's date: within the seven days up to 12:00 London on `day`, the sorter's weekly cutoff."""
    end = datetime.combine(datetime.fromisoformat(day).date(), time(12), LONDON)

    def test(stamp):
        try:
            at = datetime.fromisoformat((stamp or "").replace("Z", "+00:00"))
        except ValueError:
            return False
        return end - timedelta(days=7) <= at < end
    return test


def week_records(day):
    """({thread_id: record} filed in the week up to 12:00 on `day`, [inbox lines of that week])."""
    this_week = in_week(day)
    filed, inbox = {}, []
    for f in sorted(MAIL_DATA.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].json")):
        try:
            week = json.loads(f.read_text())
        except (json.JSONDecodeError, OSError) as e:
            log(f"roundup: {f.name}: {e}")
            continue
        for kind in FILED:
            for r in week.get(kind) or []:
                if r.get("thread_id") and this_week(r.get("date")):
                    filed[r["thread_id"]] = {**r, "filed_as": kind}
        inbox += [f"{r.get('from')}: {r.get('line')}" for r in week.get("inbox") or [] if this_week(r.get("date"))]
    return filed, inbox


def build(day):
    filed, inbox = week_records(day)
    if not filed:
        return {"day": day, "sections": [], "of": 0}
    prompt = (HERE / "jobs/mail-roundup.md").read_text() + "\n\n## This run\n\n" + json.dumps({
        "day": day, "inbox_this_week": inbox,
        "filed": [{**{k: r.get(k) for k in FIELDS}, "filed_as": r["filed_as"]} for r in filed.values()],
    }, indent=1, ensure_ascii=False)
    result, is_error, logf = run_claude(prompt, restricted_access(), DESK, "mail-roundup", timeout=30 * 60)
    m = re.search(r"\{.*\}", result or "", re.S)
    if is_error or not m:
        raise RuntimeError(f"roundup agent failed; log {logf}: {(result or '')[-300:]}")
    sections = []
    for s in json.loads(m.group(0)).get("sections") or []:
        items = [{"line": i["line"].strip(), "from": filed[i["thread_id"]].get("from"), "url": filed[i["thread_id"]].get("url"),
                  "date": filed[i["thread_id"]].get("date"), "deleted": filed[i["thread_id"]]["filed_as"] == "deleted"}
                 for i in s.get("items") or [] if i.get("thread_id") in filed and (i.get("line") or "").strip()]
        if items and s.get("title"):
            sections.append({"title": s["title"].strip(), "items": items})
    rank = lambda s: next((n for n, word in enumerate(FIRST) if s["title"].lower().startswith(word)), len(FIRST))  # noqa: E731
    return {"day": day, "sections": sorted(sections, key=rank), "of": len(filed)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", help="YYYY-MM-DD; default today")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    day = a.day or now_local().date().isoformat()
    out = build(day)
    if a.dry_run:
        print(json.dumps(out, indent=1, ensure_ascii=False))
    else:
        save(f"roundups/{day}.json", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(run_job("mail-roundup", main))
