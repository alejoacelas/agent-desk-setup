#!/usr/bin/env python3
"""Checks broker.py without touching the real broker, 1Password or GitHub: `python3 test_broker.py`.

Runs on the Mac or the server. A fake op-agent (in a temporary HOME) and a fake gh answer secret
reads, a local HTTP server stands in for the upstreams, and the broker under test listens on a
temporary socket and a free port (AGENT_BROKER_SOCKET, AGENT_BROKER_PORT)."""
import http.client
import json
import os
import socket
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="broker-test-"))
HOME = TMP / "home"
(HOME / ".local/bin").mkdir(parents=True)
STATE = TMP / "state"  # the fakes' behaviour and call log
STATE.mkdir()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


PORT = free_port()
os.environ.update(HOME=str(HOME), AGENT_BROKER_SOCKET=str(TMP / "broker.sock"), AGENT_BROKER_PORT=str(PORT),
                  AGENT_BROKER_GATE=str(TMP / "gate.json"))
(TMP / "gate.json").write_text(json.dumps({"senders": ["deputy"], "self": ["Me@x.co"], "also": ["friend@x.co"]}))

# op-agent: `read <ref>` prints STATE/<last part of ref>, sleeping STATE/sleep-<part> seconds first;
# `item list` prints [] after sleeping STATE/sleep-list seconds, and fails while STATE/fail-list
# holds a positive count. Every call is appended to STATE/calls.
FAKE = """#!/usr/bin/env python3
import sys, time
from pathlib import Path
state = Path(%r)
with open(state / "calls", "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
if sys.argv[1] == "read":
    key = sys.argv[2].rsplit("/", 1)[-1]
    sleep = state / ("sleep-" + key)
    if sleep.exists():
        time.sleep(float(sleep.read_text()))
    sys.stdout.write((state / key).read_text())
elif sys.argv[1:3] == ["item", "list"]:
    sleep, fail = state / "sleep-list", state / "fail-list"
    if sleep.exists():
        time.sleep(float(sleep.read_text()))
    if fail.exists() and int(fail.read_text()) > 0:
        fail.write_text(str(int(fail.read_text()) - 1))
        sys.stderr.write("network is unreachable\\n")
        sys.exit(1)
    print("[]")
else:
    sys.exit(2)
""" % str(STATE)
op = HOME / ".local/bin/op-agent"
op.write_text(FAKE)
op.chmod(0o755)
gh = TMP / "gh"
gh.write_text(f"#!/bin/sh\necho \"gh $*\" >> {STATE}/calls\ncat {STATE}/gh-token\n")
gh.chmod(0o755)

sys.path.insert(0, str(Path(__file__).parent))
import broker  # noqa: E402

broker.BIN["gh"] = str(gh)
broker.HERE = TMP  # routes.json is written below


def calls(word):
    path = STATE / "calls"
    return sum(word in line for line in path.read_text().splitlines()) if path.exists() else 0


def reset():
    broker._secrets.clear()
    (STATE / "calls").unlink(missing_ok=True)


# --- check(): what the command socket refuses -------------------------------------------------
for argv in (["gh", "auth", "token"], ["gh", "alias", "set"], ["gh", "codespace", "list"],
             ["gh", "--repo", "x", "auth", "status"], ["gh", "ext", "install", "x"],
             ["gog", "login"], ["gog", "logout"], ["gog", "config", "get"],
             ["gh", "api", "--access-token=x"], ["gog", "--home", "/tmp"],
             ["gh", "gist", "create", "/etc/passwd"], ["gh", "api", "-F/etc/passwd"],
             ["gh", "api", "--field=body=@/home/alejo/x"], ["gh", "gist", "create", "/srv//agent-share/x"],
             ["gh", "gist", "create", "../x"], ["gh", "repo", "clone", "a/b"],
             ["tg", "send", "x"], ["tg", "read", "--write"], ["svc", "restart", "agent-broker"],
             ["svc", "status", "sshd"], ["svc", "state", "telegram-bot@mood", "../../../.ssh"],
             ["bash", "-c", "id"], []):
    assert broker.check(argv), f"check() let through {argv}"
for argv in (["gh", "pr", "list", "--repo", "alejoacelas/systems"], ["gh", "gist", "create", "/srv/agent-share/a.txt"],
             ["gh", "api", "-F", "body=@/srv/agent-share/b.md", "repos/x/y/issues"], ["gog", "gmail", "search", "x"],
             ["tg", "chats"], ["svc", "status", "daily-plans"], ["svc", "logs", "modbot", "50"],
             ["svc", "state", "telegram-bot@mood"]):
    assert broker.check(argv) is None, f"check() refused {argv}: {broker.check(argv)}"
