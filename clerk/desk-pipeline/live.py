#!/usr/bin/env python3
"""What works right now for the `agent` user, checked at the moment it is asked: live.py prints it as JSON.

The docket and reply jobs put this snapshot in their run's context, and `until.py` uses the same checks to
close entries that wait on a condition. It exists because status written in prose went stale (a route was
"not set up yet" in three files for days after `/_status` showed it live): nothing here is read from a doc.

One line per capability in docs/capabilities.md, keyed by the name its row gives. Every line starts with one
word: `ok`, `down`, `stale` (a copy older than its usual interval) or `unknown` (the check itself couldn't
run). Each check gets a few seconds and they run side by side, so the whole snapshot takes under a minute
even when the Mac is asleep. Standard library only, so any run can call it: `~/work/clerk/desk-pipeline/live.py`.
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "config.json").read_text())
BROKER = "http://127.0.0.1:8790"
BIN = Path.home() / ".local/bin"
WATCHES = Path.home() / ".local/share/gmail-review/watches"
DEPUTY_PORT = 8791

# Copies of Alejo's data: (name, path, hours after which the copy is stale, what feeds it).
# The Mac's jobs copy hourly, so anything older means the Mac slept or the job stopped.
EXPORTS = (
    ("chrome-history", "/srv/agent-share/chrome-history/visits.json", 3, "the Mac's hourly day-timeline job"),
    ("bb", "/srv/agent-share/bb/threads.json", 3, "the Mac's hourly day-timeline job"),
)
# The agent's own receivers: a message archive only changes when a message arrives, so the unit's last run
# is the check, not the file's age.
RECEIVERS = (("signal-archive", "signal-receive"), ("whatsapp-archive", "whatsapp-receive"),
             ("desk conversations", "desk-record"), ("desk links", "desk-links"), ("desk calendar", "desk-calendar"))


def age(seconds):
    seconds = max(0, int(seconds))
    if seconds < 5400:
        return f"{seconds // 60} min"
    if seconds < 2 * 86400:
        return f"{seconds // 3600} h"
    return f"{seconds // 86400} d {seconds % 86400 // 3600} h"


# ---------- broker ----------

def broker_status(timeout=5):
    """The broker's /_status as a dict, or raises OSError/ValueError."""
    with urllib.request.urlopen(BROKER + "/_status", timeout=timeout) as r:
        return json.loads(r.read())


def route_line(s):
    """One route's /_status record as a snapshot line. `readable` is as good as a route with no probe gets."""
    state = s.get("state")
    if state == "live":
        return "ok: live (its probe passed)"
    if state == "readable":
        return "ok: readable (secret read; no probe, so the upstream isn't tested)"
    return f"down: {state}" + (f" ({s['reason']})" if s.get("reason") else "")


def routes(status):
    return {f"route {name}": route_line(s) for name, s in sorted(status.items())}


def run(cmd, timeout):
    """(exit code or None when it couldn't run, last line of output)."""
    try:
        out = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
        text = (out.stdout if not out.returncode else out.stderr or out.stdout).strip()
        return out.returncode, (text.splitlines() or [""])[-1][:200]
    except subprocess.TimeoutExpired:
        return None, f"no answer in {timeout} s"
    except OSError as e:
        return None, str(e)[:200]


def command(cmd, timeout=30):
    code, text = run(cmd, timeout)
    if code == 0:
        return "ok" + (f": {text}" if text and len(text) < 60 else "")
    return f"down: {text or f'exit {code}'}"


def gh():
    return command([str(BIN / "gh"), "api", "user", "-q", ".login"])


def gog(account):
    line = command([str(BIN / "gog"), "-a", account, "-j", "gmail", "search", "in:inbox", "--max", "1"], 45)
    return "ok: Gmail answers" if line.startswith("ok") else line


def svc():
    line = command([str(BIN / "svc"), "status", "agent-broker"])
    return "ok: the broker's socket answers" if line.startswith("ok") else line


