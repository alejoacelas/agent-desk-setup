#!/usr/bin/env python3
"""Checks runner.py without Claude or the docket: `python3 test_runner.py`. A shell script stands
in for the deputy's Claude and for posting the answer."""
import http.client
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="runner-test-"))
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]
os.environ.update(DEPUTY_RUNNER_PORT=str(PORT), DEPUTY_RUNNER_STATE=str(TMP / "state"))
sys.path.insert(0, str(Path(__file__).parent))
import runner  # noqa: E402

runner.CLAUDE = ["sh", "-c", f"cat > {TMP}/prompt; echo done-by-deputy"]
runner.POST_ANSWER = ["sh", "-c", f"cat > {TMP}/posted"]
runner.WORKDIR = runner.PIPELINE = str(TMP)
threading.Thread(target=lambda: runner.ThreadingHTTPServer(("127.0.0.1", PORT), runner.Handler).serve_forever(), daemon=True).start()
ME = {"Tailscale-User-Login": runner.LOGIN}


def call(method, path, headers=None, body=None):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
    c.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers or {})
    r = c.getresponse()
    return r.status, r.read().decode(), dict(r.getheaders())


def token(path):
    status, page, headers = call("GET", path, ME)
    assert status == 200, (status, page)
    assert f"frame-ancestors {runner.DOCKET}" in headers["Content-Security-Policy"]
    return re.search(r'"token": "([^"]+)"', page).group(1), page


def wait(path):
    for _ in range(50):
        if path.exists():
            return path.read_text()
        time.sleep(0.1)
    raise AssertionError(f"{path} never appeared")


assert call("GET", "/confirm?text=hi")[0] == 403 and call("GET", "/recurring", {"Tailscale-User-Login": "x@y.z"})[0] == 403
assert call("POST", "/run", {**ME, "Origin": runner.ORIGIN}, {"token": "made-up"})[0] == 403
print("ok  nothing answers without Alejo's tailnet login, and a made-up token starts nothing")

t, page = token("/confirm?d=2026-11-24&n=3&text=Send%20%3Cb%3Ethe%20draft")
assert "\\u003cb>the draft" in page and "<b>the draft" not in page, "the request text must not reach the page as HTML"
assert call("POST", "/run", ME, {"token": t})[0] == 403, "a POST without the runner's Origin went through"
assert call("POST", "/run", {**ME, "Origin": runner.DOCKET}, {"token": t})[0] == 403, "the docket's origin must not be able to post"
status, text, _ = call("POST", "/run", {**ME, "Origin": runner.ORIGIN}, {"token": t})
assert status == 200 and json.loads(text)["id"], (status, text)
assert wait(TMP / "prompt").endswith("Send <b>the draft") and "docket of 2026-11-24, entry 3" in (TMP / "prompt").read_text()
posted = json.loads(wait(TMP / "posted"))
assert posted == {"text": "Deputy: done-by-deputy", "docket": "2026-11-24", "request": "sudo Send <b>the draft"}, posted
assert call("POST", "/run", {**ME, "Origin": runner.ORIGIN}, {"token": t})[0] == 403, "a token worked twice"
print("ok  a confirmed request runs once, with its exact text, and its answer is posted to the docket")

# The Mac: a fake bb records the thread it was asked to create and answers wait and output.
(TMP / "posted").unlink()
runner.BB = ["sh", "-c", f'shift; case "$1" in create) cat > {TMP}/mac-prompt; echo \'{{"id": "thr_fake"}}\';; '
             f'wait) echo "$2" > {TMP}/waited;; output) echo done-on-mac;; esac', "bb"]
runner.START_WAIT = 0
t, page = token("/confirm?d=2026-12-03&n=4&where=mac&text=Create%20the%20xAI%20key")
assert '<option value="mac" selected>' in page, "the docket's suggested place must be preselected"
status, text, _ = call("POST", "/run", {**ME, "Origin": runner.ORIGIN}, {"token": t, "where": "mac"})
assert status == 200 and "Mac" in json.loads(text)["message"], text
posted = json.loads(wait(TMP / "posted"))
assert wait(TMP / "mac-prompt").endswith("Create the xAI key") and "deputy on his Mac" in (TMP / "mac-prompt").read_text()
assert (TMP / "waited").read_text().strip() == "thr_fake"
assert posted["text"].startswith("Deputy on your Mac: done-on-mac") and "thr_fake" in posted["text"], posted
t, _ = token("/confirm?text=x")
assert call("POST", "/run", {**ME, "Origin": runner.ORIGIN}, {"token": t, "where": "moon"})[0] == 400
print("ok  a request confirmed for the Mac starts a BB thread there and posts its final message")

assert call("GET", "/confirm?text=", ME)[0] == 400 and call("GET", "/confirm?text=" + "a" * (runner.MAX_TEXT + 1), ME)[0] == 400
t, _ = token("/confirm?text=weekly%20report")
status, text, _ = call("POST", "/run", {**ME, "Origin": runner.ORIGIN}, {"token": t, "every": "weekly"})
assert status == 200, text
status, text, headers = call("GET", "/recurring", ME)
items = json.loads(text)
assert len(items) == 1 and items[0]["text"] == "weekly report" and items[0]["schedule"].startswith("every ")
assert headers["Access-Control-Allow-Origin"] == runner.DOCKET
t, page = token("/confirm?revoke=" + items[0]["id"])
assert "weekly report" in page and call("POST", "/run", {**ME, "Origin": runner.ORIGIN}, {"token": t})[0] == 400
t, _ = token("/confirm?revoke=" + items[0]["id"])
assert call("POST", "/revoke", {**ME, "Origin": runner.ORIGIN}, {"token": t})[0] == 200
assert json.loads(call("GET", "/recurring", ME)[1]) == [] and call("GET", "/confirm?revoke=nope", ME)[0] == 404
print("ok  a recurring request is saved, listed for the docket and stopped only through its own confirm page")

at = lambda s: datetime.fromisoformat(s).replace(tzinfo=runner.TZ)
item = {"every": "weekly", "at": "09:00", "created": "2026-11-23T09:00:00+00:00", "last_run": "2026-11-23T09:00:00+00:00"}  # a Monday
assert runner.due(item, at("2026-11-30T09:00")) and not runner.due(item, at("2026-11-29T09:00")) and not runner.due(item, at("2026-11-30T09:01"))
assert not runner.due({**item, "last_run": "2026-11-30T09:00:00+00:00"}, at("2026-11-30T09:00"))
assert runner.due({**item, "every": "daily"}, at("2026-11-25T09:00"))
month = {**item, "every": "monthly", "created": "2026-01-31T09:00:00+00:00"}
assert runner.due(month, at("2026-02-28T09:00")) and not runner.due(month, at("2026-02-27T09:00")) and runner.due(month, at("2026-03-31T09:00"))
print("ok  due() runs daily, weekly on the same weekday, and monthly on the same day or the month's last")
print("all runner tests passed")
