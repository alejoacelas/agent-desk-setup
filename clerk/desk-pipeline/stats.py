#!/usr/bin/env python3
"""How Alejo uses the docket, computed from what the server keeps: dockets/<date>.json (what was shown),
page-actions/<date>.json (what he did on the page, with times) and the items' frontmatter in desk
(how each item ended, including what he decided in Slack replies before 17 November 2026). patterns.py hands this to an agent
that looks for patterns; the page's Patterns view shows both.

  stats.py [--days 30]   print the statistics as JSON
"""

import argparse
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

import sources
from lib import BEST, DATA, load, plain, read_fm

DATE_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}$")

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def item_fm(ref, cache):
    """Frontmatter of a desk item, following it into generated/archive/ once archived."""
    if ref in cache:
        return cache[ref]
    fm = None
    if ref.startswith(("systems/desk/generated/", "systems/desk/requested/")):
        p = BEST / ref
        if not p.exists() and ref.startswith("systems/desk/generated/"):
            p = BEST / ref.replace("systems/desk/generated/", "systems/desk/generated/archive/", 1)
        if p.is_dir():
            p = p / "README.md"
        if p.exists():
            fm = read_fm(p)[0]
    cache[ref] = fm
    return fm


def took(action, rec):
    """'took' when the action followed the recommendation, 'overrode' when it didn't, None for instructions."""
    if action == "instruct":
        return None
    if action in ("go", "done", "deputy"):  # the deputy is handed the recommended action
        return "took"
    return "took" if (action, rec) in (("skip", "skip"), ("snooze", "defer")) else "overrode"


def pct(a, b):
    return round(100 * a / b) if b else None