def tg():
    line = command([str(BIN / "tg"), "me"])
    return "ok: Telegram answers" if line.startswith("ok") else line


# ---------- the Mac ----------

def mac_run(timeout=20):
    """Whether a `mac-run` request would reach the Mac now. Asking for the result of a request that doesn't
    exist costs nothing and shows no notice: 404 means the plugin's listener on the Mac answered."""
    try:
        urllib.request.urlopen(BROKER + "/mac-run/result?id=live-check", timeout=timeout)
        return "ok: the Mac and BB answer"
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return "ok: the Mac and BB answer (a command still waits for Alejo's approval in BB)"
        return f"down: the Mac or BB doesn't answer ({e.code}: {e.read().decode(errors='replace')[:120].strip()}); asleep, or BB closed"
    except OSError as e:
        return f"down: {e}"


def deputy_runner():
    """`agent` may not connect to the runner (the guard rejects it), so this only looks for its listening socket."""
    try:
        out = subprocess.run(["ss", "-ltnH", f"sport = :{DEPUTY_PORT}"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError) as e:
        return f"unknown: {e}"
    if out.returncode:
        return f"unknown: ss failed ({out.stderr.strip()[:120]})"
    return listening(out.stdout)


def listening(ss_output):
    return (f"ok: listening on 127.0.0.1:{DEPUTY_PORT}" if ss_output.strip()
            else f"down: nothing listens on 127.0.0.1:{DEPUTY_PORT}; the docket's deputy panel won't open")


# The main Mac's Chrome, the one with the logins agents use. Go by deviceId: the extension's "Browser 1/2" names
# are assigned by it and get reordered (friction chrome-browser-names-swapped).
MAIN_MAC_CHROME = "00000000-0000-0000-0000-000000000000"


class Mcp:
    """A short stdio MCP session with Claude Code's own Claude in Chrome server (`claude --claude-in-chrome-mcp`), the
    one `--chrome` runs use. No model is involved: it relays tool calls to the extension through Anthropic's bridge,
    on the primary account (the default config dir), as Chrome runs do."""

    def __init__(self, deadline):
        self.deadline = deadline
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}
        self.p = subprocess.Popen([str(BIN / "claude"), "--claude-in-chrome-mcp"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env)
        self.n = 0
        self.ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "live.py", "version": "1"}})
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def send(self, msg):
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()

    def ask(self, method, params):
        import selectors
        self.n += 1
        self.send({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params})
        sel = selectors.DefaultSelector()
        sel.register(self.p.stdout, selectors.EVENT_READ)
        while True:
            left = self.deadline - time.monotonic()
            if left <= 0 or not sel.select(left):
                raise TimeoutError(method if method != "tools/call" else params["name"])
            line = self.p.stdout.readline()
            if not line:
                raise OSError("the Chrome MCP server exited")
            msg = json.loads(line)
            if msg.get("id") == self.n:
                if "error" in msg:
                    raise OSError(str(msg["error"].get("message"))[:160])
                return msg["result"]

    def call(self, tool, args=None):
        result = self.ask("tools/call", {"name": tool, "arguments": args or {}})
        texts = [c.get("text", "") for c in result.get("content", []) if c.get("type") == "text"]
        return result.get("isError", False), texts

    def close(self):
        self.p.kill()
        self.p.wait()


def chrome_line(browsers, answered, waited=None):
    """browsers: [{deviceId, name}] from list_connected_browsers; answered: whether the main Mac's extension
    answered tabs_context_mcp (None when it wasn't asked)."""
    listed = ", ".join(f"{b.get('deviceId')} ({b.get('name')})" for b in browsers) or "none"
    if not browsers:
        return "down: no browser connected (the Macs are asleep or Chrome is closed)"
    if not any(b.get("deviceId") == MAIN_MAC_CHROME for b in browsers):
        return f"down: the main Mac's Chrome ({MAIN_MAC_CHROME}) isn't connected; connected: {listed}"
    if answered:
        return f"ok: the main Mac's extension answers ({MAIN_MAC_CHROME}); connected: {listed}"
    return (f"down: the main Mac's Chrome is connected but its extension didn't answer tabs_context_mcp"
            f"{f' in {waited} s' if waited else ''}; connected: {listed}")