print("ok  check() refuses credential commands and paths outside the share, allows the rest")

# --- gated(): only a sender's gog can send mail to other people --------------------------------
NO = "--gmail-no-send"
for argv in (["gog", "gmail", "send", "--to", "other@x.co", "--body", "b"],
             ["gog", "gmail", "send", "--to=me@x.co,other@x.co"], ["gog", "gmail", "send", "--to", "me@x.co", "--cc", "other@x.co"],
             ["gog", "gmail", "send", "--to", "me@x.co", "--bcc=other@x.co"], ["gog", "gmail", "send", "--to", "me@x.co", "--reply-all"],
             ["gog", "gmail", "send", "--to", "me@x.co", "--to", "other@x.co"], ["gog", "gmail", "send", "--thread-id", "t"],
             ["gog", "gmail", "drafts", "send", "d1", "--to", "me@x.co"], ["gog", "gmail", "search", "x"], ["gog", "drive", "ls"]):
    assert broker.gated(argv) == ["gog", NO, *argv[1:]], f"gated() left {argv} able to send"
    assert broker.gated(argv, sender=True) == argv
for argv in (["gog", "-a", "me@x.co", "gmail", "send", "--to", "ME@x.co", "--subject", "s", "--body", "b"],
             ["gog", "gmail", "send", "--to=me@x.co,friend@x.co", "--reply-to-message-id", "m"]):
    assert broker.gated(argv) == argv, f"gated() blocked mail to Alejo: {argv}"
assert broker.gated(["gh", "pr", "list"]) == ["gh", "pr", "list"]
(TMP / "gate.json").write_text("not json")
assert broker.gated(["gog", "gmail", "send", "--to", "me@x.co"])[1] == NO and broker.gate() == (set(), set())
(TMP / "gate.json").write_text(json.dumps({"senders": ["deputy"], "self": ["Me@x.co"], "also": ["friend@x.co"]}))
assert broker.check(["tg", "--write", "send", "me", "hi"], sender=True) is None and broker.check(["tg", "--write", "send", "me", "hi"])
assert broker.check(["gog", "auth", "list"], sender=True), "a sender still can't touch credentials"
print("ok  gated() adds --gmail-no-send for everyone but a sender, except mail to Alejo's addresses")

# --- secret(): timeout, no global lock, one read per reference, TTL --------------------------
(STATE / "slow").write_text("slow-value")
(STATE / "sleep-slow").write_text("5")
(STATE / "fast").write_text("fast-value")
broker.SECRET_TIMEOUT = 1
reset()
errors = []

def read_slow():
    try:
        broker.secret("op://v/i/slow")
        errors.append(None)
    except RuntimeError as e:
        errors.append(str(e))


start = time.time()
slow = threading.Thread(target=read_slow)
slow.start()
time.sleep(0.2)
assert broker.secret("op://v/i/fast") == "fast-value"
fast_took = time.time() - start
slow.join()
slow_took = time.time() - start
assert fast_took < 1, f"a hung read held up another reference for {fast_took:.1f} s"
assert errors == ["op-agent gave no answer in 1 s"], errors
assert slow_took < 2.5, f"the timeout took {slow_took:.1f} s"
print(f"ok  a hung op-agent read fails after SECRET_TIMEOUT ({slow_took:.1f} s) and doesn't block other references")

(STATE / "sleep-slow").write_text("0.5")
broker.SECRET_TIMEOUT = 30
reset()
threads = [threading.Thread(target=broker.secret, args=("op://v/i/slow",)) for _ in range(5)]
[t.start() for t in threads]
[t.join() for t in threads]
assert calls("read op://v/i/slow") == 1, f"5 concurrent requests made {calls('read op://v/i/slow')} reads"
assert broker.secret("op://v/i/slow") == "slow-value" and calls("read op://v/i/slow") == 1
broker._secrets["op://v/i/slow"] = ("slow-value", time.time() - broker.SECRET_TTL - 1)
broker.secret("op://v/i/slow")
assert calls("read op://v/i/slow") == 2
print("ok  concurrent reads of one reference run op-agent once; cached for SECRET_TTL, then read again")

