#!/usr/bin/env python3
"""The docket page: https://agent-server.../docket shows a day's docket and takes Alejo's actions on it.

GET  /docket?d=<name>       the page (name: a file stem in dockets/, e.g. 2026-11-05; default: the latest docket,
                            which is today's once the 8 am docket is sent)
GET  /docket/api/docket     that docket with the state of each entry's action, and the days around it
GET  /docket/api/sources     every source in sources/ with its schedule, next date and what it raised lately
GET  /docket/api/patterns?d=<date>  a usage review (patterns.py): statistics, findings and suggestions,
                            with the state of each suggestion's action; default: the latest
GET  /docket/api/done       closed desk items (generated/ and requested/, archive included) and mail Alejo
                            skipped or marked done on the page, newest closed first, for the Done view
GET  /docket/manifest.webmanifest, /docket/icon-*.png   let Chrome install the page as the Docket app (⌥D on the Mac)
POST /docket/api/act        {d, n, action, until?, text?, follows?} (n "prompt" with instruct: a message not tied to
                            an entry; follows, follows_i: the `at` and index of the earlier answer in the strip it follows up)
                            queues an action; action is go (the page's f), skip, snooze,
                            instruct, done (he did it himself), deputy (with run: the entry was handed to the
                            deputy; a record only) or undo (undo removes the latest action still queued). d is a docket
                            name, or patterns-<date> for a usage review's suggestions. Only Alejo's tailnet
                            login (the Tailscale-User-Login header, as /o checks) may post.

The page only queues. replies.py applies queued actions once they are a minute old, so undo has time to
work, and writes what it did, and the reply run's answer, to answers/<docket>.json, which the page shows
in the docket's answers strip; alerts (lib.alert) show at the top of the latest docket. The page is the
only way in: nothing goes through Slack. Preview dockets (docket.py --preview) take no actions. Serves on
127.0.0.1:8773; Tailscale Serve maps /docket to it.

The deputy (the server user that can send) is started only by its runner, a separate service, after Alejo
confirms on the runner's own panel. The page frames that panel and reads the runner's recurring requests;
this server has no part in it beyond recording `deputy` on the entry. It sends no Content-Security-Policy
header, so nothing here limits the frame or that fetch.
"""

import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import sources
import stats
from lib import DATA, DESK, EDITOR_LOGIN, HERE, UTC, alert_lines, attach_legacy_stopped_actions, load, lock, now_local, open_link, read_fm, recent_alerts, running, save