def chrome(timeout=15):
    """Whether the Claude in Chrome extension on the main Mac answers now: lists the connected browsers, selects the
    main Mac by deviceId and asks it for its tab groups (read only; opens no tab)."""
    if not (BIN / "claude").exists():
        return f"unknown: {BIN / 'claude'} isn't installed"
    mcp, browsers = None, []
    try:
        mcp = Mcp(time.monotonic() + timeout)
        error, texts = mcp.call("list_connected_browsers")
        try:
            browsers = json.loads(texts[0]) if texts and not error else []
        except ValueError:
            browsers = []
        if error or not isinstance(browsers, list):
            return f"down: list_connected_browsers: {' '.join(texts)[:160] or 'error'}"
        if not any(b.get("deviceId") == MAIN_MAC_CHROME for b in browsers):
            return chrome_line(browsers, None)
        error, texts = mcp.call("select_browser", {"deviceId": MAIN_MAC_CHROME})
        if error:
            return f"down: select_browser {MAIN_MAC_CHROME}: {' '.join(texts)[:160]}"
        error, texts = mcp.call("tabs_context_mcp")
        return chrome_line(browsers, not error)
    except TimeoutError as e:
        if browsers:
            return chrome_line(browsers, False, timeout)
        return f"down: the Chrome bridge didn't answer {e} in {timeout} s"
    except (OSError, ValueError) as e:
        return f"down: {e}"
    finally:
        if mcp:
            mcp.close()


def render_page():
    line = command([str(BIN / "render-page"), "--check"], 20)
    return "ok: its headless Chromium starts" if line.startswith("ok") else line


ENTRY = re.compile(r"^## (\d{4}-\d{2}-\d{2} \d{2}:\d{2})[^\n]*\n(.*?)(?=^## |\Z)", re.M | re.S)


def chrome_logins(log_text):
    """The login-check watch's latest entry that looked at a site (not a "not due" or "Mac asleep" line)."""
    entries = [(when, body.strip()) for when, body in ENTRY.findall(log_text or "")]
    if not entries:
        return "unknown: the login-check watch has no entries"
    for when, body in reversed(entries):
        first = body.splitlines()[0] if body else ""
        if body.startswith("NEEDS ALEJO"):
            return f"down: {first[:200]} (checked {when} London)"
        if body.startswith("ERROR"):  # e.g. the chrome_login URL 404s: the login state wasn't seen
            return f"unknown: {first[:200]} (checked {when} London)"
        if not re.match(r"(?i)not due|mac asleep|error", body):
            return f"ok: {first[:200]} (checked {when} London)"
    when, body = entries[-1]
    return f"unknown: no site checked yet; latest entry {when} London: {body.splitlines()[0][:160]}"


def login_watch():
    wid = CONFIG.get("login_watch")
    try:
        return chrome_logins((WATCHES / wid / "log.md").read_text())
    except (OSError, TypeError) as e:
        return f"unknown: can't read the login-check watch's log ({e})"


# ---------- copies ----------

def export_line(path, stale_hours, feeder, now=None):
    try:
        old = (now or time.time()) - os.stat(path).st_mtime
    except OSError as e:
        return f"down: {path}: {e.strerror or e}"
    if old > stale_hours * 3600:
        return f"stale: last copied {age(old)} ago by {feeder}; the Mac slept or the job stopped"
    return f"ok: copied {age(old)} ago"


def unit_states(units):
    """{unit: (result, finished as an ISO time or None)} for the agent's user services, {} when systemd can't be asked."""
    env = {**os.environ, "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"}
    out = {}
    for u in units:
        try:
            shown = subprocess.run(["systemctl", "--user", "show", f"{u}.service", "-p", "Result,ExecMainExitTimestamp,LoadState"],
                                   capture_output=True, text=True, timeout=10, env=env).stdout
        except (OSError, subprocess.SubprocessError):
            return {}
        fields = dict(line.split("=", 1) for line in shown.splitlines() if "=" in line)
        if fields.get("LoadState") == "loaded":
            out[u] = (fields.get("Result"), fields.get("ExecMainExitTimestamp") or None)
    return out


