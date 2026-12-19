"""Deputy runner: starts a run Alejo confirmed on a page this service serves, in one of two places:

- on the server, as Claude run as the `deputy` user, the only user there that may send messages to
  other people as Alejo, with sudo;
- on his Mac, as a BB thread in the `systems` project, which runs as Alejo with everything he can do
  there (his 1Password, Chrome, apps and files). The confirm page lets him pick; the docket suggests one.

Runs as alejo on 127.0.0.1:8791, reached at https://agent-server.example.ts.net:8443 through
Tailscale Serve. The docket page (written by `agent`) opens /confirm in a frame with the request;
this page shows exactly what will run, and Enter posts it back here. Three things keep `agent`
from starting a run itself:

- every request needs the Tailscale-User-Login header Tailscale Serve adds to be Alejo's, and a
  firewall rule (deputy-runner-guard.service) stops `agent` from calling the local port, where it
  could write that header itself;
- a run starts only from a POST whose Origin is this service's own, with the token the confirm
  page was served with, so a script on another origin (the docket, a page under /o) can't post it;
- requests, recurring requests and logs live in ~/.local/state/deputy-runner, which agent can't read.

GET /confirm?d=&n=&text=   the confirm page; ?revoke=<id> asks to stop a recurring request
POST /run, /revoke         from that page only
GET /recurring             the recurring requests, readable from the docket's origin

A recurring request runs daily, weekly or monthly at the time it was confirmed (Europe/London).
Each run's answer goes to the docket's answers strip through clerk's lib.post.
"""

import calendar
import html
import json
import os
import secrets
import subprocess
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

PORT = int(os.environ.get("DEPUTY_RUNNER_PORT", "8791"))
LOGIN = "you@example.com"
HOST = "agent-server.example.ts.net"
ORIGIN = f"https://{HOST}:8443"   # this service
DOCKET = f"https://{HOST}"        # the docket page's origin, the only one that may frame /confirm
STATE = Path(os.environ.get("DEPUTY_RUNNER_STATE", Path.home() / ".local/state/deputy-runner"))
WORKDIR = "/home/agent/best"
CLAUDE = ["sudo", "-n", "-H", "-u", "deputy", "/home/deputy/.local/bin/claude", "-p",
          "--dangerously-skip-permissions", "--chrome"]
# A Mac run is a BB thread, started through the server's BB machine, which is enrolled as `alejo` so that
# `agent` holds no BB credential and can't start Mac threads itself (bb-connect/README in this repo's
# server/bb-connect). BB_PROJECT is the `systems` project, whose threads run on the Mac.
BB = [str(Path.home() / ".local/lib/bb-connect/bb")]
BB_PROJECT = "<id>"
WHERE = {"server": "the server", "mac": "your Mac"}
POST_ANSWER = ["sudo", "-n", "-H", "-u", "agent", "/usr/bin/python3", "-c",
               "import json,sys,lib; a=json.load(sys.stdin); lib.post(a['text'], a['docket'] or None, request=a['request'])"]
PIPELINE = "/home/agent/work/clerk/desk-pipeline"
TZ = ZoneInfo("Europe/London")
MAX_TEXT = 20000
TIMEOUT = 3600
START_WAIT = 20  # seconds before waiting for a Mac thread to go idle, so its pre-start idle state isn't taken as the end
EVERY = ("daily", "weekly", "monthly")
PREAMBLE = ("Alejo delegated this request to you himself and confirmed its exact text. "
            "Follow your standing instructions in ~/.claude/CLAUDE.md.{context}\n\nThe request:\n\n")
MAC_PREAMBLE = ("You are Alejo's deputy on his Mac: he delegated this request to you himself and confirmed its exact "
                "text on the docket, so it is his approval for what it names, including sending what it says to send. "
                "You act as him with everything he can do on this Mac. When part of it needs his own hands (a sign-in, "
                "2FA, a payment, a choice only he can make), do everything around that part first, then leave his part "
                "ready: open the page in his main Mac's Chrome or the app he needs, fill what you can, put anything he "
                "must paste on his clipboard, and end with numbered steps naming the exact window, tab, field and button. "
                "Your final message is shown on the docket's answers strip: a few plain lines.{context}\n\nThe request:\n\n")

_tokens = {}  # token -> issued at; one confirm page each, valid for an hour
_lock = threading.Lock()


def now():
    return datetime.now(TZ)


def load(name, default):
    path = STATE / name
    return json.loads(path.read_text()) if path.exists() else default


def save(name, value):
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = STATE / (name + ".tmp")
    tmp.write_text(json.dumps(value, indent=1, ensure_ascii=False))
    tmp.replace(STATE / name)


def new_id():
    return now().strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(2)


