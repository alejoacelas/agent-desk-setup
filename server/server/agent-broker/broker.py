"""Credential broker: lets the `agent` user act with Alejo's credentials without reading them.

Runs as alejo. Two front doors:

1. A Unix socket (/srv/agent-broker/broker.sock, group agent) that runs `gh`, `gog` and `tg` for
   the agent. Commands that print or change credentials are refused, commands run from an empty
   folder, and file paths must be inside /srv/agent-share, so the agent can't make them read or
   write Alejo's files. `tg` (~/work/telegram-cli) runs only its read commands. `svc` shows the
   status and logs of the services agents maintain that run as alejo (SERVICES), restarts them,
   and reads their state folders (STATE); see svc_argv. Only a caller whose Unix user is one of
   the send gate's `senders` (the deputy) may send mail to other people or write to Telegram;
   everyone else's `gog` runs with --gmail-no-send unless the mail goes only to Alejo.
2. An HTTP proxy on 127.0.0.1:8790 that forwards /<route>/... to an upstream and adds that route's
   headers, so tools such as git can push to GitHub without holding a token. Routes come from two
   places, re-read every REFRESH seconds:
   - Vault items: every item in the server-agents vault that has an `upstream` field is a route
     named after the item's title (`vercel`), adding header `header` (default "Authorization:
     Bearer") with the `credential` field, forwarding only `allow` (comma-separated API methods)
     if set, and probed with GET `probe` (a path under the upstream) if set. Only Alejo writes the
     vault, so an agent can't point a secret at a host of its choosing.
   - routes.json, for routes a vault item can't express (the github route's `gh auth token`, Slack
     sessions with several headers). A header value may embed 1Password references as
     {op://vault/item/field}, re-read after SECRET_TTL seconds. A routes.json route wins over a
     vault item of the same name.
   A route whose secret can't be read, or whose item is malformed, is skipped: it answers 503 with
   the reason and the other routes keep working. GET /_status lists every route as live, readable
   (secret read, no probe), unreadable or rejected (the probe got 401 or 403), never its secret.
   A route with `allow` forwards only request paths (before "?") equal to one of its entries.
   When an upstream answers 401, the route's secrets are read again and the request is sent once
   more if they changed, so a rotated token works before SECRET_TTL runs out.

Both front doors open at start; routes load in the background (the vault listing and probes take
about a minute), and until the first load ends the proxy answers 503 "routes loading". A start-up
load that hit unreadable sources (the network is often down right after a reboot) is retried every
RETRY seconds, up to RETRIES times, before falling back to every REFRESH seconds.
"""

import json
import os
import re
import time
import pwd
import shutil
import socket
import socketserver
import stat
import struct
import subprocess
import tempfile
import threading
import urllib.error
import urllib.request
from base64 import b64encode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOME = Path.home()
# Overridable only so test_broker.py can run a broker beside the real one.
SOCKET = Path(os.environ.get("AGENT_BROKER_SOCKET", "/srv/agent-broker/broker.sock"))
PORT = int(os.environ.get("AGENT_BROKER_PORT", "8790"))
SHARE = Path("/srv/agent-share")
EMPTY = Path("/srv/agent-broker/empty")  # owned by alejo, not writable by agent
HERE = Path(__file__).parent
BIN = {"gh": "/usr/bin/gh", "gog": str(HOME / ".local/bin/gog"), "tg": str(HOME / ".local/bin/tg")}
# First words that print, export or change credentials, run arbitrary code, or add account keys.
REFUSED = {
    "gh": {"auth", "extension", "ext", "alias", "config", "ssh-key", "gpg-key", "codespace", "cs"},
    "gog": {"auth", "config", "login", "logout"},
    "tg": set(),
}
# tg's commands that never change the Telegram account; see telegram-cli's src/tg/cli.py READ.
TG_READ = {"me", "chats", "read", "search", "joined"}
REFUSED_FLAGS = {"--access-token", "--home"}
# Who may send, and the addresses anyone may mail: the send gate's file (server/send-gate), which
# only root writes. Overridable only for test_broker.py.
GATE = Path(os.environ.get("AGENT_BROKER_GATE", "/etc/claude-code/gate.json"))
# alejo's user units that agents maintain (docs/setup.md#services). Restarting the broker from
# inside its own call would cut the call off, so it is status and logs only.
SERVICES = {"telegram-bot@mood", "telegram-bot@plan", "telegram-bot@telos", "daily-plans", "search",
            "modbot", "reader-telemetry", "book-requests", "day-timeline", "agent-broker"}