# A unit's last run counts as evidence only while it is recent: every receiver's timer runs at least hourly.
UNIT_STALE_HOURS = 3


def unit_ended(finished):
    """systemd's ExecMainExitTimestamp ("Fri 2026-12-04 12:01:49 UTC") as an aware datetime, or None."""
    try:
        _, day, clock, zone = finished.split()
        when = datetime.strptime(f"{day} {clock}", "%Y-%m-%d %H:%M:%S")
        return when.replace(tzinfo=timezone.utc) if zone == "UTC" else when.astimezone()
    except (AttributeError, ValueError):
        return None


def unit_line(state, now=None, stale_hours=UNIT_STALE_HOURS):
    """`ok` only with evidence: a run that ended, succeeded and is recent. systemd reports Result=success for a
    unit that hasn't run since boot, so no run is `unknown` and an old one is `stale`, never `ok`."""
    if state is None:
        return "unknown: no such unit, or systemd can't be asked"
    result, finished = state
    if not finished:
        return "unknown: it hasn't run since boot, so nothing shows it works"
    when = f" (last run ended {finished})"
    if result != "success":
        return f"down: its last run failed, {result}" + when
    ended = unit_ended(finished)
    old = ((now or datetime.now(timezone.utc)) - ended).total_seconds() if ended else 0
    if old > stale_hours * 3600:
        return f"stale: its last run succeeded but ended {age(old)} ago{when}; its timer may have stopped"
    return "ok: its last run succeeded" + when


def failed_units():
    env = {**os.environ, "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"}
    try:
        out = subprocess.run(["systemctl", "--user", "list-units", "--failed", "-o", "json"], capture_output=True, text=True,
                             timeout=10, env=env).stdout
        return sorted(u["unit"].removesuffix(".service") for u in json.loads(out or "[]"))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


# ---------- the snapshot ----------

def snapshot():
    """{capability name: line}. Never raises: a check that breaks becomes an `unknown` line."""
    checks = {"gh": gh, "svc": svc, "tg": tg, "mac-run": mac_run, "deputy runner": deputy_runner,
              "chrome": chrome, "chrome logins": login_watch, "render-page": render_page}
    for account in CONFIG.get("gmail_accounts") or []:
        checks[f"gog {account}"] = lambda a=account: gog(a)
    for name, path, hours, feeder in EXPORTS:
        checks[f"copy {name}"] = lambda p=path, h=hours, f=feeder: export_line(p, h, f)

    def safe(fn):
        try:
            return fn()
        except Exception as e:  # one broken check must not cost the run its snapshot
            return f"unknown: the check failed ({type(e).__name__}: {e})"

    with ThreadPoolExecutor(max_workers=len(checks)) as pool:
        futures = {name: pool.submit(safe, fn) for name, fn in checks.items()}
        out = {"checked": datetime.now(timezone.utc).isoformat(timespec="minutes")}
        try:
            out.update(routes(broker_status()))
        except (OSError, ValueError) as e:
            out["broker"] = f"down: 127.0.0.1:8790/_status doesn't answer ({e}); gh, gog, tg, svc and every route go through it"
        out.update({name: f.result() for name, f in futures.items()})
    states = unit_states([unit for _, unit in RECEIVERS])
    for name, unit in RECEIVERS:
        out[f"copy {name}"] = unit_line(states.get(unit)).replace("its last run", f"{unit}'s last run")
    failed = failed_units()
    out["agent units"] = ("unknown: systemd can't be asked" if failed is None else
                          "ok: none failed" if not failed else f"down: failed: {', '.join(failed)}")
    return out


def main():
    snap = snapshot()
    print(json.dumps(snap, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