MANIFEST = {"name": "Docket", "short_name": "Docket", "start_url": "/docket", "scope": "/docket",
            "display": "standalone", "background_color": "#fbfaf8", "theme_color": "#fbfaf8",
            "icons": [{"src": "/docket/icon-192.png?v=2", "sizes": "192x192", "type": "image/png"},
                      {"src": "/docket/icon-512.png?v=2", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                      {"src": "/docket/icon-maskable-512.png?v=2", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}
ICONS = ("/icon-192.png", "/icon-512.png", "/icon-maskable-512.png")
ACTIONS = ("go", "skip", "snooze", "instruct", "done", "deputy")
NAME = re.compile(r"^\d{4}-\d{2}-\d{2}(-test|-preview)?$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAIL_DATA = Path("/home/agent/.local/share/gmail-review")


def days():
    return sorted(f.stem for f in (DATA / "dockets").glob("*.json") if DATE.match(f.stem))


def latest():
    names = days()
    return names[-1] if names else None


def docket(name):
    """(name, record) of a docket, or of a usage review when name is patterns-<date>."""
    if str(name or "").startswith("patterns-"):
        day = name[len("patterns-"):]
        if not DATE.match(day) or not (DATA / "patterns" / f"{day}.json").exists():
            raise FileNotFoundError("no such review")
        return name, load(f"patterns/{day}.json")
    name = name or latest()
    if not name or not NAME.match(name) or not (DATA / "dockets" / f"{name}.json").exists():
        raise FileNotFoundError("no such docket")
    d = load(f"dockets/{name}.json")
    return name, d


def sources_view():
    today = now_local().date()
    items = stats.compute(30, today)["items"]
    out = []
    for s in sources.load_all():
        mine = [i for i in items if i["source"] == s["slug"]]
        acts = sorted(a for i in mine for a in i["actions"])
        nxt = sources.next_due(s.get("schedule"), today)
        out.append({k: s.get(k) for k in ("slug", "title", "type", "schedule", "time", "runs", "why", "next")}
                   | {"body": s["body"].strip(), "next_due": nxt.isoformat() if nxt else None,
                      "raised_30d": len(mine), "shown_30d": sum(i["days_shown"] for i in mine),
                      "last_shown": max((i["last_shown"] for i in mine), default=None),
                      "last_action": acts[-1] if acts else None,
                      "outcomes": {o: sum(1 for i in mine if i["outcome"] == o) for o in ("done", "dropped", "open")}})
    return {"today": today.isoformat(), "sources": out}


def patterns_view(day):
    names = sorted(f.stem for f in (DATA / "patterns").glob("*.json") if DATE.match(f.stem))
    day = day or (names[-1] if names else None)
    if not day or day not in names:
        raise FileNotFoundError("no usage review yet")
    p = load(f"patterns/{day}.json")
    return {"name": f"patterns-{day}", "date": day, "names": names, "stats": p.get("stats"),
            "findings": p.get("findings", []), "entries": p.get("entries", []),
            "generated_at": p.get("generated_at"), "actions": load(f"page-actions/patterns-{day}.json", {}),
            "answers": load(f"answers/patterns-{day}.json", [])}


def alerts():
    """Current failures plus recent events that need attention, such as stopped actions."""
    try:
        live = alert_lines()
    except Exception as e:
        live = [f"Couldn't check the sources: {e}"]
    out = [{"text": t, "live": True} for t in live]
    return out + [a for a in reversed(recent_alerts()) if a["text"] not in live]


def filed(day):
    """Mail the sorter archived without Alejo seeing it in the inbox: its `summary` records dated `day` or the
    day before, newest first. `bulk` records (marketing and the like) are left out."""
    days_ = {day, (date.fromisoformat(day) - timedelta(days=1)).isoformat()}
    out = {}
    for f in sorted(MAIL_DATA.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].json")):
        try:
            week = json.loads(f.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        for r in week.get("summary") or []:
            if r.get("thread_id") and (r.get("date") or "")[:10] in days_:
                out[r["thread_id"]] = {k: r.get(k) for k in ("from", "date", "line", "url", "label")}
    return sorted(out.values(), key=lambda r: r["date"], reverse=True)


def view(name):
    name, d = docket(name)
    names = days()
    prev = [x for x in names if x < name[:10]]
    nxt = [x for x in names if x > name[:10]]
    return {"name": name, "date": d.get("date"), "prev": prev[-1] if prev else None, "next": nxt[0] if nxt else None,
            "latest": name == latest(), "preview": bool(d.get("preview")), "test": bool(d.get("test")),
            "entries": d.get("entries", []), "held": len(d.get("held") or []),
            "actions": load(f"page-actions/{name}.json", {}), "answers": load(f"answers/{name}.json", []),
            "alerts": alerts() if name == latest() else [], "running": running() if name == latest() else None,
            "filed": filed(d["date"]) if DATE.match(d.get("date") or "") else [],
            "roundup": load(f"roundups/{d.get('date')}.json", {}) or None}  # mail_roundup.py, Fridays


def _title(path, fm, body, titles):
    if titles.get(path):
        return titles[path]
    if fm.get("title"):
        return str(fm["title"])
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    stem = path.rstrip("/").split("/")[-1].removesuffix(".md")
    return re.sub(r"^\d{4}-\d{2}-\d{2}-", "", stem).replace("-", " ").capitalize()


def done_view():
    """Everything finished, newest closed first: desk items with `closed:` (generated/, its archive, and
    requested/), titled as the docket last showed them, and mail, errands and frictions Alejo skipped or
    marked done on the page (they have no desk item). The page filters these as Alejo types."""
    titles, shown, page = {}, {}, {}
    for f in sorted((DATA / "dockets").glob("*.json")):
        if not NAME.match(f.stem) or f.stem.endswith("-preview"):
            continue
        d = load(f"dockets/{f.name}")
        acts = load(f"page-actions/{f.stem}.json", {})
        for e in d.get("entries", []):
            refs = [r for r in e.get("refs") or [{"ref": e.get("ref"), "url": e.get("url")}] if r.get("ref")]
            for r in refs:
                titles[r["ref"]] = e.get("title") or titles.get(r["ref"])
                shown[r["ref"]] = f.stem[:10]
            other = [r for r in refs if not r["ref"].startswith("systems/desk/")]  # mail, errands, frictions: no desk item
            applied = [a for a in acts.get(str(e.get("n")), []) if a.get("status") == "applied" and a["action"] in ("skip", "done", "go")]
            if not other or not applied:
                continue
            a = applied[-1]
            kind = {"skip": "skip", "defer": "snooze"}.get(e.get("rec"), "go") if a["action"] == "go" else a["action"]
            if kind == "snooze":
                continue
            for r in other:
                page.pop(r["ref"], None)  # shown once, on the latest docket that decided it
            page[other[0]["ref"]] = {
                "path": other[0]["ref"], "refs": [r["ref"] for r in other], "title": e.get("title") or other[0]["ref"],
                "why": e.get("why") or "", "next": e.get("action") or "", "url": other[0].get("url"),
                "outcome": {"skip": "dropped", "done": "done", "go": "taken"}[kind],
                "reason": {"skip": "skipped on the docket page", "done": "marked done on the docket page",
                           "go": "recommendation taken on the docket page"}[kind],
                "closed": (a.get("applied_at") or a["at"])[:10], "docket": f.stem,
                "kind": other[0]["ref"].split(":", 1)[0]}
    items = []
    for pattern in ("generated/20*/*", "generated/archive/*/*", "requested/20*/*"):
        for f in DESK.glob(pattern):
            p = f / "README.md" if f.is_dir() else f
            if p.suffix != ".md" or not p.exists():
                continue
            try:
                fm, body = read_fm(p)
            except (OSError, UnicodeDecodeError):
                continue
            if not fm.get("closed"):
                continue
            path = "systems/desk/" + str(f.relative_to(DESK))
            items.append({"path": path, "title": _title(path, fm, body, titles), "why": str(fm.get("why") or ""),
                          "next": str(fm.get("next") or ""), "outcome": str(fm.get("outcome") or "done"),
                          "reason": str(fm.get("reason") or fm.get("done_evidence") or ""),
                          "closed": str(fm["closed"])[:10], "url": open_link(f), "source": fm.get("source"),
                          "todo": bool(fm.get("todo")), "people": fm.get("people") or [],
                          "last_shown": shown.get(path), "kind": "todo" if fm.get("todo") else f.relative_to(DESK).parts[0]})
    items += page.values()
    items.sort(key=lambda i: (i["closed"], i["path"]), reverse=True)
    return {"today": now_local().date().isoformat(), "items": items}


def act(body):
    name, d = docket(body.get("d"))
    if d.get("preview"):
        raise PermissionError("this is a preview; actions are off")
    a = body.get("action")
    if body.get("n") == "prompt":  # a message about the docket as a whole, typed after /
        n = "prompt"
        if a not in ("instruct", "undo"):
            raise ValueError("a message can only be sent or undone")
    else:
        n = str(int(body.get("n", 0)))
        entry = next((e for e in d.get("entries", []) if str(e["n"]) == n), None)
        if entry is None:
            raise ValueError("no such entry")
        if a == "go" and entry.get("by") in ("you", "deputy") and entry.get("rec", "do") == "do":
            raise ValueError("an agent can't do this one: it is yours" if entry["by"] == "you" else
                             "an agent can't do this one: it needs the deputy")
        if a == "deputy" and not str(body.get("run", "")).strip():
            raise ValueError("a deputy handover needs its run id")
    with lock("page-actions", wait=10):
        acts = load(f"page-actions/{name}.json", {})
        mine = acts.setdefault(n, [])
        if a == "undo":
            # not one being retried, and never a deputy handover: its run was started outside the page
            queued = [x for x in mine if x["status"] == "queued" and not x.get("attempts") and x["action"] != "deputy"]
            if not queued and mine and mine[-1]["action"] == "deputy":
                raise PermissionError("a deputy run can't be undone from the page")
            if not queued:
                raise PermissionError("already applied; send a message (/) to change it")
            mine.remove(queued[-1])
        elif a in ACTIONS:
            if a == "snooze" and not DATE.match(str(body.get("until", ""))):
                raise ValueError("snooze needs a date")
            if a == "instruct" and not str(body.get("text", "")).strip():
                raise ValueError("empty instruction")
            # A follow-up names the earlier answer by its place in answers/<docket>.json (only ever appended
            # to) and its time, since two answers can share a second.
            follows = body.get("follows") if n == "prompt" and a == "instruct" else None
            if follows:
                earlier, i = load(f"answers/{name}.json", []), body.get("follows_i")
                if not isinstance(i, int) or not 0 <= i < len(earlier) or earlier[i].get("at") != follows:
                    raise ValueError("no such earlier answer to follow up")
            if a != "instruct":
                # A new decision replaces one still waiting, unless a run already carried that one out and only
                # has to finish it (replies.py); instructions add up.
                mine[:] = [x for x in mine if not (x["status"] == "queued" and x["action"] not in ("instruct", "deputy")
                                                   and "done_line" not in x and "answer" not in x)]
            mine.append({"action": a, "until": body.get("until") if a == "snooze" else None,
                         "text": str(body.get("text", "")).strip()[:4000] if a == "instruct" else None,
                         "at": datetime.now(UTC).isoformat(), "status": "queued", **({"follows": follows, "follows_i": i} if follows else {}),
                         **({"run": str(body["run"]).strip()[:200]} if a == "deputy" else {})})
        else:
            raise ValueError("unknown action")
        if not mine:
            acts.pop(n)
        save(f"page-actions/{name}.json", acts)
    return {"ok": True, "actions": acts}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, kind="application/json"):
        raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def route(self):
        path, _, query = self.path.partition("?")
        params = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
        return re.sub(r"^/docket(?=/|$)", "", path) or "/", params

    def do_GET(self):
        path, q = self.route()
        if path in ("/", "/index.html"):
            return self.send(200, (HERE / "docket.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/manifest.webmanifest":
            return self.send(200, MANIFEST, "application/manifest+json")
        if path in ICONS:
            return self.send(200, (HERE / "docket-assets" / path[1:]).read_bytes(), "image/png")
        views = {"/api/docket": lambda: view(q.get("d")), "/api/sources": sources_view, "/api/done": done_view,
                 "/api/patterns": lambda: patterns_view(q.get("d"))}
        if path in views:
            try:
                return self.send(200, views[path]())
            except FileNotFoundError as e:
                return self.send(404, {"error": str(e)})
        self.send(404, {"error": "not found"})

    def do_POST(self):
        # Any page Alejo opens can reach the tailnet; browsers mark cross-site requests, so refuse those.
        if self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            return self.send(403, {"error": "cross-site request"})
        # An action can start a full-access run: only Alejo's tailnet login may send one, as for saving on /o.
        if self.headers.get("Tailscale-User-Login", "") != EDITOR_LOGIN:
            return self.send(403, {"error": f"Only {EDITOR_LOGIN}'s tailnet login can act on the docket."})
        path, _ = self.route()
        if path != "/api/act":
            return self.send(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
            self.send(200, act(body))
        except PermissionError as e:
            self.send(409, {"error": str(e)})
        except (ValueError, FileNotFoundError, TimeoutError) as e:
            self.send(400, {"error": str(e)})


if __name__ == "__main__":
    (DATA / "page-actions").mkdir(exist_ok=True)
    attach_legacy_stopped_actions()
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8773
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
