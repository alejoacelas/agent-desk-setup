#!/usr/bin/env python3
"""The docket page: https://agent-server.../docket shows a day's docket and takes Alejo's actions on it.

GET  /docket?d=<name>       the page (name: a file stem in dockets/, e.g. 2026-11-05; default: the latest docket)
GET  /docket/api/docket     that docket with the state of each entry's action
POST /docket/api/act        {d, n, action, until?, text?} queues an action; action is go, skip, snooze,
                            instruct or undo (undo removes the latest action still queued)

The page only queues. replies.py applies queued actions once they are a minute old, so undo has time to
work, and posts what it did in the docket's Slack thread. Preview dockets (docket.py --preview) take no
actions. Serves on 127.0.0.1:8773; Tailscale Serve maps /docket to it.
"""

import json
import re
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from lib import DATA, HERE, UTC, load, lock, save

ACTIONS = ("go", "skip", "snooze", "instruct")
NAME = re.compile(r"^\d{4}-\d{2}-\d{2}(-test|-preview)?$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def latest():
    names = sorted(f.stem for f in (DATA / "dockets").glob("*.json") if re.match(r"^\d{4}-\d{2}-\d{2}$", f.stem))
    return names[-1] if names else None


def docket(name):
    name = name or latest()
    if not name or not NAME.match(name) or not (DATA / "dockets" / f"{name}.json").exists():
        raise FileNotFoundError("no such docket")
    d = load(f"dockets/{name}.json")
    return name, d


def view(name):
    name, d = docket(name)
    thread = None
    if d.get("ts") and d.get("channel"):
        thread = f"https://team.slack.com/archives/{d['channel']}/p{d['ts'].replace('.', '')}"
    return {"name": name, "date": d.get("date"), "preview": bool(d.get("preview")), "test": bool(d.get("test")),
            "entries": d.get("entries", []), "held": len(d.get("held") or []), "mail_note": d.get("mail_note", ""),
            "actions": load(f"page-actions/{name}.json", {}), "thread": thread}


def act(body):
    name, d = docket(body.get("d"))
    if d.get("preview"):
        raise PermissionError("this is a preview; actions are off")
    n = str(int(body.get("n", 0)))
    if not any(str(e["n"]) == n for e in d.get("entries", [])):
        raise ValueError("no such entry")
    a = body.get("action")
    with lock("page-actions", wait=10):
        acts = load(f"page-actions/{name}.json", {})
        mine = acts.setdefault(n, [])
        if a == "undo":
            queued = [x for x in mine if x["status"] == "queued"]
            if not queued:
                raise PermissionError("already applied; reply in the Slack thread to change it")
            mine.remove(queued[-1])
        elif a in ACTIONS:
            if a == "snooze" and not DATE.match(str(body.get("until", ""))):
                raise ValueError("snooze needs a date")
            if a == "instruct" and not str(body.get("text", "")).strip():
                raise ValueError("empty instruction")
            if a != "instruct":
                # A new decision replaces one still waiting; instructions add up.
                mine[:] = [x for x in mine if not (x["status"] == "queued" and x["action"] != "instruct")]
            mine.append({"action": a, "until": body.get("until") if a == "snooze" else None,
                         "text": str(body.get("text", "")).strip()[:4000] if a == "instruct" else None,
                         "at": datetime.now(UTC).isoformat(), "status": "queued"})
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
        if path == "/api/docket":
            try:
                return self.send(200, view(q.get("d")))
            except FileNotFoundError as e:
                return self.send(404, {"error": str(e)})
        self.send(404, {"error": "not found"})

    def do_POST(self):
        # Any page Alejo opens can reach the tailnet; browsers mark cross-site requests, so refuse those.
        if self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            return self.send(403, {"error": "cross-site request"})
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
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8773
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
