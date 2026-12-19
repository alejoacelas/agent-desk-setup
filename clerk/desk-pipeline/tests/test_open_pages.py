#!/usr/bin/env python3
"""/o runs item HTML pages and saves their answers: python3 tests/test_open_pages.py (no network, temp clones)."""

import json
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import open as o  # noqa: E402

PAGE = """<!doctype html><html><head><script>window.a = 1</script>
<script src="https://cdn.example/x.js"></script><script nonce="old" type="module">1</script></head><body></body></html>"""


@contextmanager
def no_lock(name, wait=0):
    yield


def main():
    tmp = Path(tempfile.mkdtemp())
    sh = lambda *a, cwd=None: subprocess.run(a, cwd=cwd, check=True, capture_output=True)
    sh("git", "init", "-q", "--bare", "-b", "main", str(tmp / "remote.git"))
    best = tmp / "best"
    sh("git", "clone", "-q", str(tmp / "remote.git"), str(best / "systems/desk"))
    desk = best / "systems/desk"
    item = desk / "generated/2026-11/2026-11-09-review"
    item.mkdir(parents=True)
    (item / "page.html").write_text(PAGE)
    (desk / "generated/2026-11/loose.html").write_text(PAGE)
    for k, v in (("user.name", "t"), ("user.email", "t@t")):
        sh("git", "config", k, v, cwd=desk)
    sh("git", "add", "-A", cwd=desk)
    sh("git", "commit", "-q", "-m", "init", cwd=desk)
    sh("git", "push", "-q", "-u", "origin", "main", cwd=desk)
    o.BEST, o.lock, o.PAGE_EVENTS = best, no_lock, tmp / "events"

    srv = ThreadingHTTPServer(("127.0.0.1", 0), o.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}/o?p="

    def req(path, body=None, login=o.EDITOR_LOGIN):
        r = urllib.request.Request(base + path, data=body, headers={"Tailscale-User-Login": login,
                                   "Content-Type": "application/json", "Sec-Fetch-Site": "same-origin"})
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, resp.headers, resp.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode()

    rel = "systems/desk/generated/2026-11/2026-11-09-review/page.html"
    status, headers, text = req(rel + "&run=1")
    assert status == 200, status
    nonce = headers["Content-Security-Policy"].split("'nonce-")[1].split("'")[0]
    assert "connect-src 'self'" in headers["Content-Security-Policy"]
    assert f'<script nonce="{nonce}">window.a' in text
    assert '<script src="https://cdn.example/x.js">' in text, "external scripts get no nonce"
    assert f'<script nonce="{nonce}" type="module">' in text and 'nonce="old"' not in text
    assert req("systems/desk/generated/2026-11/loose.html&run=1")[0] == 404, "pages must sit in an item folder"
    assert "Open page" in req(rel)[2]
    old = "desk/generated/2026-11/2026-11-09-review/page.html"  # a link sent before the move to systems/desk
    assert req(old + "&run=1")[0] == 200 and "Open page" in req(old)[2]

    assert req(rel + "&answers=1", b'{"a": 1}', login="someone@else")[0] == 403
    assert req(rel + "&answers=1", b"not json")[0] == 400
    assert req(rel + "&answers=1", b"x" * (o.MAX_ANSWERS + 1))[0] == 413
    status, _, out = req(rel + "&answers=1", json.dumps({"1": {"pick": "b"}}).encode())
    out = json.loads(out)
    assert status == 200 and out["committed"] and out["pushed"], out
    assert json.loads((item / "answers.json").read_text()) == {"1": {"pick": "b"}}
    log = subprocess.run(["git", "--git-dir", str(tmp / "remote.git"), "log", "--name-only", "-1", "--format=%s"],
                         capture_output=True, text=True).stdout
    assert log.startswith(f"Save answers from {rel} on /o") and "answers.json" in log, log

    # Implicit signals never reach git: posted with answers, they move to the item's page-events log, and a
    # save where only they changed makes no commit.
    commits = lambda: subprocess.run(["git", "--git-dir", str(tmp / "remote.git"), "rev-list", "--count", "main"],  # noqa: E731
                                     capture_output=True, text=True).stdout.strip()
    events = tmp / "events" / "2026-11-09-review.jsonl"
    before = commits()
    mixed = {"items": {"1": {"grade": "hit", "focus_ms": 4000, "views": 2}, "2": {"seen_ms": 1000}},
             "sessions": [{"start": "x"}], "updated": "now"}
    status, _, out = req(rel + "&answers=1", json.dumps(mixed).encode())
    out = json.loads(out)
    assert status == 200 and out["committed"], out
    assert json.loads((item / "answers.json").read_text()) == {"items": {"1": {"grade": "hit"}}}
    logged = [json.loads(x) for x in events.read_text().splitlines()]
    assert logged[-1]["type"] == "answers-implicit" and logged[-1]["page"] == rel and logged[-1]["ts"], logged
    assert logged[-1]["signals"] == {"items": {"1": {"focus_ms": 4000, "views": 2}, "2": {"seen_ms": 1000}},
                                     "sessions": [{"start": "x"}], "updated": "now"}, logged
    after = commits()
    assert int(after) == int(before) + 1
    mixed["items"]["1"]["focus_ms"], mixed["updated"] = 9000, "later"
    status, _, out = req(rel + "&answers=1", json.dumps(mixed).encode())
    assert status == 200 and not json.loads(out)["committed"] and commits() == after, out

    # events=1: appended one per line with ts and page, no commit.
    assert req(rel + "&events=1", b'{"type": "view"}', login="someone@else")[0] == 403
    assert req(rel + "&events=1", b"[1, 2]")[0] == 400
    assert req(rel + "&events=1", b"x" * (o.MAX_EVENTS + 1))[0] == 413
    assert req("systems/desk/generated/2026-11/loose.html&events=1", b'{"type": "view"}')[0] == 404
    n = len(events.read_text().splitlines())
    status, _, out = req(rel + "&events=1", json.dumps([{"type": "signals", "items": {"1": {"focus_ms": 1000}}},
                                                        {"type": "scroll", "pct": 80}]).encode())
    assert status == 200 and json.loads(out) == {"logged": 2, "committed": False}, out
    lines = [json.loads(x) for x in events.read_text().splitlines()]
    assert len(lines) == n + 2 and lines[-1]["pct"] == 80 and lines[-1]["page"] == rel and lines[-1]["ts"], lines
    assert commits() == after and not subprocess.run(["git", "status", "--porcelain"], cwd=desk, capture_output=True,
                                                     text=True).stdout.strip()
    print("ok")


if __name__ == "__main__":
    main()