NO_RESTART = {"agent-broker"}
# State folders agents may read, by the unit name's part before "@".
STATE = {"telegram-bot": HOME / ".local/state/telegram-bots"}
SVC_USAGE = ("usage: svc status|restart|logs <unit> [lines], or svc state <unit> [path]; units: "
             + ", ".join(sorted(SERVICES)))


def path_values(value: str):
    """Every part of an argument gh or gog could take as a file path, longest first: the whole
    word, what follows a one-letter flag (-F/path), and what follows each "=" or "@"
    (--field=body=@/path). Each is a suffix of value."""
    out = [value]
    if re.match(r"-[A-Za-z].", value):
        out.append(value[2:])
    out += [value[i + 1:] for i, c in enumerate(value) if c in "=@"]
    return [v.lstrip("@") for v in out]


def outside_share(value: str) -> bool:
    """True if any part of value names a file outside the share, or one inside it written any
    way but /srv/agent-share/<path>, which is the only form stage() copies.
    Words such as owner/repo stay relative to EMPTY, which nobody can write to."""
    for v in path_values(value):
        if v.startswith(("/", "~", "./", "../")) or v == ".." or "/../" in v or v.endswith("/.."):
            p = Path(os.path.expanduser(v))
            real = (p if p.is_absolute() else EMPTY / p).resolve()
            if real != SHARE and SHARE not in real.parents:
                return True
            if os.path.normpath(v) != (v.rstrip("/") or "/") or not (v + "/").startswith(f"{SHARE}/"):
                return True
    return False


def svc_argv(argv):
    """The command `svc ...` runs, as a list, or an error string. Only fixed systemctl and journalctl
    calls on SERVICES; `state` returns ("state", path) for a file or folder inside STATE."""
    if len(argv) < 3 or argv[1] not in {"status", "restart", "logs", "state"} or argv[2] not in SERVICES:
        return SVC_USAGE
    verb, unit, rest = argv[1], argv[2], argv[3:]
    if verb == "status" and not rest:
        return ["systemctl", "--user", "status", "--no-pager", "--lines=20", f"{unit}.service"]
    if verb == "restart" and not rest:
        if unit in NO_RESTART:
            return f"{unit} can't be restarted through itself; Alejo restarts it"
        return ["systemctl", "--user", "restart", f"{unit}.service"]
    if verb == "logs" and len(rest) <= 1 and all(r.isdigit() for r in rest):
        return ["journalctl", "--user", "-u", f"{unit}.service", "--no-pager", "-n", rest[0] if rest else "200"]
    if verb == "state" and len(rest) <= 1:
        base = STATE.get(unit.split("@")[0])
        if not base:
            return f"{unit} has no state folder agents can read"
        path = (base / (rest[0] if rest else ".")).resolve()
        if path != base.resolve() and base.resolve() not in path.parents:
            return f"svc state reads only inside {base}"
        return ("state", path)
    return SVC_USAGE


def svc_state(path: Path):
    if path.is_dir():
        return "".join(f"{p.name}{'/' if p.is_dir() else ''}\n" for p in sorted(path.iterdir()))
    return path.read_text(errors="replace")


def gate():
    """(senders, addresses anyone may mail). An unreadable gate file means nobody sends."""
    try:
        config = json.loads(GATE.read_text())
        return set(config["senders"]), {a.lower() for a in config["self"] + config.get("also", [])}
    except Exception:
        return set(), set()


def flag_values(argv, name):
    """Every value given to a flag, as `--to a,b`, `--to=a,b` or repeated; split on commas."""
    values = []
    for i, a in enumerate(argv):
        if a == name and i + 1 < len(argv):
            values += argv[i + 1].split(",")
        elif a.startswith(name + "="):
            values += a.split("=", 1)[1].split(",")
    return [v.strip().lower() for v in values if v.strip()]


