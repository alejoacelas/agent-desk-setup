#!/usr/bin/env python3
"""A job's leftover change is committed before the pull. A desk clone that still can't pull is
handed to the repair agent, the job goes on, and the repair is recorded in the frictions log. python3 tests/test_repair.py (no network; temp repositories; the
agent is replaced by a function)."""

import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import lib  # noqa: E402


def sh(cwd, *args):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout


def setup(tmp):
    """A bare remote, the server's desk clone and Alejo's clone, with one commit; the server clone is
    left with an uncommitted change to a tracked file, and the remote one commit ahead."""
    remote, desk, mac = tmp / "remote.git", tmp / "desk", tmp / "mac"
    sh(tmp, "git", "init", "-q", "--bare", "-b", "main", str(remote))
    for clone in (desk, mac):
        sh(tmp, "git", "clone", "-q", str(remote), str(clone))
        sh(clone, "git", "config", "user.email", "t@example.com")
        sh(clone, "git", "config", "user.name", "T")
    (mac / "item.md").write_text("---\nnext: prep\n---\nBody\n")
    sh(mac, "git", "add", "-A"), sh(mac, "git", "commit", "-qm", "item"), sh(mac, "git", "push", "-qu", "origin", "main")
    sh(desk, "git", "pull", "-q")
    (mac / "other.md").write_text("from the Mac\n")
    sh(mac, "git", "add", "-A"), sh(mac, "git", "commit", "-qm", "other"), sh(mac, "git", "push", "-q")
    (desk / "item.md").write_text("---\nnext: prep\nclosed: 2026-11-20\n---\nBody\n")
    clerk = tmp / "clerk"
    (clerk / "bin").mkdir(parents=True)
    (clerk / "bin/commit-frictions").write_text("#!/bin/sh\nexit 0\n")
    (clerk / "bin/commit-frictions").chmod(0o755)
    (clerk / "frictions.md").write_text("# Frictions\n")
    lib.DESK, lib.DATA, lib.CLERK, lib.FRICTIONS = desk, tmp / "data", clerk, clerk / "frictions.md"
    (tmp / "data").mkdir()
    lib.now_local = lambda: datetime(2026, 11, 20, 20, 0, tzinfo=timezone.utc)
    return desk


def test_leftovers_committed():
    """A change a job left uncommitted is committed and pushed, without the repair agent."""
    with tempfile.TemporaryDirectory() as t:
        desk = setup(Path(t))
        lib.run_claude, calls = agent(commit=True)
        with lib.lock("git"):
            lib._desk_sync(push=True)
        assert calls == [] and (desk / "other.md").exists()
        assert "closed: 2026-11-20" in sh(desk, "git", "show", "origin/main:item.md")
        assert "left uncommitted: item.md" in sh(desk, "git", "log", "--format=%s", "origin/main")
        assert sh(desk, "git", "status", "--porcelain") == ""


def lock_index(desk):
    """Leave a stale index.lock, which blocks git until someone removes it."""
    (Path(sh(desk, "git", "rev-parse", "--absolute-git-dir").strip()) / "index.lock").write_text("")


def agent(commit):
    """Stands in for run_claude: commits the stray file like the repair agent would, or gives up."""
    calls = []

    def run(prompt, access, cwd, name, timeout=None):
        calls.append(prompt)
        assert "repair-settings.json" in " ".join(access) and "index.lock" in prompt
        # the snapshot is outside the clone: without --add-dir any command naming it is denied
        assert access[access.index("--add-dir") + 1] in prompt
        if commit:
            (Path(sh(cwd, "git", "rev-parse", "--absolute-git-dir").strip()) / "index.lock").unlink()
            sh(cwd, "git", "commit", "-qam", "Close item (left uncommitted by the call job)")
            sh(cwd, "git", "pull", "--rebase", "-q"), sh(cwd, "git", "push", "-q")
        report = {"resolved": commit, "slug": "call-job-leaves-items-uncommitted", "did": "committed item.md" if commit else "left it",
                  "cause": "the call job", "class": "partial commits", "fix": "commit every folder", "needs_alejo": "decide"}
        return json.dumps(report), False, Path("log.json")
    return run, calls


def test_repaired():
    with tempfile.TemporaryDirectory() as t:
        desk = setup(Path(t))
        lib.run_claude, calls = agent(commit=True)
        lock_index(desk)
        lib.desk_pull()  # would raise on index.lock without the repair
        assert len(calls) == 1 and (desk / "other.md").exists()
        assert "closed: 2026-11-20" in sh(desk, "git", "show", "origin/main:item.md")
        assert sh(desk, "git", "status", "--porcelain") == ""
        log = lib.FRICTIONS.read_text()
        assert "## 2026-11-20 call-job-leaves-items-uncommitted" in log and "- status: open" in log
        assert "Repaired: committed item.md" in log and "- fix: commit every folder" in log
        snap = next((lib.DATA / "repairs").iterdir())
        assert "closed: 2026-11-20" in (snap / "files/item.md").read_text() and "+closed" in (snap / "diff.patch").read_text()
        # the same cause again adds to the open entry instead of writing a second one
        (desk / "item.md").write_text("---\nnext: prep\nclosed: 2026-11-21\n---\nBody\n")
        lock_index(desk)
        sh(Path(t) / "mac", "git", "pull", "-q")
        (Path(t) / "mac/third.md").write_text("x\n")
        sh(Path(t) / "mac", "git", "add", "-A"), sh(Path(t) / "mac", "git", "commit", "-qm", "third"), sh(Path(t) / "mac", "git", "push", "-q")
        lib.desk_pull()
        log = lib.FRICTIONS.read_text()
        assert log.count("call-job-leaves-items-uncommitted\n") == 1 and log.count("Repaired: committed item.md") == 2