def run_server(text, context, log):
    try:
        out = subprocess.run(CLAUDE, input=PREAMBLE.format(context=context) + text, cwd=WORKDIR,
                             capture_output=True, text=True, timeout=TIMEOUT)
        log["code"] = out.returncode
        return out.stdout.strip() or f"The deputy run gave no answer (exit {out.returncode}): {out.stderr.strip()[-600:]}"
    except subprocess.TimeoutExpired:
        log["code"] = "timeout"
        return f"The deputy run was stopped after {TIMEOUT // 60} minutes. Check what it sent before asking again."


def bb(*args, stdin=None, timeout=120):
    out = subprocess.run(BB + list(args), input=stdin, capture_output=True, text=True, timeout=timeout, cwd="/tmp")
    if out.returncode:
        raise RuntimeError(f"bb {args[0]} {args[1]} failed (exit {out.returncode}): {(out.stderr or out.stdout).strip()[-400:]}")
    return out.stdout


def run_mac(text, context, log, title):
    """Start a BB thread on the Mac, wait for its turn to end, and return its final message."""
    try:
        made = json.loads(bb("thread", "create", "--project", BB_PROJECT, "--title", title, "--prompt-file", "-", "--json",
                             stdin=MAC_PREAMBLE.format(context=context) + text))
        tid = (made.get("thread") or made).get("id")
        log["thread"] = tid
        if not tid:
            raise RuntimeError(f"bb thread create returned no thread id: {json.dumps(made)[:300]}")
    except (RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
        log["code"] = "bb"
        return f"The Mac deputy didn't start: {e}. The Mac may be asleep or BB closed; ask again when it's awake."
    # A turn first goes busy, then idle; wait for idle after a short start so an instant idle isn't the old state.
    time.sleep(START_WAIT)
    try:
        bb("thread", "wait", tid, "--status", "idle", "--timeout", f"{TIMEOUT}s", timeout=TIMEOUT + 60)
        out = bb("thread", "output", tid).strip()
        log["code"] = 0
        return (out or "The Mac deputy finished without a final message.") + f"\n\nBB thread: {tid}"
    except (RuntimeError, subprocess.TimeoutExpired) as e:
        log["code"] = "wait"
        return f"The Mac deputy is still running or its answer couldn't be read ({e}). It is BB thread {tid}."


def run(rid, text, docket="", entry="", recurring=None, where="server"):
    """Run the request where Alejo chose and post its answer to the docket. Called in its own thread."""
    context = f" It came from the docket of {docket}" + (f", entry {entry}." if entry else ".") if docket else ""
    if recurring:
        context += f" It is a recurring request ({recurring}); this is one of its scheduled runs."
    log = {"id": rid, "at": now().isoformat(timespec="seconds"), "text": text, "docket": docket, "entry": entry, "where": where}
    if where == "mac":
        first = text.strip().splitlines()[0] if text.strip() else "request"
        answer = run_mac(text, context, log, ("Deputy: " + first)[:80])
    else:
        answer = run_server(text, context, log)
    log["answer"] = answer
    log["ended"] = now().isoformat(timespec="seconds")
    (STATE / "runs").mkdir(parents=True, exist_ok=True)
    (STATE / "runs" / f"{rid}.json").write_text(json.dumps(log, indent=1, ensure_ascii=False))
    posted = subprocess.run(POST_ANSWER, cwd=PIPELINE, capture_output=True, text=True, timeout=120, input=json.dumps(
        {"text": ("Deputy on your Mac: " if where == "mac" else "Deputy: ") + answer, "docket": docket,
         "request": ("sudo (recurring) " if recurring else "sudo ") + text}))
    if posted.returncode:
        log["post_error"] = posted.stderr.strip()[-600:]
        (STATE / "runs" / f"{rid}.json").write_text(json.dumps(log, indent=1, ensure_ascii=False))


def start(text, docket="", entry="", recurring=None, where="server"):
    rid = new_id()
    threading.Thread(target=run, args=(rid, text, docket, entry, recurring, where), daemon=True).start()
    return rid


def due(item, at):
    """True if a recurring request should run in the minute `at`."""
    hh, mm = map(int, item["at"].split(":"))
    if (at.hour, at.minute) != (hh, mm) or item.get("last_run", "")[:10] == at.date().isoformat():
        return False
    created = datetime.fromisoformat(item["created"])
    if item["every"] == "weekly":
        return at.weekday() == created.weekday()
    if item["every"] == "monthly":  # on the day it was created, or the month's last day if shorter
        return at.day == min(created.day, calendar.monthrange(at.year, at.month)[1])
    return True


def schedule_forever():
    while True:
        at = now()
        with _lock:
            items = load("recurring.json", [])
            for item in items:
                if due(item, at):
                    item["last_run"] = at.isoformat(timespec="seconds")
                    start(item["text"], recurring=describe(item), where=item.get("where", "server"))
            save("recurring.json", items)
        time.sleep(60 - now().second)


def describe(item):
    created = datetime.fromisoformat(item["created"])
    when = {"daily": "every day", "weekly": f"every {created.strftime('%A')}",
            "monthly": f"monthly on day {created.day}"}[item["every"]]
    return f"{when} at {item['at']}" + (", on your Mac" if item.get("where") == "mac" else "")


PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Deputy</title>
<style>
:root{color-scheme:light dark;--bg:#fff;--fg:#1a1a1a;--dim:#666;--line:#ddd;--go:#0a6b3d}
@media (prefers-color-scheme:dark){:root{--bg:#1b1b1d;--fg:#eee;--dim:#999;--line:#3a3a3d;--go:#4fd18b}}
html,body{margin:0;height:100%;background:transparent;font:15px/1.45 -apple-system,system-ui,sans-serif;color:var(--fg)}
main{position:fixed;inset:0;background:var(--bg);padding:18px 20px;display:flex;flex-direction:column;gap:12px;box-sizing:border-box}
h1{font-size:15px;margin:0}p{margin:0;color:var(--dim)}
pre{margin:0;white-space:pre-wrap;word-break:break-word;overflow:auto;flex:1;min-height:60px;font:13px/1.45 ui-monospace,monospace;
 border:1px solid var(--line);border-radius:6px;padding:10px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
button,select{font:inherit;padding:6px 12px;border-radius:6px;border:1px solid var(--line);background:transparent;color:inherit}
button.go{border-color:var(--go);color:var(--go);font-weight:600}kbd{font:12px ui-monospace,monospace;color:var(--dim)}
#msg{color:var(--dim)}
</style>
<main>
<h1>__TITLE__</h1>
<p>__NOTE__</p>
<pre id="text"></pre>
<p id="wnote"></p>
<div class="row">__WHERE____REPEAT__
<button class="go" id="go">__VERB__ <kbd>Enter</kbd></button><button id="no">Cancel <kbd>Esc</kbd></button><span id="msg"></span></div>
</main>
<script>
const DATA = __DATA__;
const tell = m => parent.postMessage(m, DATA.docket);
document.getElementById("text").textContent = DATA.text;
const NOTES = {server: "On the server the deputy can send mail and Slack as you and has sudo.",
               mac: "On your Mac it is a BB thread with everything you can do there: 1Password, Chrome, apps, files. Anything that needs your hands it opens and leaves ready for you."};
const where = document.getElementById("where");
const showWhere = () => { if (where) document.getElementById("wnote").textContent = NOTES[where.value]; };
if (where) where.onchange = showWhere;
showWhere();
let sent = false;
async function go() {
  if (sent) return; sent = true;
  document.getElementById("msg").textContent = "Starting…";
  const repeat = document.getElementById("repeat");
  const r = await fetch(DATA.post, {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({token: DATA.token, every: repeat ? repeat.value : "",
                          where: document.getElementById("where") ? document.getElementById("where").value : ""})});
  const d = await r.json().catch(() => ({error: "HTTP " + r.status}));
  if (d.error) { sent = false; document.getElementById("msg").textContent = d.error; return; }
  document.getElementById("msg").textContent = d.message;
  tell({deputy: DATA.done, id: d.id});
  if (parent === window) setTimeout(() => window.close(), 1500);
}
function no() { tell({deputy: "cancelled"}); if (parent === window) window.close(); }
document.getElementById("go").onclick = go;
document.getElementById("no").onclick = no;
addEventListener("keydown", e => {
  if (e.key === "Escape") { e.preventDefault(); no(); }
  else if (e.key === "Enter" && e.target.tagName !== "SELECT" && e.target.id !== "no") { e.preventDefault(); go(); }
});
document.getElementById("go").focus();
</script>
"""
PROBLEM = """<!doctype html><meta charset="utf-8"><title>Deputy</title>
<body style="font:15px -apple-system,system-ui,sans-serif;background:#fff;color:#1a1a1a;padding:20px">
<p>__TEXT__</p><p><button id="no">Close (Esc)</button></p>
<script>
const no = () => { parent.postMessage({deputy: "cancelled"}, __DOCKET__); if (parent === window) window.close(); };
document.getElementById("no").onclick = no;
addEventListener("keydown", e => { if (e.key === "Escape" || e.key === "Enter") { e.preventDefault(); no(); } });
document.getElementById("no").focus();
</script>
"""
def where_select(chosen):
    return ('<label>Run on <select id="where">' + "".join(
        f'<option value="{k}"{" selected" if k == chosen else ""}>{v}</option>' for k, v in WHERE.items()) + "</select></label>")


REPEAT = ('<label>Repeat <select id="repeat"><option value="">once, now</option><option value="daily">every day at this time</option>'
          '<option value="weekly">every week, this day and time</option><option value="monthly">every month, this day and time</option></select></label>')


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, code, body, kind="application/json", extra=()):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        if self.headers.get("Tailscale-User-Login", "") != LOGIN:
            self.answer(403, {"error": "only Alejo's tailnet login may use the deputy"})
            return False
        return True

    def do_GET(self):
        if not self.allowed():
            return
        url = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/recurring":
            with _lock:
                items = load("recurring.json", [])
            self.answer(200, [{**i, "schedule": describe(i)} for i in items],
                        extra=[("Access-Control-Allow-Origin", DOCKET)])
        elif url.path == "/confirm":
            self.confirm(q)
        else:
            self.answer(404, {"error": "not found"})

    def problem(self, code, text):
        """A confirm page that can't be shown: say why, and let Escape close the frame."""
        self.answer(code, PROBLEM.replace("__TEXT__", html.escape(text)).replace("__DOCKET__", json.dumps(DOCKET)), "text/html",
                    extra=[("Content-Security-Policy", f"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors {DOCKET}")])

    def confirm(self, q):
        token = secrets.token_urlsafe(24)
        if q.get("revoke"):
            with _lock:
                item = next((i for i in load("recurring.json", []) if i["id"] == q["revoke"]), None)
            if not item:
                self.problem(404, "No such recurring request. It may already have been stopped.")
                return
            pending = {"revoke": item["id"]}
            title, note, verb, repeat, where = "Stop this recurring deputy request?", describe(item).capitalize() + ".", "Stop it", "", ""
            data = {"text": item["text"], "post": "/revoke", "done": "revoked"}
        else:
            text = q.get("text", "").strip()
            if not text or len(text) > MAX_TEXT:
                self.problem(400, f"The request is empty or over {MAX_TEXT} characters.")
                return
            pending = {"text": text, "docket": q.get("d", "")[:40], "entry": q.get("n", "")[:8]}
            title = "Run this as the deputy?"
            note = "It runs exactly this text, where you choose below."
            where = where_select(q.get("where") if q.get("where") in WHERE else "server")
            verb, repeat, data = "Run", REPEAT, {"text": text, "post": "/run", "done": "started"}
        with _lock:
            for old in [t for t, p in _tokens.items() if time.time() - p["at"] > 3600]:
                del _tokens[old]
            _tokens[token] = {"at": time.time(), **pending}
        page = (PAGE.replace("__TITLE__", html.escape(title)).replace("__NOTE__", html.escape(note))
                .replace("__VERB__", verb).replace("__REPEAT__", repeat).replace("__WHERE__", where)
                .replace("__DATA__", json.dumps({**data, "token": token, "docket": DOCKET}).replace("<", "\\u003c")))
        self.answer(200, page, "text/html", extra=[
            ("Content-Security-Policy", f"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                        f"connect-src 'self'; frame-ancestors {DOCKET}"),
            ("Referrer-Policy", "no-referrer")])

    def do_POST(self):
        if not self.allowed():
            return
        if self.headers.get("Origin") != ORIGIN:
            self.answer(403, {"error": "this must come from the deputy's own confirm page"})
            return
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0) or 0)))
        except ValueError:
            self.answer(400, {"error": "bad request"})
            return
        with _lock:
            pending = _tokens.pop(body.get("token", ""), None)
        path = urlsplit(self.path).path
        if not pending or time.time() - pending["at"] > 3600:
            self.answer(403, {"error": "this confirm page has expired or was already used; open it again"})
        elif path == "/run" and "text" in pending:
            every = body.get("every") or ""
            where = body.get("where") or "server"
            if every and every not in EVERY:
                self.answer(400, {"error": "unknown repeat"})
            elif where not in WHERE:
                self.answer(400, {"error": "unknown place to run"})
            elif every:
                at = now()
                item = {"id": new_id(), "text": pending["text"], "every": every, "at": at.strftime("%H:%M"),
                        "created": at.isoformat(timespec="seconds"), "last_run": at.isoformat(timespec="seconds"), "where": where}
                with _lock:
                    save("recurring.json", load("recurring.json", []) + [item])
                start(pending["text"], pending["docket"], pending["entry"], describe(item), where)
                self.answer(200, {"id": item["id"], "message": f"Running now, then {describe(item)}."})
            else:
                rid = start(pending["text"], pending["docket"], pending["entry"], where=where)
                self.answer(200, {"id": rid, "message": ("Started on your Mac as a BB thread. " if where == "mac" else "Started. ")
                                  + "The answer will show in the docket."})
        elif path == "/revoke" and "revoke" in pending:
            with _lock:
                save("recurring.json", [i for i in load("recurring.json", []) if i["id"] != pending["revoke"]])
            self.answer(200, {"id": pending["revoke"], "message": "Stopped."})
        else:
            self.answer(400, {"error": "bad request"})


def main():
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    threading.Thread(target=schedule_forever, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