def mail_only_to(argv, allowed):
    """True if argv is `gog gmail send` whose every recipient is in allowed."""
    if "send" not in argv or not {"gmail", "mail", "email"} & set(argv) or {"drafts", "draft"} & set(argv):
        return False
    if any(a.split("=", 1)[0] == "--reply-all" for a in argv):
        return False
    to = flag_values(argv, "--to")
    return bool(to) and all(a in allowed for a in to + flag_values(argv, "--cc") + flag_values(argv, "--bcc"))


def gated(argv, sender=False):
    """argv as it will run: a `gog` call from anyone but a sender gets --gmail-no-send, which makes
    gog refuse to send, unless it is mail to Alejo's own addresses."""
    if sender or not argv or argv[0] != "gog" or mail_only_to(argv, gate()[1]):
        return argv
    return [argv[0], "--gmail-no-send", *argv[1:]]


def check(argv, sender=False):
    if argv and argv[0] == "svc":
        cmd = svc_argv(argv)
        return cmd if isinstance(cmd, str) else None
    if not argv or argv[0] not in BIN:
        return "only gh, gog, tg and svc are available through the broker"
    if argv[0] == "tg" and not sender:
        words = [a for a in argv[1:] if not a.startswith("-")]
        if any(a.startswith("--w") or a.startswith("-w") for a in argv[1:]):
            return "tg write commands are not available to agents"
        if words and words[0] not in TG_READ:
            return f"only tg's read commands are available to agents: {', '.join(sorted(TG_READ))}"
    if argv[0] == "gh" and [a for a in argv[1:] if not a.startswith("-")][:2] == ["repo", "clone"]:
        return ("`gh repo clone` runs in the broker's empty folder; use `git clone "
                "https://github.com/<owner>/<repo>`, which goes through the github route")
    # Any bare word counts, so a flag value placed before the subcommand can't hide it.
    refused = [a for a in argv[1:] if a in REFUSED[argv[0]]]
    if refused:
        return f"`{argv[0]} {refused[0]}` is not available to agents"
    for a in argv[1:]:
        if a.split("=", 1)[0] in REFUSED_FLAGS:
            return f"{a.split('=', 1)[0]} is not available to agents"
        if outside_share(a):
            return f"file paths must be inside {SHARE}: {a}"
    return None


def share_parts(value: str):
    """The share path that value, or one of its parts (path_values), names (always a suffix of
    value), and its components below the share; None if it names none."""
    for v in path_values(value):
        if v.startswith(str(SHARE)):
            rel = os.path.relpath(os.path.normpath(v), SHARE)
            if rel == "." or not rel.startswith(".."):
                return v, [] if rel == "." else rel.split("/")
    return None


def open_share_dir(parts, create=False):
    """A descriptor for SHARE/parts, opened one component at a time without following symlinks."""
    fd = os.open(SHARE, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts:
            if create:
                try:
                    os.mkdir(part, 0o2770, dir_fd=fd)
                except FileExistsError:
                    pass
            fd, old = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd), fd
            os.close(old)
    except BaseException:
        os.close(fd)
        raise
    return fd