# --- startup, allow, 401 re-read, through a real broker on a temp socket and port ---------------
VALID = {"bot": "Bearer bot-1", "gh": "Basic " + __import__("base64").b64encode(b"x-access-token:gh-1").decode()}


class Upstream(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        auth = self.headers.get("Authorization")
        ok = auth in VALID.values()
        body = json.dumps({"path": self.path, "ok": ok}).encode()
        self.send_response(200 if ok else 401)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


up = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
threading.Thread(target=up.serve_forever, daemon=True).start()
UP = f"http://127.0.0.1:{up.server_address[1]}"
(TMP / "routes.json").write_text(json.dumps({
    "slack": {"upstream": UP + "/api", "headers": {"Authorization": "Bearer {op://v/i/bot}"},
              "allow": ["auth.test", "conversations.history"]},
    "github": {"upstream": UP, "header": "Authorization", "secret": "gh", "basic": True},
}))
(STATE / "bot").write_text("bot-1")
(STATE / "gh-token").write_text("gh-1\n")
(STATE / "sleep-list").write_text("2")  # the vault listing is slow, as on the server
(STATE / "fail-list").write_text("1")  # and fails once, as right after a reboot
broker.RETRY = 1
reset()


def get(path):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
    c.request("GET", path, headers={"Host": f"127.0.0.1:{PORT}"})
    r = c.getresponse()
    return r.status, r.read().decode()


started = time.time()
threading.Thread(target=broker.main, daemon=True).start()
for _ in range(50):
    if Path(os.environ["AGENT_BROKER_SOCKET"]).exists():
        try:
            get("/_status")
            break
        except OSError:
            pass
    time.sleep(0.05)
up_after = time.time() - started
assert up_after < 1, f"the broker took {up_after:.1f} s to listen"
with socket.socket(socket.AF_UNIX) as s:
    s.connect(os.environ["AGENT_BROKER_SOCKET"])
    s.sendall(b'{"argv": ["gh", "auth", "token"]}\n')
    reply = json.loads(s.makefile().readline())
assert reply["code"] == 2 and "not available" in reply["stderr"], reply
status, text = get("/slack/auth.test")
assert status == 503 and "routes loading" in text, (status, text)
print(f"ok  socket and proxy answer {up_after:.2f} s after start; proxy says 'routes loading' until routes load")

assert broker.LOADED.wait(10)
status, text = get("/_status")
assert json.loads(text)["_vault"]["state"] == "unreadable", text
for _ in range(100):  # the failed vault listing is retried after RETRY, not REFRESH
    if "_vault" not in json.loads(get("/_status")[1]):
        break
    time.sleep(0.1)
assert "_vault" not in json.loads(get("/_status")[1]), "the failed first load was not retried"
assert calls("item list") == 2
print("ok  a first load whose vault listing failed is retried after RETRY seconds")

for path, want in (("/slack/auth.test", 200), ("/slack/auth.test?x=1", 200), ("/slack/conversations.history", 200),
                   ("/slack/auth.test/../chat.delete", 403), ("/slack/auth.test/chat.delete", 403),
                   ("/slack/chat.delete", 403), ("/slack/", 403), ("/slack/auth.test%2F..%2Fchat.delete", 403)):
    status, text = get(path)
    assert status == want, f"{path}: {status} {text[:200]}"
print("ok  allow forwards only paths equal to an allowed method")

status, text = get("/github/alejoacelas/systems.git/info/refs")
assert status == 200 and json.loads(text)["ok"], (status, text)
assert calls("gh auth token") == 1
print("ok  the github route reads its token with `gh auth token`")

# Rotation: the old token now gets 401. A secret read under MIN_REREAD ago is not read again.
VALID.update(bot="Bearer bot-2", gh="Basic " + __import__("base64").b64encode(b"x-access-token:gh-2").decode())
(STATE / "bot").write_text("bot-2")
(STATE / "gh-token").write_text("gh-2\n")
reads = calls("read op://v/i/bot")
assert get("/slack/auth.test")[0] == 401 and calls("read op://v/i/bot") == reads
broker.MIN_REREAD = 0
assert get("/slack/auth.test")[0] == 200 and calls("read op://v/i/bot") == reads + 1
assert get("/slack/auth.test")[0] == 200 and calls("read op://v/i/bot") == reads + 1
assert get("/github/x.git/info/refs")[0] == 200 and calls("gh auth token") == 2
print("ok  a 401 re-reads the route's secrets (at most once per MIN_REREAD) and resends with the new ones")

print("all broker tests passed")
