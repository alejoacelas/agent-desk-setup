#!/usr/bin/env python3
"""The docket page is the only way in: answers, notices and alerts are shown on it, the Done view lists
closed items, and nothing reaches Slack. python3 tests/test_page_answers.py (no network; temp folders)."""

import json
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import docket  # noqa: E402
import docket_page  # noqa: E402
import lib  # noqa: E402
import replies  # noqa: E402

TODAY = date(2026, 11, 17)


def item(path, fm, body="Body.\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    lib.write_item(path, fm, body)


def setup(tmp):
    data, desk = tmp / "data", tmp / "best" / "systems" / "desk"
    for mod in (lib, docket_page, replies, docket):
        for k, v in (("DATA", data), ("DESK", desk), ("BEST", tmp / "best")):
            if hasattr(mod, k):
                setattr(mod, k, v)
    (data / "dockets").mkdir(parents=True)
    local = lambda: datetime(2026, 11, 17, 9, 0, tzinfo=timezone.utc)  # noqa: E731
    for mod in (lib, docket_page, replies, docket):
        mod.now_local = local
    return data, desk


def page_logins():
    """Only Alejo's tailnet login (Tailscale-User-Login, as /o checks) may act on the page: an instruction
    starts a full-access run."""
    srv = ThreadingHTTPServer(("127.0.0.1", 0), docket_page.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def post(headers):
        body = json.dumps({"d": "2026-11-17", "n": "prompt", "action": "instruct", "text": "run rm -rf"}).encode()
        r = urllib.request.Request(f"http://127.0.0.1:{srv.server_port}/docket/api/act", data=body,
                                   headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status
        except urllib.error.HTTPError as e:
            return e.code
    before = lib.load("page-actions/2026-11-17.json")
    assert post({}) == 403 and post({"Tailscale-User-Login": "someone@else.com"}) == 403
    assert post({"Tailscale-User-Login": lib.EDITOR_LOGIN, "Sec-Fetch-Site": "cross-site"}) == 403
    assert lib.load("page-actions/2026-11-17.json") == before
    assert post({"Tailscale-User-Login": lib.EDITOR_LOGIN, "Sec-Fetch-Site": "same-origin"}) == 200
    assert lib.load("page-actions/2026-11-17.json")["prompt"][-1]["text"] == "run rm -rf"
    srv.shutdown()


def retries(desk):
    """Every action on the page is carried out once: one cut off by an error or a dead run is retried by the
    next run without redoing what it already did, and after MAX_ATTEMPTS it is stopped and shown to Alejo."""
    name = "2026-11-18"
    lib.save(f"dockets/{name}.json", {"date": name, "entries": [
        {"n": 1, "title": "Skip me", "rec": "do", "line": "x", "refs": [{"ref": "systems/desk/generated/2026-11/2026-11-15-skip-me.md"}]},
        {"n": 2, "title": "Do me", "rec": "do", "action": "do it", "line": "y", "refs": [{"ref": "mail:z"}]}]})
    item(desk / "generated" / "2026-11" / "2026-11-15-skip-me.md", {"people": [], "why": "w", "next": "n"})
    at =(datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()
    calls = {"agent": 0, "skip": 0, "commit_fails": 0}
    real_skip = replies.skip_or_snooze

    def counting_skip(*a, **k):
        calls["skip"] += 1
        return real_skip(*a, **k)

    def commit(*a, **k):
        if calls["commit_fails"]:
            calls["commit_fails"] -= 1
            raise RuntimeError("git push -q: rejected")
    replies.skip_or_snooze, replies.desk_commit = counting_skip, commit

    def acts():
        return lib.load(f"page-actions/{name}.json")

    def run():
        try:
            replies.apply_page_actions(name, lib.load(f"dockets/{name}.json"))
            return None
        except Exception as e:
            return e

    # A skip applied, then the commit fails: it goes back to queued with its result kept; the retry only
    # commits and shows it, without applying it again, and doesn't wait for the undo minute.
    lib.save(f"page-actions/{name}.json", {"1": [{"action": "skip", "status": "queued", "at": at}]})
    calls["commit_fails"] = 1
    assert run() is not None
    a = acts()["1"][0]
    assert a["status"] == "queued" and a["attempts"] == 1 and a["done_line"] == "1. skipped" and "rejected" in a["last_error"], a
    try:  # a retry can't be undone
        docket_page.act({"d": name, "n": "1", "action": "undo"})
        raise AssertionError("undid an action being retried")
    except PermissionError:
        pass
    assert run() is None and calls["skip"] == 1
    assert acts()["1"][0]["status"] == "applied" and lib.load(f"answers/{name}.json")[-1]["text"] == "1. skipped"

    # The reply run finished, then its commit failed: the retry doesn't run the agent again.
    def ran_then_commit_failed(d, name, request, on_answer):
        calls["agent"] += 1
        on_answer("Did 2.\nStatus: done")
        raise RuntimeError("git push -q: rejected")
    replies.agent_run = ran_then_commit_failed
    lib.save(f"page-actions/{name}.json", {"2": [{"action": "go", "status": "queued", "at": at}]})
    assert run() is not None and acts()["2"][0]["status"] == "queued" and acts()["2"][0]["answer"] == "Did 2.\nStatus: done"
    assert run() is None and calls["agent"] == 1
    assert acts()["2"][0]["status"] == "applied" and lib.load(f"answers/{name}.json")[-1]["text"] == "Did 2.\nStatus: done"

    # A run that died (left `running`) is taken again by the next one, whose agent is told an attempt was cut off.
    seen = []

    def ok_run(d, name, request, on_answer):
        seen.append(request)
        on_answer("Did it.\nStatus: done")
        return "Did it.\nStatus: done"
    replies.agent_run = ok_run
    lib.save(f"page-actions/{name}.json", {"prompt": [{"action": "instruct", "text": "book it", "status": "running",
                                                       "attempts": 1, "at": at}]})
    assert run() is None
    assert acts()["prompt"][0]["status"] == "applied" and acts()["prompt"][0]["attempts"] == 2
    assert "book it" in seen[-1] and "earlier attempt at this was cut off" in seen[-1] and replies.CUT_OFF in seen[-1], seen[-1]

    # A run that keeps failing is stopped after MAX_ATTEMPTS and shown on the page, with an alert.
    def failing(d, name, request, on_answer):
        raise RuntimeError("the reply run failed (log x.json): overloaded")
    replies.agent_run = failing
    lib.save(f"page-actions/{name}.json", {"prompt": [{"action": "instruct", "text": "email Sam", "status": "queued", "at": at}]})
    alerts = len(lib.load("alerts.json", []))
    for i in range(replies.MAX_ATTEMPTS):
        assert run() is not None
        assert acts()["prompt"][0]["status"] == ("failed" if i == replies.MAX_ATTEMPTS - 1 else "queued"), acts()
    last = lib.load(f"answers/{name}.json")[-1]
    assert "not done after 3 tries" in last["text"] and "overloaded" in last["text"] and "email Sam" in last["request"], last
    assert last["text"].endswith("Status: waiting on you: send it again to retry")
    assert len(lib.load("alerts.json")) == alerts + 1 and name in lib.load("alerts.json")[-1]["text"]
    # The old notice named only its docket; the action stopped in the same second supplies its ID.
    stopped = acts()["prompt"][0]
    records = lib.load("alerts.json")
    issued = records[-1].copy()
    refs = issued.pop("stopped")
    issued.pop("tracked")
    issued["at"] = datetime.fromisoformat(stopped["applied_at"]).isoformat(timespec="seconds")
    assert refs == {"docket": name, "actions": [
        {"entry": "prompt", "at": at, "stopped_at": stopped["applied_at"]}]}
    records[-1] = issued
    # An older incident on the same docket whose actions cannot be identified remains visible.
    older = {**issued, "at": (datetime.fromisoformat(issued["at"]) - timedelta(minutes=4)).isoformat()}
    records.insert(-1, older)
    lib.save("alerts.json", records)
    lib.attach_legacy_stopped_actions()
    assert lib.load("alerts.json")[-2:] == [older, {**issued, "stopped": refs}]
    assert [x["at"] for x in lib.recent_alerts() if x["text"] == issued["text"]] == [older["at"], issued["at"]]
    later = datetime.fromisoformat(stopped["applied_at"]) + timedelta(minutes=1)
    # Another failed prompt in the same entry must not keep a recovered incident visible.
    separate = {**stopped, "at": later.isoformat(), "applied_at": (later + timedelta(minutes=2)).isoformat()}
    lib.save(f"page-actions/{name}.json", {"prompt": [{**stopped, "status": "queued"}, separate]})
    assert issued["at"] in [x["at"] for x in lib.recent_alerts()]
    lib.save(f"page-actions/{name}.json", {"prompt": [{**stopped, "status": "applied", "applied_at": later.isoformat()}, separate]})
    assert [x["at"] for x in lib.recent_alerts() if x["text"] == issued["text"]] == [older["at"]]
    assert len(lib.load("alerts.json")) == len(records)
    lib.save(f"page-actions/{name}.json", {"prompt": [stopped]})
    assert run() is None and acts()["prompt"][0]["status"] == "failed"  # and then left alone
    replies.skip_or_snooze = real_skip


def main():
    # Nothing in the pipeline may still post to Slack or read the docket's thread.
    assert not hasattr(lib, "dm") and not hasattr(lib, "dm_channel")
    for name in ("replies.py", "docket.py", "docket_page.py", "calls.py", "lib.py"):
        src = (Path(lib.HERE) / name).read_text()
        assert "slack-bot" not in src and "chat.postMessage" not in src, name

    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        data, desk = setup(tmp)

        # docket.py publishes for the page only: no channel, no ts.
        name = docket.publish([], [])
        rec = json.loads((data / "dockets" / f"{name}.json").read_text())
        assert name == "2026-11-17" and "channel" not in rec and "ts" not in rec and rec["sent_at"]

        # Answers go to the latest docket unless named; alerts to alerts.json.
        (data / "dockets" / "2026-11-16.json").write_text(json.dumps({"date": "2026-11-16", "entries": []}))
        assert lib.latest_docket() == "2026-11-17"
        lib.post("1. skipped", kind="notice", request="1. skip")
        lib.post("Older answer", "2026-11-16")
        lib.alert("Granola API key rejected")
        old = lib.load("alerts.json")
        old.insert(0, {"at": (datetime.now(timezone.utc) - timedelta(days=5)).isoformat(), "text": "stale"})
        lib.save("alerts.json", old)
        assert [a["text"] for a in lib.recent_alerts()] == ["Granola API key rejected"]

        # Recovered sources, jobs and publications disappear even when their alert history is old-format.
        lib.broker_route_lines = lambda: []
        source = "gmail you@example.com"
        lib.update_health({source: "Error 429"})
        lib.update_health({source: "Error 429"})
        lib.job_result("generate", Exception("weekly limit"))
        lib.job_result("generate", Exception("weekly limit"))
        lib.save("docket-runs.json", {"2026-11-18": {"error_notified": True, "error": "expired sign-in"}})
        live = [a["text"] for a in docket_page.view(None)["alerts"] if a.get("live")]
        assert len(live) == 3 and any("rate limited" in line for line in live) and any("weekly limit" in line for line in live)
        assert any("expired sign-in" in line for line in live)
        old = lib.load("alerts.json")
        old.extend({"text": line, "at": datetime.now(timezone.utc).isoformat()} for line in live)
        lib.save("alerts.json", old)
        lib.job_result("generate", Exception("expired sign-in"))
        current = [a["text"] for a in docket_page.view(None)["alerts"]]
        assert len(current) == 4 and not any("weekly limit" in line for line in current), current
        lib.update_health({source: None})
        lib.job_result("generate", None)
        lib.save("dockets/2026-11-18.json", {"date": "2026-11-18", "entries": []})
        assert [a["text"] for a in docket_page.view(None)["alerts"]] == ["Granola API key rejected"]
        (data / "dockets/2026-11-18.json").unlink()

        docket_page.alert_lines = lambda: ["AI Uplift Slack session expired (invalid_auth): refresh it"]
        v = docket_page.view(None)
        assert v["name"] == "2026-11-17" and "thread" not in v
        assert [a["text"] for a in v["answers"]] == ["1. skipped"] and v["answers"][0]["request"] == "1. skip"
        assert [a["text"] for a in v["alerts"]] == ["AI Uplift Slack session expired (invalid_auth): refresh it",
                                                     "Granola API key rejected"]
        assert docket_page.view("2026-11-16")["alerts"] == []  # alerts head the latest docket only

        # Done view: closed desk items (archive included) and mail decided on the page, newest closed first.
        g = desk / "generated" / "2026-11"
        item(g / "2026-11-10-old-thing.md", {"people": [], "why": "an old why", "next": "n", "closed": "2026-11-12",
                                            "outcome": "dropped", "reason": "she chose a provider"})
        item(g / "2026-11-15-open-thing.md", {"people": [], "why": "still open", "next": "n"})
        item(g / "2026-11-14-folder-item" / "README.md", {"people": [], "why": "w", "next": "n", "closed": "2026-11-16",
                                                          "outcome": "done", "todo": True}, "# Folder item title\n")
        item(desk / "generated" / "archive" / "2026-10" / "2026-10-01-archived.md",
             {"people": [], "why": "w", "next": "n", "closed": "2026-10-30", "outcome": "done"})
        item(desk / "requested" / "2026-11" / "2026-11-17-queued.md",
             {"people": [], "why": "asked", "next": "n", "queued": "2026-11-17", "closed": "2026-11-17", "outcome": "done"})
        entries = [{"n": 1, "title": "Old thing · decided", "refs": [{"ref": "systems/desk/generated/2026-11/2026-11-10-old-thing.md"}]},
                   {"n": 2, "title": "Bank mail · two alerts", "why": "w", "action": "archive", "rec": "skip",
                    "refs": [{"ref": "mail:a", "url": "https://mail.google.com/a"}, {"ref": "mail:b"}]},
                   {"n": 3, "title": "Snoozed mail", "rec": "do", "refs": [{"ref": "mail:c"}]}]
        (data / "dockets" / "2026-11-16.json").write_text(json.dumps({"date": "2026-11-16", "entries": entries}))
        (data / "page-actions").mkdir()
        (data / "page-actions" / "2026-11-16.json").write_text(json.dumps({
            "2": [{"action": "go", "status": "applied", "at": "2026-11-16T09:00:00+00:00", "applied_at": "2026-11-16T09:01:30+00:00"}],
            "3": [{"action": "snooze", "until": "2026-11-20", "status": "applied", "at": "2026-11-16T09:00:00+00:00"}]}))
        d = docket_page.done_view()
        paths = [i["path"] for i in d["items"]]
        assert paths == ["systems/desk/requested/2026-11/2026-11-17-queued.md",
                         "systems/desk/generated/2026-11/2026-11-14-folder-item", "mail:a", "systems/desk/generated/2026-11/2026-11-10-old-thing.md",
                         "systems/desk/generated/archive/2026-10/2026-10-01-archived.md"], paths
        by = {i["path"]: i for i in d["items"]}
        assert by["mail:a"]["refs"] == ["mail:a", "mail:b"] and by["mail:a"]["outcome"] == "dropped"
        assert by["systems/desk/generated/2026-11/2026-11-10-old-thing.md"]["title"] == "Old thing · decided"  # as the docket showed it
        assert by["systems/desk/generated/2026-11/2026-11-10-old-thing.md"]["reason"] == "she chose a provider"
        assert by["systems/desk/generated/2026-11/2026-11-14-folder-item"]["title"] == "Folder item title"
        assert by["systems/desk/generated/2026-11/2026-11-14-folder-item"]["kind"] == "todo"

        # replies.py applies page actions and shows what it did on the page, never in Slack.
        lib.save("dockets/2026-11-17.json", {"date": "2026-11-17", "entries": [
            {"n": 1, "title": "Open thing", "rec": "do", "action": "do it", "line": "x",
             "refs": [{"ref": "systems/desk/generated/2026-11/2026-11-15-open-thing.md"}]}]})
        at = (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()
        lib.save("page-actions/2026-11-17.json", {"1": [{"action": "skip", "status": "queued", "at": at}],
                                                  "prompt": [{"action": "instruct", "text": "queue the Waitrose list", "status": "queued", "at": at}]})
        seen = {}
        replies.desk_pull = lambda: None
        replies.desk_commit = lambda *a, **k: None

        def fake_run(d, name, request, on_answer):
            seen["request"], seen["history"] = request, replies.history(name)
            on_answer("Queued it for tomorrow: [item](https://example.com/q)\nStatus: done")
            return "Queued it for tomorrow: [item](https://example.com/q)\nStatus: done"
        replies.agent_run = fake_run
        replies.apply_page_actions("2026-11-17", lib.load("dockets/2026-11-17.json"))
        fm, _ = lib.read_fm(desk / "generated" / "2026-11" / "2026-11-15-open-thing.md")
        assert fm["outcome"] == "dropped" and fm["reason"] == "skipped on the docket page"
        assert "queue the Waitrose list" in seen["request"] and "1. skipped" in seen["history"]
        last = lib.load("answers/2026-11-17.json")[-1]
        assert last["kind"] == "answer" and last["text"].startswith("1. skipped\nQueued it for tomorrow"), last
        assert "1. skip (Open thing)" in last["request"] and "Message: “queue the Waitrose list”" in last["request"]
        acts = lib.load("page-actions/2026-11-17.json")
        assert acts["1"][0]["status"] == "applied" and acts["prompt"][0]["status"] == "applied"

        # A / message can follow up an earlier answer: the page checks it exists, and the run is told it's a
        # follow-up, with that request and answer.
        answers = lib.load("answers/2026-11-17.json")
        i = len(answers) - 1
        earlier = answers[i]
        for bad in ({"follows": "2000-01-01T00:00:00+00:00", "follows_i": i}, {"follows": earlier["at"], "follows_i": i + 1},
                    {"follows": earlier["at"]}):
            try:
                docket_page.act({"d": "2026-11-17", "n": "prompt", "action": "instruct", "text": "x", **bad})
                raise AssertionError(f"followed an answer that doesn't exist: {bad}")
            except ValueError:
                pass
        out = docket_page.act({"d": "2026-11-17", "n": "prompt", "action": "instruct", "text": "make it Saturday instead",
                               "follows": earlier["at"], "follows_i": i})
        assert out["actions"]["prompt"][-1]["follows"] == earlier["at"] and out["actions"]["prompt"][-1]["follows_i"] == i
        plain = docket_page.act({"d": "2026-11-17", "n": "prompt", "action": "instruct", "text": "a new request"})
        assert "follows" not in plain["actions"]["prompt"][-1]
        acts = lib.load("page-actions/2026-11-17.json")
        for a in acts["prompt"]:
            a["at"] = at
        lib.save("page-actions/2026-11-17.json", acts)
        replies.apply_page_actions("2026-11-17", lib.load("dockets/2026-11-17.json"))
        req = seen["request"]
        assert "follow-up on the docket page to his earlier request" in req and "queue the Waitrose list" in req, req
        assert "Queued it for tomorrow" in req and "His follow-up: make it Saturday instead" in req, req
        assert "not about one entry: a new request" in req, req
        last = lib.load("answers/2026-11-17.json")[-1]
        assert f"Follow-up to {replies.stamp(earlier['at'])}: “make it Saturday instead”" in last["request"], last
        assert "Message: “a new request”" in last["request"], last

        # Handing an entry to the deputy is a record only: no reply run, and neither undo nor a later
        # decision removes it. The page's f starts no run on an entry only Alejo can do.
        lib.save("dockets/2026-11-17.json", {"date": "2026-11-17", "entries": [
            {"n": 1, "title": "Open thing", "rec": "do", "by": "you", "action": "send the reply", "line": "x",
             "refs": [{"ref": "mail:z"}]},
            {"n": 2, "title": "Server thing", "rec": "do", "by": "agent", "action": "install it", "line": "y",
             "refs": [{"ref": "mail:y"}]}]})
        lib.save("page-actions/2026-11-17.json", {})
        for bad in ({"n": 1, "action": "go"}, {"n": 1, "action": "deputy"}, {"n": "prompt", "action": "deputy", "run": "r1"}):
            try:
                docket_page.act({"d": "2026-11-17", **bad})
                raise AssertionError(f"accepted {bad}")
            except ValueError:
                pass
        docket_page.act({"d": "2026-11-17", "n": 2, "action": "go"})
        docket_page.act({"d": "2026-11-17", "n": 2, "action": "undo"})
        out = docket_page.act({"d": "2026-11-17", "n": 1, "action": "deputy", "run": "run-7"})
        assert out["actions"]["1"][-1]["run"] == "run-7" and "2" not in out["actions"], out
        try:
            docket_page.act({"d": "2026-11-17", "n": 1, "action": "undo"})
            raise AssertionError("undid a deputy handover")
        except PermissionError as e:
            assert "deputy" in str(e)
        acts = lib.load("page-actions/2026-11-17.json")
        acts["1"][0]["at"] = at
        lib.save("page-actions/2026-11-17.json", acts)
        seen.clear()
        replies.apply_page_actions("2026-11-17", lib.load("dockets/2026-11-17.json"))
        a = lib.load("page-actions/2026-11-17.json")["1"][0]
        assert not seen and a["status"] == "applied" and a["done_line"] == "1. handed to the deputy (run run-7)", (seen, a)
        last = lib.load("answers/2026-11-17.json")[-1]
        assert last["kind"] == "notice" and last["request"] == "1. hand to the deputy (Open thing)", last
        assert [x["action"] for x in docket_page.act({"d": "2026-11-17", "n": 1, "action": "done"})["actions"]["1"]] == ["deputy", "done"]

        retries(desk)
        page_logins()

    html = (Path(lib.HERE) / "docket.html").read_text()
    assert 'data-view="done"' in html and 'data-key="4"' in html and 'data-key="Tab"' in html and 'id="q"' in html
    # Views, Tab, clearing and j k have no bare key: only the Hyper menu runs them.
    keys = html[html.index("function handleDocketKey(ev)"):html.index('document.addEventListener("keydown", handleDocketKey)')]
    for gone in ('"Tab"', '"1"', '"c"', '"j"', '"k"', '"go"); break;\n    case "s"'):
        assert gone not in keys, gone
    assert 'case "f":' in keys and 'case "r":' in keys and 'case " ": ev.preventDefault(); break;' in keys
    assert "data-follow" in html and "follows" in html and "toggleClear" in html and "touchstart" in html
    assert "/api/done" in html and "paintAnswers" in html and "Slack thread" not in html and "see Slack" not in html
    reply = (Path(lib.HERE) / "jobs" / "reply.md").read_text()
    assert "Slack thread" not in reply and "Clerk, the pipeline's Slack bot" not in reply
    print("ok")


if __name__ == "__main__":
    main()