def copy_in(dir_fd, name, dest: Path):
    """Copy dir_fd/name (a file or folder; symlinks and other kinds are skipped) to dest."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    except FileNotFoundError:
        return
    except OSError:  # a symlink (ELOOP) or something we can't open
        return
    try:
        st = os.fstat(fd)
        if stat.S_ISREG(st.st_mode):
            with open(fd, "rb", closefd=False) as src, open(dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
        elif stat.S_ISDIR(st.st_mode):
            dest.mkdir(exist_ok=True)
            for entry in os.listdir(fd):
                copy_in(fd, entry, dest / entry)
    finally:
        os.close(fd)


def copy_back(staged: Path, parts, before):
    """Write files under staged that are new or changed since staging back to SHARE/parts."""
    paths = [staged] if staged.is_file() else sorted(p for p in staged.rglob("*") if p.is_file()) if staged.is_dir() else []
    for p in paths:
        st = p.stat()
        if before.get(p) == (st.st_size, st.st_mtime_ns):
            continue
        rel = parts + list(p.relative_to(staged).parts) if p != staged else parts
        dir_fd = open_share_dir(rel[:-1], create=True)
        try:
            fd = os.open(rel[-1], os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o660, dir_fd=dir_fd)
            with open(fd, "wb") as dst, open(p, "rb") as src:
                shutil.copyfileobj(src, dst)
        finally:
            os.close(dir_fd)


def stage(argv, tmp: Path):
    """Point share paths in argv at copies in tmp, a folder only alejo can open. check() resolves
    symlinks, but agent could swap a checked path for a symlink to Alejo's files before gh or gog
    opens it; the copies can't be swapped. Returns the new argv and what to copy back."""
    out, staged = [], []
    for i, a in enumerate(argv):
        found = share_parts(a) if i else None
        if not found:
            out.append(a)
            continue
        v, parts = found
        dest = tmp / str(i) / "share"
        dest.mkdir(parents=True)
        if parts:
            dest = dest.joinpath(*parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                dir_fd = open_share_dir(parts[:-1])
            except FileNotFoundError:  # an output path in a folder the command will create
                dir_fd = None
            if dir_fd is not None:
                try:
                    copy_in(dir_fd, parts[-1], dest)
                finally:
                    os.close(dir_fd)
        else:
            dir_fd = open_share_dir([])
            try:
                for entry in os.listdir(dir_fd):
                    copy_in(dir_fd, entry, dest / entry)
            finally:
                os.close(dir_fd)
        files = [dest] if dest.is_file() else dest.rglob("*") if dest.is_dir() else []
        before = {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in files if p.is_file()}
        staged.append((dest, parts, before, v))
        out.append(a[: len(a) - len(v)] + str(dest))
    return out, staged


class Commands(socketserver.StreamRequestHandler):
    def caller(self):
        """The Unix user on the other end of the socket, which the kernel reports. None where
        SO_PEERCRED doesn't exist (macOS, where only the tests run), so nobody counts as a sender."""
        if not hasattr(socket, "SO_PEERCRED"):
            return None
        _, uid, _ = struct.unpack("3i", self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        return pwd.getpwuid(uid).pw_name

    def handle(self):
        try:
            req = json.loads(self.rfile.readline())
            argv = [str(a) for a in req.get("argv", [])]
            sender = self.caller() in gate()[0]
            problem = check(argv, sender)
            if problem:
                reply = {"code": 2, "stdout": "", "stderr": f"agent-broker: {problem}\n"}
            elif argv[0] == "svc":
                cmd = svc_argv(argv)
                if isinstance(cmd, tuple):
                    reply = {"code": 0, "stdout": svc_state(cmd[1]), "stderr": ""}
                else:
                    env = {k: v for k, v in os.environ.items() if k in {"XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"}}
                    out = subprocess.run(cmd, cwd=EMPTY, env={"PATH": "/usr/bin:/bin", "HOME": str(HOME),
                                         "LANG": "C.UTF-8", "SYSTEMD_PAGER": "", **env},
                                         capture_output=True, text=True, timeout=120)
                    reply = {"code": out.returncode, "stdout": out.stdout, "stderr": out.stderr}
            else:
                env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(HOME), "LANG": "C.UTF-8",
                       "GIT_CEILING_DIRECTORIES": str(EMPTY.parent), "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1"}
                with tempfile.TemporaryDirectory(prefix="agent-broker-") as tmp:
                    staged_argv, staged = stage(gated(argv, sender), Path(tmp))
                    out = subprocess.run([BIN[argv[0]], *staged_argv[1:]], input=req.get("stdin", ""), cwd=EMPTY,
                                         env=env, capture_output=True, text=True, timeout=600)
                    for dest, parts, before, _ in staged:
                        copy_back(dest, parts, before)
                    stdout, stderr = out.stdout, out.stderr
                    for dest, _, _, v in staged:  # show the agent its own paths
                        stdout, stderr = stdout.replace(str(dest), v), stderr.replace(str(dest), v)
                reply = {"code": out.returncode, "stdout": stdout, "stderr": stderr}
        except Exception as e:  # report, don't crash the broker
            reply = {"code": 1, "stdout": "", "stderr": f"agent-broker: {e}\n"}
        self.wfile.write((json.dumps(reply) + "\n").encode())


class UnixServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


SECRET_TTL = 3600  # a rotated secret is picked up sooner through the 401 re-read (forget)
SECRET_TIMEOUT = 30
MIN_REREAD = 60  # a 401 re-reads a secret at most once a minute, so an agent can't make it spin
OP_REF = re.compile(r"\{(op://[^{}]+)\}")
_secrets = {}  # reference -> (value, read at)
_secrets_lock = threading.Lock()  # guards _secrets and _ref_locks, never held across a read
_ref_locks = {}  # reference -> lock held while that reference is read, so it is read once


def secret(ref):
    """The value of a 1Password reference or "gh", cached for SECRET_TTL seconds. A read that
    takes longer than SECRET_TIMEOUT seconds fails, and holds up only requests for that reference."""
    with _secrets_lock:
        lock = _ref_locks.setdefault(ref, threading.Lock())
    with lock:
        with _secrets_lock:
            value, at = _secrets.get(ref, (None, 0))
        if value is not None and time.time() - at <= SECRET_TTL:
            return value
        cmd = [BIN["gh"], "auth", "token"] if ref == "gh" else [str(HOME / ".local/bin/op-agent"), "read", ref]
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=SECRET_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"{cmd[0].rsplit('/', 1)[-1]} gave no answer in {SECRET_TIMEOUT} s") from None
        if out.returncode:
            raise RuntimeError((out.stderr.strip().splitlines() or [f"{cmd[0]} failed"])[-1][:200])
        value = out.stdout.strip()
        with _secrets_lock:
            _secrets[ref] = (value, time.time())
        return value