def compute(days=30, today=None):
    today = today or date.today()
    since = (today - timedelta(days=days)).isoformat()
    dockets = []
    for f in sorted((DATA / "dockets").glob("*.json")):
        if DATE_NAME.match(f.stem) and f.stem >= since:
            d = load(f"dockets/{f.name}")
            if d.get("sent_at") and not d.get("test"):  # published; previews have no sent_at
                dockets.append((f.stem, d, load(f"page-actions/{f.stem}.json", {})))
    titles = {s["slug"]: s.get("title") for s in sources.load_all()}

    fms = {}  # frontmatter read once per compute; the page server calls this on every request
    seen = {}  # primary ref -> what happened to it across dockets
    per_docket = []
    for name, d, acts in dockets:
        sent = datetime.fromisoformat(d["sent_at"]) if d.get("sent_at") else None
        times = []
        acted_here = 0
        for e in d.get("entries", []):
            ref = e.get("ref") or ((e.get("refs") or [{}])[0].get("ref"))
            if not ref:
                continue
            fm = item_fm(ref, fms)
            key = f"{ref}#{e.get('title')}" if ref.endswith(":new") else ref  # docket-raised frictions share friction:new
            s = seen.setdefault(key, {"ref": ref, "title": e.get("title") or e.get("line", "")[:80],
                                      "source": e.get("source") or sources.source_of(ref, fm), "shown": [],
                                      "actions": [], "sections": Counter(), "recs": Counter(), "kind": e.get("kind")})
            s["shown"].append(name)
            s["sections"][e.get("section") or "week"] += 1
            s["recs"][e.get("rec") or "do"] += 1
            s["title"] = e.get("title") or s["title"]
            mine = [a for a in acts.get(str(e.get("n")), []) if a.get("status") in ("applied", "done", "running", "queued")]
            if mine:
                acted_here += 1
            for a in mine:
                s["actions"].append({"docket": name, "action": a["action"], "rec": e.get("rec") or "do",
                                     "section": e.get("section") or "week", "at": a.get("at")})
                if sent and a.get("at"):
                    times.append((datetime.fromisoformat(a["at"]) - sent).total_seconds() / 60)
        day = date.fromisoformat(name)
        per_docket.append({"docket": name, "weekday": WEEKDAYS[day.weekday()], "entries": len(d.get("entries", [])),
                           "held": len(d.get("held") or []), "acted": acted_here,
                           "first_action_minutes": round(min(times)) if times else None})

    for s in seen.values():
        fm = item_fm(s["ref"], fms) or {}
        s["outcome"] = plain(fm.get("outcome")) if fm.get("closed") else ("drafted" if fm.get("draft") else
                                                                   "open" if fm else None)
        s["reason"] = plain(fm.get("reason"))

    by_source = defaultdict(lambda: Counter())
    for s in seen.values():
        c = by_source[s["source"]]
        c["distinct"] += 1
        c["times_shown"] += len(s["shown"])
        if s["actions"]:
            c["acted_on_page"] += 1
        for a in s["actions"]:
            c[a["action"]] += 1
            t = took(a["action"], a["rec"])
            if t:
                c[t] += 1
        if s["outcome"] in ("done", "dropped", "open", "drafted"):
            c[s["outcome"]] += 1
        if not s["actions"] and s["outcome"] in ("done", "dropped"):
            c["closed_without_page"] += 1
        if not s["actions"] and s["outcome"] not in ("done", "dropped"):
            c["never_acted"] += 1
    source_rows = []
    for src, c in sorted(by_source.items(), key=lambda x: -x[1]["distinct"]):
        decided = c["took"] + c["overrode"]
        source_rows.append({"source": src, "title": titles.get(src, src), **dict(c),
                            "acted_pct": pct(c["acted_on_page"], c["distinct"]),
                            "took_pct": pct(c["took"], decided),
                            "done_pct": pct(c["done"], c["done"] + c["dropped"]),
                            "avg_days_shown": round(c["times_shown"] / c["distinct"], 1)})

    def rate_by(key):
        rows = defaultdict(Counter)
        for s in seen.values():
            for k, n in s[key].items():
                rows[k]["times_shown"] += n
            for a in s["actions"]:
                k = a["section"] if key == "sections" else a["rec"]
                rows[k]["actions"] += 1
                t = took(a["action"], a["rec"])
                if t:
                    rows[k][t] += 1
        return {k: {**dict(v), "took_pct": pct(v["took"], v["took"] + v["overrode"])} for k, v in rows.items()}

    weekday = defaultdict(Counter)
    for p in per_docket:
        w = weekday[p["weekday"]]
        w["dockets"] += 1
        w["entries"] += p["entries"]
        w["acted"] += p["acted"]
        w["days_with_action"] += 1 if p["acted"] else 0
    lingering = sorted((s for s in seen.values() if not s["actions"] and s["outcome"] not in ("done", "dropped")),
                       key=lambda s: -len(s["shown"]))[:12]
    firsts = [p["first_action_minutes"] for p in per_docket if p["first_action_minutes"] is not None]
    all_actions = [a for s in seen.values() for a in s["actions"]]
    decided = [took(a["action"], a["rec"]) for a in all_actions]
    return {
        "window": {"from": since, "to": today.isoformat(), "days": days, "dockets": len(dockets)},
        "overall": {
            "entries_shown": sum(p["entries"] for p in per_docket),
            "distinct_items": len(seen),
            "acted_on_page": sum(1 for s in seen.values() if s["actions"]),
            "acted_pct": pct(sum(1 for s in seen.values() if s["actions"]), len(seen)),
            "page_actions": Counter(a["action"] for a in all_actions),
            "took_pct": pct(decided.count("took"), decided.count("took") + decided.count("overrode")),
            "dockets_with_page_action": sum(1 for p in per_docket if p["acted"]),
            "median_minutes_to_first_action": round(statistics.median(firsts)) if firsts else None,
            "closed_without_page": sum(1 for s in seen.values() if not s["actions"] and s["outcome"] in ("done", "dropped")),
            "still_open_never_acted": sum(1 for s in seen.values() if not s["actions"] and s["outcome"] not in ("done", "dropped")),
        },
        "by_source": source_rows,
        "by_section": rate_by("sections"),
        "by_rec": rate_by("recs"),
        "by_weekday": [{"weekday": w, **dict(weekday[w]), "acted_pct": pct(weekday[w]["acted"], weekday[w]["entries"])}
                       for w in WEEKDAYS if w in weekday],
        "per_docket": per_docket,
        "lingering": [{"title": s["title"], "source": s["source"], "ref": s["ref"], "days_shown": len(s["shown"]),
                       "first_shown": s["shown"][0], "last_shown": s["shown"][-1]} for s in lingering],
        "items": [{k: s[k] for k in ("ref", "title", "source", "kind", "outcome", "reason")}
                  | {"days_shown": len(s["shown"]), "first_shown": s["shown"][0], "last_shown": s["shown"][-1],
                     "actions": [f"{a['docket']} {a['action']} (rec {a['rec']})" for a in s["actions"]]}
                  for s in seen.values()],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    a = ap.parse_args()
    print(json.dumps(compute(a.days), indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    sys.exit(main())