def test_not_repaired():
    with tempfile.TemporaryDirectory() as t:
        desk = setup(Path(t))
        lib.run_claude, calls = agent(commit=False)
        lock_index(desk)
        for _ in range(2):  # the second failure finds the clone unchanged and doesn't run the agent again
            try:
                lib.desk_pull()
                raise AssertionError("desk_pull should fail")
            except RuntimeError as e:
                assert "unstaged changes" in str(e)  # git names the tree it can't commit, not the lock
        assert len(calls) == 1
        log = lib.FRICTIONS.read_text()
        assert "NOT repaired, its jobs stay blocked: left it Needs Alejo: decide" in log
        assert "closed: 2026-11-20" in (desk / "item.md").read_text()


def free_port():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def through_broker(desk):
    """Point the clone's remote at a broker route on a port nothing answers, as when the broker is down."""
    lib.BROKER = f"http://127.0.0.1:{free_port()}"
    sh(desk, "git", "remote", "set-url", "origin", f"{lib.BROKER}/github/alejoacelas/desk.git")


def test_broker_down_skips_repair():
    """A connection failure to the broker waits for it, then alerts once instead of running the agent."""
    with tempfile.TemporaryDirectory() as t:
        desk = setup(Path(t))
        lib.run_claude, calls = agent(commit=False)
        through_broker(desk)
        waits = []
        lib.time.sleep, lib.BROKER_WAITS = waits.append, (1, 2)
        for _ in range(2):
            try:
                lib.desk_pull()
                raise AssertionError("desk_pull should fail")
            except RuntimeError as e:
                assert "connect" in str(e).lower()
        assert calls == [] and waits == [1, 2, 1, 2]
        alerts = lib.load("alerts.json", [])
        assert len(alerts) == 1 and "broker isn't answering" in alerts[0]["text"]  # once per outage
        assert "repairs" not in {p.name for p in lib.DATA.iterdir()} and lib.FRICTIONS.read_text() == "# Frictions\n"


def test_broker_back_retries():
    """When the broker answers again during the wait, the job syncs without a repair and the outage is forgotten."""
    with tempfile.TemporaryDirectory() as t:
        desk = setup(Path(t))
        lib.run_claude, calls = agent(commit=False)
        through_broker(desk)
        lib.save("broker.json", {"alerted": True})
        answers = iter([False, True])
        lib.broker_answers = lambda: next(answers)
        lib.time.sleep = lambda s: sh(desk, "git", "remote", "set-url", "origin", str(Path(t) / "remote.git"))
        lib.BROKER_WAITS = (1, 2)
        lib.desk_pull()
        assert calls == [] and (desk / "other.md").exists() and lib.load("broker.json") == {}
        assert lib.load("alerts.json", []) == []


def fake_broker(status):
    """A broker that answers /_status with `status` (a dict the test may change) and 503 for every route, as
    when a route's credential can't be read. Returns the server; the clone's remote goes through it."""
    import http.server
    import threading

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/_status"):
                data = json.dumps(status).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_error(503, "route github is down: secret unreadable")

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_route_503_skips_repair():
    """A 503 from the broker's github route waits on /_status, then alerts once with the route's reason
    instead of running the agent."""
    with tempfile.TemporaryDirectory() as t:
        desk = setup(Path(t))
        lib.run_claude, calls = agent(commit=False)
        status = {"github": {"source": "routes.json", "state": "unreadable", "reason": "secret unreadable: item gone"}}
        server = fake_broker(status)
        try:
            lib.BROKER = f"http://127.0.0.1:{server.server_address[1]}"
            sh(desk, "git", "remote", "set-url", "origin", f"{lib.BROKER}/github/alejoacelas/desk.git")
            waits = []
            lib.time.sleep, lib.BROKER_WAITS = waits.append, (1, 2)
            for _ in range(2):
                try:
                    lib.desk_pull()
                    raise AssertionError("desk_pull should fail")
                except RuntimeError as e:
                    assert "503" in str(e)
        finally:
            server.shutdown()
        assert calls == [] and waits == [1, 2, 1, 2]
        alerts = lib.load("alerts.json", [])
        assert len(alerts) == 1, alerts  # once per outage
        assert "`github` route" in alerts[0]["text"] and "secret unreadable: item gone" in alerts[0]["text"]
        assert "repairs" not in {p.name for p in lib.DATA.iterdir()} and lib.FRICTIONS.read_text() == "# Frictions\n"


def test_route_back_retries():
    """When /_status shows the route live again during the wait, the job syncs without a repair."""
    with tempfile.TemporaryDirectory() as t:
        desk = setup(Path(t))
        lib.run_claude, calls = agent(commit=False)
        status = {"_broker": {"state": "loading", "reason": "routes are loading after a start"}}
        server = fake_broker(status)
        try:
            lib.BROKER = f"http://127.0.0.1:{server.server_address[1]}"
            sh(desk, "git", "remote", "set-url", "origin", f"{lib.BROKER}/github/alejoacelas/desk.git")
            lib.save("broker.json", {"alerted": True})

            def sleep(s):  # the route comes back: /_status shows it live and the remote works again
                status.clear()
                status["github"] = {"state": "live", "reason": None}
                sh(desk, "git", "remote", "set-url", "origin", str(Path(t) / "remote.git"))
            lib.time.sleep, lib.BROKER_WAITS = sleep, (1, 2)
            lib.desk_pull()
        finally:
            server.shutdown()
        assert calls == [] and (desk / "other.md").exists() and lib.load("broker.json") == {}
        assert lib.load("alerts.json", []) == []


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