def route_refs(route):
    """The secret references a routes.json route's headers are built from."""
    if "secret" in route:
        return [route["secret"]]
    return [ref for v in route.get("headers", {}).values() for ref in OP_REF.findall(v)]


def forget(refs, before):
    """Drop cached values of refs read before `before` (and at least MIN_REREAD seconds ago), so the
    next secret() reads them again. Returns whether any was dropped."""
    dropped = False
    with _secrets_lock:
        for ref in refs:
            at = _secrets.get(ref, (None, None))[1]
            if at is not None and at <= before and time.time() - at >= MIN_REREAD:
                del _secrets[ref]
                dropped = True
    return dropped


def route_headers(route):
    """The headers a route adds, with secrets filled in."""
    if "values" in route:  # a vault item's route: the credential is already in hand
        return dict(route["values"])
    if "secret" in route:  # the original single-header form, used by the github route
        value = secret(route["secret"])
        if route.get("basic"):
            value = "Basic " + b64encode(f"x-access-token:{value}".encode()).decode()
        return {route["header"]: route.get("prefix", "") + value}
    return {k: OP_REF.sub(lambda m: secret(m.group(1)), v) for k, v in route["headers"].items()}


class SecretError(Exception):
    pass


def secret_headers(route):
    """route_headers, with any failure to read a secret raised as SecretError."""
    try:
        return route_headers(route)
    except Exception as e:
        raise SecretError(str(getattr(e, "stderr", "") or e)) from None


OP = str(HOME / ".local/bin/op-agent")
VAULT = "server-agents"
REFRESH = 300
ROUTE_NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_items = {}  # item id -> (updated_at, (name, route) or None, problem or None, title)


def op_json(*args):
    out = subprocess.run([OP, *args, "--format", "json"], capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise RuntimeError((out.stderr.strip().splitlines() or ["op-agent failed"])[-1][:200])
    return json.loads(out.stdout)


def item_route(item):
    """The route a vault item describes, or None if it isn't a route item (no upstream field)."""
    fields = {f.get("label"): f.get("value") for f in item.get("fields", []) if f.get("label")}
    if not fields.get("upstream"):
        return None
    name = item.get("title", "")
    if not ROUTE_NAME.match(name):
        raise ValueError(f"item title {name!r} isn't a route name (lowercase letters, digits, dashes)")
    if not fields["upstream"].startswith("https://"):
        raise ValueError("upstream must start with https://")
    if not fields.get("credential"):
        raise ValueError("no credential field, or it is empty")
    header, _, prefix = (fields.get("header") or "Authorization: Bearer").partition(":")
    route = {"upstream": fields["upstream"], "source": "vault",
             "values": {header.strip(): (prefix.strip() + " " if prefix.strip() else "") + fields["credential"]}}
    if fields.get("allow"):
        route["allow"] = [a for a in re.split(r"[,\s]+", fields["allow"]) if a]
    if fields.get("probe"):
        route["probe"] = fields["probe"]
    return name, route


def vault_routes():
    """Routes from vault items, re-fetching only items that changed since the last listing."""
    seen = set()
    for entry in op_json("item", "list", "--vault", VAULT):
        iid, updated = entry["id"], entry.get("updated_at")
        seen.add(iid)
        if iid not in _items or _items[iid][0] != updated:
            try:
                found, problem = item_route(op_json("item", "get", iid, "--vault", VAULT)), None
            except Exception as e:
                found, problem = None, str(e)
            _items[iid] = (updated, found, problem, entry.get("title", iid))
    for iid in set(_items) - seen:
        del _items[iid]
    return cached_vault_routes()


def cached_vault_routes():
    """The vault routes as last listed, so a failed listing doesn't drop working routes."""
    routes = {}
    for iid, (_, found, problem, title) in _items.items():
        if problem:
            routes[title if ROUTE_NAME.match(title) else f"item {iid}"] = {"source": "vault", "error": problem}
        elif found:
            routes[found[0]] = found[1]
    return routes


def file_routes():
    routes = json.loads((HERE / "routes.json").read_text())
    for r in routes.values():
        r["source"] = "routes.json"
        try:
            route_headers(r)
        except Exception as e:
            r["error"] = f"secret unreadable: {getattr(e, 'stderr', '') or e}".strip()[:200]
    return routes


def probe(route):
    """live, readable or rejected, from one GET of the route's probe path."""
    if "probe" not in route:
        return "readable", None
    req = urllib.request.Request(route["upstream"].rstrip("/") + "/" + route["probe"].lstrip("/"))
    for k, v in route_headers(route).items():
        req.add_header(k, v)
    try:
        resp = OPENER.open(req, timeout=20)
        body = resp.read(65536)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return "rejected", f"probe answered {e.code}"
        return "readable", f"probe answered {e.code}"
    except Exception as e:
        return "readable", f"probe failed: {e}"[:200]
    try:  # Slack answers 200 with {"ok": false, "error": "invalid_auth"}
        data = json.loads(body)
        if isinstance(data, dict) and data.get("ok") is False:
            return "rejected", f"probe answered ok=false: {data.get('error')}"
    except ValueError:
        pass
    return "live", None


def load_routes():
    """All routes, each marked with its state in STATUS. Never raises: a bad source becomes a 503
    route or a STATUS line."""
    global STATUS
    routes, status = {}, {}
    try:
        routes.update(vault_routes())
    except Exception as e:
        status["_vault"] = {"state": "unreadable", "reason": f"listing {VAULT} failed, kept the last list: {e}"[:200]}
        routes.update(cached_vault_routes())
    try:
        routes.update(file_routes())
    except Exception as e:  # keep the file's routes as last read, as for the vault
        status["_routes.json"] = {"state": "unreadable", "reason": f"routes.json, kept the last version: {e}"[:200]}
        routes.update({n: r for n, r in ROUTES.items() if r.get("source") == "routes.json"})
    for name, r in routes.items():
        if "error" in r:
            state, reason = "unreadable", r["error"]
        else:
            try:
                state, reason = probe(r)
            except Exception as e:
                state, reason = "unreadable", f"secret unreadable: {e}"[:200]
                r["error"] = reason
        status[name] = {"source": r["source"], "upstream": r.get("upstream"), "state": state,
                        "reason": reason, "checked": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    STATUS = status
    return routes


RETRY, RETRIES = 30, 10


def refresh_forever():
    global ROUTES
    retries = RETRIES
    while True:
        ROUTES = load_routes()  # swapped whole, so a request never sees a half-built table
        LOADED.set()
        unreadable = any(s.get("state") == "unreadable" for s in STATUS.values())
        if unreadable and retries:
            retries -= 1
            time.sleep(RETRY)
        else:
            retries = 0  # fast retries are for start-up only; later failures wait for REFRESH
            time.sleep(REFRESH)


ROUTES = {}
LOADED = threading.Event()
STATUS = {"_broker": {"state": "loading", "reason": "routes are loading after a start"}}
HOP = {"host", "connection", "keep-alive", "proxy-authorization", "te", "trailers", "transfer-encoding", "upgrade", "content-length"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None  # pass redirects to the client instead of sending the secret elsewhere


OPENER = urllib.request.build_opener(NoRedirect)


class Proxy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def forward(self):
        # A web page that rebinds its own domain to 127.0.0.1 would arrive under its own name.
        if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
            self.send_error(403, "unknown host")
            return
        if self.path.split("?", 1)[0] in ("/_status", "/_status/") and self.command == "GET":
            data = json.dumps(STATUS, indent=1, sort_keys=True).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if not LOADED.is_set():
            self.send_error(503, "routes loading: the broker started less than a minute ago; retry shortly")
            return
        name, _, rest = self.path.lstrip("/").partition("/")
        route = ROUTES.get(name)
        if not route:
            self.send_error(404, "unknown route")
            return
        if "error" in route:
            self.send_error(503, f"route {name} is down: {route['error']}"[:300])
            return
        # The whole path must be an allowed method, so auth.test/../chat.delete doesn't pass.
        if "allow" in route and rest.split("?", 1)[0] not in route["allow"]:
            self.send_error(403, "method not allowed on this route")
            return
        body = self.read_body() if self.command in ("POST", "PUT", "PATCH") else None
        started = time.time()
        try:
            added = secret_headers(route)
            resp = self.send_upstream(route, rest, body, added)
            # 401: the secret may have been rotated within SECRET_TTL. A 401 means the upstream
            # did nothing, so sending the request again with the new secret is safe.
            if resp.getcode() == 401 and forget(route_refs(route), started):
                fresh = secret_headers(route)
                if fresh != added:
                    resp.close()
                    resp = self.send_upstream(route, rest, body, fresh)
        except SecretError as e:
            self.send_error(503, f"route {name}: secret unreadable: {e}"[:300])
            return
        except Exception as e:  # DNS failure, timeout, reset: answer instead of dropping the connection
            self.send_error(502, f"route {name}: upstream unreachable: {e}"[:300])
            return
        data = resp.read()
        self.send_response(resp.status if hasattr(resp, "status") else resp.code)
        for k, v in resp.headers.items():
            if k.lower() not in HOP:
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def send_upstream(self, route, rest, body, added):
        req = urllib.request.Request(route["upstream"].rstrip("/") + "/" + rest, data=body, method=self.command)
        for k, v in self.headers.items():
            if k.lower() not in HOP and k.lower() not in {h.lower() for h in added}:
                req.add_header(k, v)
        for k, v in added.items():
            req.add_header(k, v)
        try:
            return OPENER.open(req, timeout=600)
        except urllib.error.HTTPError as e:
            return e

    def read_body(self):
        if "chunked" in self.headers.get("Transfer-Encoding", "").lower():  # git sends large pushes chunked
            parts = []
            while True:
                size = int(self.rfile.readline().split(b";")[0].strip() or b"0", 16)
                if not size:
                    while self.rfile.readline().strip():
                        pass
                    return b"".join(parts)
                parts.append(self.rfile.read(size))
                self.rfile.readline()
        return self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = forward


def main():
    # Both front doors open before the routes load, so gh, gog, tg and svc work at once.
    SOCKET.unlink(missing_ok=True)
    commands = UnixServer(str(SOCKET), Commands)
    os.chmod(SOCKET, 0o660)  # the folder is setgid agent, so the socket is group agent
    threading.Thread(target=commands.serve_forever, daemon=True).start()
    proxy = ThreadingHTTPServer(("127.0.0.1", PORT), Proxy)
    threading.Thread(target=refresh_forever, daemon=True).start()
    proxy.serve_forever()


if __name__ == "__main__":
    main()
