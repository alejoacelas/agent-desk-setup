"""Core tests: a minimal bot on a throwaway repository, with Telegram, Anthropic and Opus faked.

Run from the repository root: .venv/bin/python bin/test
"""
import json
import shutil
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import bot as corebot, testing  # noqa: E402
from core.bot import BaseBot  # noqa: E402
from core.chat import build_messages  # noqa: E402
from core.jobs import hidden_paths, job_prompt  # noqa: E402
from core.setup import affected_bots  # noqa: E402
from core.telegram import to_html  # noqa: E402
from core.testing import CHAT, at, git, last_reply, sent, tap, wait_for  # noqa: E402

TOML = """
[chat]
search_files = ["data/archive.md"]
memory_locked = ["Rules"]
read_roots = ["{extra}"]

[chat.memory_sections]
"Threads" = 120

[jobs]
share_with_jobs_of = {share}

[extra]
private_paths = ["{private}"]
"""


class Echo(BaseBot):
    COMMANDS = [("ping", "", "answer pong")]

    def bot_command(self, cmd, arg):
        if cmd == "/ping":
            self.send("pong")
            return True
        return False


def make(script=None, runner=None, share="[]"):
    """Two bots, alpha and beta, in one temporary repository; returns alpha."""
    root = testing.make_repo()
    extra = root.parent / "extra"
    (extra / "notes").mkdir(parents=True)
    (extra / "notes" / "a.md").write_text("hello from extra\n")
    for name in ("alpha", "beta"):
        d = root / "bots" / name
        (d / "data").mkdir(parents=True)
        (d / "bot.toml").write_text(TOML.format(extra=extra, share=share if name == "beta" else "[]",
                                                private=root.parent / f"private-{name}"))
        (d / "PROMPT.md").write_text(f"You are {name}.\n")
        (d / "data" / "memory.md").write_text("# Memory\n\n## Rules\n\n- Be brief.\n\n## Threads\n\n- One thread.\n")
        (d / "data" / "archive.md").write_text("- old note about running\n")
        (d / "bot.py").write_text("")
    return testing.make_bot("alpha", script, runner, bot_class=Echo, repo=root)


def tool(name, **inp):
    return {"type": "tool_use", "name": name, "input": inp}


def text(t):
    return {"type": "text", "text": t}


class Chat(unittest.TestCase):
    def test_streams_reply_logs_and_shows_context(self):
        b, tg, ai = make(lambda m, r: [text("Hi <b>there</b>.")])
        with mock.patch("core.bot.now", return_value=at(2026, 11, 10, 9, 0)):
            b.handle_message({"chat": {"id": CHAT}, "message_id": 7, "text": "hello"})
            self.assertTrue(wait_for(lambda: b.store.latencies()))
        m = tg.methods()
        self.assertEqual(m[0], "sendChatAction")
        self.assertLess(m.index("sendMessageDraft"), m.index("sendMessage"))
        self.assertEqual(last_reply(tg)["text"], "Hi <b>there</b>.")
        req = ai.requests[0]
        self.assertEqual(req["model"], "claude-opus-5-5")
        self.assertEqual(req["output_config"], {"effort": "low"})
        self.assertEqual(req["system"][0]["text"], "You are alpha.\n")
        first = req["messages"][0]["content"]
        self.assertTrue(first[0]["text"].startswith("<history"))
        self.assertIn("<memory>", first[1]["text"])
        self.assertIn("## Threads (13/120 characters, 11%)", first[1]["text"])
        self.assertIn("## Rules (read-only)", first[1]["text"])
        names = [t["name"] for t in req["tools"]]
        for n in ("memory", "search_past", "start_job", "read_file"):
            self.assertIn(n, names)
        self.assertEqual([c["role"] for c in b.store.chat("2026-11-10")], ["user", "assistant"])

    def test_history_both_sides_and_new_conversation(self):
        b, _, _ = make()
        with mock.patch("core.store.now", return_value=at(2026, 11, 9, 21, 0)):
            b.store.add_chat("2026-11-09", "user", "yesterday I ran")
            b.store.add_chat("2026-11-09", "assistant", "Nice run.")
        with mock.patch("core.store.now", return_value=at(2026, 11, 10, 6, 0)):
            b.store.add_chat("2026-11-10", "user", "woke at 4")
        msgs = build_messages(b, at(2026, 11, 10, 7, 0), "no", "telegram")
        self.assertIn("Alejo: yesterday I ran", msgs[0]["content"][0]["text"])
        self.assertIn("woke at 4", msgs[0]["content"][-2]["text"])
        with mock.patch("core.bot.now", return_value=at(2026, 11, 10, 6, 30)):
            b.handle_command("/new")
        msgs = build_messages(b, at(2026, 11, 10, 7, 0), "no", "telegram")
        self.assertNotIn("yesterday I ran", msgs[0]["content"][0]["text"])
        self.assertNotIn("woke at 4", json.dumps(msgs))

    def test_memory_tool_budget_and_locked_sections(self):
        def script(messages, round_):
            if round_ == 0:
                return [tool("memory", action="add", section="Threads", text="x" * 200)]
            if round_ == 1:
                return [tool("memory", action="add", section="Rules", text="new rule")]
            if round_ == 2:
                return [tool("memory", action="patch", section="Threads", match="One thread", text="Two threads")]
            results = [m for m in messages if m["role"] == "user"][-3:]
            errs = [r["content"][0].get("is_error", False) for r in results]
            return [text(f"errors {errs}")]
        b, tg, _ = make(script)
        b.reply("remember", "telegram")
        self.assertEqual(last_reply(tg)["text"], "errors [True, True, False]")
        mem = b.memory.sections()
        self.assertEqual(mem["Threads"], "- Two threads.")
        self.assertEqual(mem["Rules"], "- Be brief.")

    def test_bad_tool_input_goes_back_to_model(self):
        def script(messages, round_):
            if round_ == 0:
                return [tool("no_such_tool")]
            return [text("error seen" if messages[-1]["content"][0].get("is_error") else "no error")]
        b, tg, _ = make(script)
        b.reply("x", "telegram")
        self.assertEqual(last_reply(tg)["text"], "error seen")

    def test_none_sends_nothing(self):
        b, tg, _ = make(lambda m, r: [text("(none)")])
        b.reply("Scheduled: nothing to say", "schedule")
        self.assertEqual(sent(tg), [])

    def test_photo_goes_to_model_as_image(self):
        b, tg, ai = make(lambda m, r: [text("A cat.")])
        tg.download = lambda fid, dest: Path(dest).write_bytes(b"\xff\xd8\xff")
        b.file_message({"photo": [{"file_id": "p", "file_size": 3}], "caption": "what is this", "message_id": 1},
                       time.time())
        content = ai.requests[0]["messages"][-1]["content"]
        self.assertEqual(content[-2]["type"], "image")
        self.assertIn("what is this", content[-1]["text"])
        self.assertEqual(last_reply(tg)["text"], "A cat.")

    def test_turns_run_in_arrival_order(self):
        turns, order = corebot.Turns(), []
        tickets = [turns.ticket() for _ in range(4)]

        def run(n):
            turns.wait(n)
            order.append(n)
            turns.done()
        threads = [threading.Thread(target=run, args=(n,)) for n in reversed(tickets)]
        for th in threads:
            th.start()
            time.sleep(0.01)
        for th in threads:
            th.join(2)
        self.assertEqual(order, tickets)

    def test_send_retries_network_errors(self):
        b, tg, _ = make(lambda m, r: [text("Hi.")])
        real, fails = tg.call, [1]

        def flaky(method, **kw):
            if method == "sendMessage" and fails:
                fails.pop()
                raise urllib.error.URLError(ConnectionResetError(104, "Connection reset by peer"))
            return real(method, **kw)
        tg.call = flaky
        with mock.patch.object(corebot, "SEND_RETRIES_S", (0, 0)):
            b.reply("hello", "telegram")
        self.assertEqual(last_reply(tg)["text"], "Hi.")
        self.assertNotIn("delivered", b.store.chat(b.store.day_of(corebot.now()))[-1])

    def test_undelivered_reply_is_marked_for_next_turn(self):
        b, tg, _ = make(lambda m, r: [text("Started it.")])
        real = tg.call

        def down(method, **kw):
            if method == "sendMessage":
                raise urllib.error.URLError(ConnectionResetError(104, "Connection reset by peer"))
            return real(method, **kw)
        tg.call = down
        t = at(2026, 11, 10, 22, 0)
        with mock.patch.object(corebot, "SEND_RETRIES_S", (0, 0)), mock.patch("core.bot.now", return_value=t), \
                mock.patch("core.store.now", return_value=t):
            b.reply("report please", "telegram")
        self.assertIs(b.store.chat("2026-11-10")[-1]["delivered"], False)
        msgs = build_messages(b, at(2026, 11, 10, 22, 2), "capici?", "telegram")
        self.assertIn("Started it. [not delivered", json.dumps(msgs))
        self.assertIn("send failed", b.store.latencies()[-1]["error"])

    def test_context_lists_recent_jobs(self):
        b, _, _ = make()
        job = b.jobs.start("research", "sleep options", "sleep-options")
        self.assertTrue(wait_for(lambda: b.jobs.all()[-1]["status"] == "done"))
        ctx = build_messages(b, at(2026, 11, 10, 22, 0), "x", "telegram")[0]["content"][1]["text"]
        self.assertIn("# Opus jobs", ctx)
        self.assertIn(f"#{job['id']} research {job['name']}: done, started", ctx)

    def test_search_past(self):
        b, _, _ = make()
        self.assertEqual(b.store.search("running"), ["[archive.md] - old note about running"])

    def test_html_escaping(self):
        self.assertEqual(to_html("a < b & <b>c</b> **d**"), "a &lt; b &amp; <b>c</b> <b>d</b>")


class Files(unittest.TestCase):
    def run_tool(self, b, name, **args):
        from core.chat import ToolRunner
        return ToolRunner(b, "2026-11-10").run(name, args)

    def test_scoped_to_own_folder_and_roots(self):
        b, _, _ = make()
        extra = b.cfg.read_roots[0]
        self.assertIn("hello from extra", self.run_tool(b, "read_file", path=str(extra / "notes" / "a.md")))
        self.assertIn("Be brief", self.run_tool(b, "read_file", path="data/memory.md"))
        beta = b.cfg.repo / "bots" / "beta" / "data" / "memory.md"
        with self.assertRaisesRegex(ValueError, "another bot"):
            self.run_tool(b, "read_file", path=str(beta))
        with self.assertRaisesRegex(ValueError, "another bot"):
            self.run_tool(b, "read_file", path="../beta/data/memory.md")
        with self.assertRaisesRegex(ValueError, "outside"):
            self.run_tool(b, "read_file", path="/etc/hosts")
        with self.assertRaisesRegex(ValueError, "may write"):
            self.run_tool(b, "write_file", path=str(extra / "x.md"), content="no")
        self.run_tool(b, "append_line", path="data/items.jsonl", line='{"a": 1}')
        self.run_tool(b, "edit_file", path="data/items.jsonl", old='"a": 1', new='"a": 2')
        self.assertEqual((b.cfg.data / "items.jsonl").read_text(), '{"a": 2}\n')
        self.assertIn("a.md", self.run_tool(b, "grep", pattern="hello", path=str(extra)))
        self.assertEqual(self.run_tool(b, "grep", pattern="- \\[ \\]", path=str(extra)), "no matches")


class Sharing(unittest.TestCase):
    def test_other_bots_data_hidden_from_jobs_unless_shared(self):
        b, _, _ = make()
        hidden = [str(p) for p in hidden_paths(b.cfg, b.cfg.repo)]
        self.assertIn(str(b.cfg.repo / "bots" / "beta" / "data"), hidden)
        self.assertIn(str(b.cfg.repo.parent / "private-beta"), hidden)
        self.assertNotIn(str(b.cfg.data), hidden)
        self.assertIn("Other bots' data is off limits", job_prompt(b.cfg, "research", "q", "n"))

        b, _, _ = make(share='["alpha"]')
        self.assertEqual(hidden_paths(b.cfg, b.cfg.repo), [])
        self.assertIn("You may also read the data of: beta", job_prompt(b.cfg, "research", "q", "n"))

    def test_sandbox_settings_carry_the_hidden_paths(self):
        from core.jobs import settings_for
        b, _, _ = make()
        s = json.loads(settings_for(b.cfg, b.cfg.repo).read_text())
        beta = str(b.cfg.repo / "bots" / "beta" / "data")
        self.assertIn(beta, s["sandbox"]["filesystem"]["denyRead"])
        self.assertIn(f"Read(/{beta}/**)", s["permissions"]["deny"])
        self.assertIn(str(b.cfg.repo / ".git"), s["sandbox"]["filesystem"]["denyRead"])  # history holds all data
        for host in ("127.0.0.1", "agent-server", "100.64.0.1"):
            self.assertIn(host, s["sandbox"]["network"]["deniedDomains"])


def req_tool(b):
    from core.chat import ToolRunner
    return [t for t in ToolRunner(b, "2026-11-10").schemas() if t["name"] == "start_job"][0]


class Jobs(unittest.TestCase):
    def test_job_tool_reports_one_line_with_the_report_attached(self):
        def script(messages, round_):
            if round_ == 0:
                return [tool("start_job", kind="analysis", slug="count things")]
            return [text("On it.")]
        seen = []

        def runner(prompt, cwd):
            seen.append(prompt)
            report = prompt.split("Write the full report to ")[1].split(":")[0]
            Path(cwd, report).write_text("# Report\n")
            return "Line one.\nLine two."
        b, tg, _ = make(script, runner)
        b.reply("count", "telegram")
        self.assertTrue(wait_for(lambda: any("Analysis done." in p["text"] for p in sent(tg))))
        texts = [p["text"] for p in sent(tg)]
        self.assertLess(texts.index("On it."), [i for i, t in enumerate(texts) if "Analysis done." in t][0])
        self.assertIn("bots/alpha/data/reports/", seen[0])
        # The job gets the conversation, not instructions written by the chat model.
        self.assertIn("<conversation>", seen[0])
        self.assertIn("[Alejo and context]", seen[0])
        self.assertIn("count", seen[0].split("<conversation>")[1])
        self.assertNotIn("task", req_tool(b)["input_schema"]["properties"])
        done = [p for p in sent(tg) if "Analysis done." in p["text"]][0]
        self.assertEqual(done["text"], "<b>Analysis done.</b> Line one.")  # the rest is in the attached file
        self.assertEqual(done["method"], "sendDocument")
        self.assertEqual(done["document"], f"{b.jobs.all()[0]['name']}.md")
        b.handle_command("/jobs")
        self.assertIn("Opus jobs", last_reply(tg)["text"])
        b.handle_command("/research is x true?")
        self.assertIn("Started Opus job #2", last_reply(tg)["text"])

    def test_bot_commands_and_help(self):
        b, tg, _ = make()
        b.setup()
        menu = [c["command"] for c in tg.last("setMyCommands")["commands"]]
        self.assertEqual(menu, ["ping", "jobs", "research", "new", "help"])
        b.handle_command("/ping")
        self.assertEqual(last_reply(tg)["text"], "pong")
        b.handle_command("/help")
        self.assertIn("/ping answer pong", last_reply(tg)["text"])

    def test_voice_note(self):
        b, tg, _ = make()
        replies = []
        b.reply = lambda text, channel, *a, **k: replies.append(text)
        with mock.patch.object(corebot.subprocess, "run",
                               lambda args, **kw: mock.Mock(returncode=0, stdout="I slept badly.\n", stderr="")):
            b.voice_note({"file_id": "x", "duration": 3}, 1, 0)
        self.assertIn("Heard: I slept badly.", [p["text"] for p in sent(tg)])
        self.assertEqual(replies, ["I slept badly."])
        with mock.patch.object(corebot.subprocess, "run",
                               lambda *a, **k: mock.Mock(returncode=1, stdout="", stderr="boom")):
            b.voice_note({"file_id": "x", "duration": 3}, 1, 0)
        self.assertIn("Could you type it", tg.last("sendMessage")["text"])

    def test_run_once_markers(self):
        b, _, _ = make()
        import datetime as dt
        t = at(2026, 11, 10, 7, 0)
        self.assertFalse(b.due("x", dt.time(7, 5), t))
        self.assertTrue(b.due("x", dt.time(6, 0), t))
        b.mark("x", t)
        self.assertFalse(b.due("x", dt.time(6, 0), t))
        self.assertTrue(b.due("x", dt.time(6, 0), at(2026, 11, 11, 7, 0)))


class Setup(unittest.TestCase):
    """Setup jobs against a real git repository with a local bare remote."""

    def make(self, edit):
        def runner(prompt, cwd):
            self.prompt, self.cwd = prompt, Path(cwd)
            edit(Path(cwd))
            return "Changed the thing."
        b, tg, _ = make(runner=runner)
        root = b.cfg.repo
        (root / "bin").mkdir()
        shutil.copy(ROOT / "bin" / "test", root / "bin" / "test")
        (root / "tests").mkdir()
        (root / "tests" / "test_ok.py").write_text("import unittest\n\nclass T(unittest.TestCase):\n"
                                                   "    def test_ok(self):\n        self.assertTrue(True)\n")
        (root / "core" / "x.py").write_text("")
        testing.make_git_repo(root)
        s = b.jobs.setup
        s.test_cmd = [sys.executable, "bin/test"]
        s.push = True
        self.restarts = []
        s.restarter = lambda bots, jid: self.restarts.append(bots)
        return b, tg, root

    def test_passing_change_is_pushed_restarts_and_reverts(self):
        b, tg, root = self.make(lambda wt: (wt / "bots" / "alpha" / "PROMPT.md").write_text("New prompt\n"))
        b.jobs.start("setup", "Make the prompt shorter", "shorter prompt")
        self.assertTrue(wait_for(lambda: b.jobs.all()[0]["status"] != "running", 30))
        j = b.jobs.all()[0]
        self.assertEqual((j["status"], j["result"]), ("done", "pushed"), j)
        self.assertIn("came through the alpha bot", self.prompt)
        self.assertIn("same instructions and permissions apply whichever bot", self.prompt)
        self.assertIn("you run with full access", self.prompt)
        self.assertEqual(git(root, "show", "origin/main:bots/alpha/PROMPT.md"), "New prompt")
        self.assertEqual((root / "bots" / "alpha" / "PROMPT.md").read_text(), "New prompt\n")
        self.assertTrue(wait_for(lambda: self.restarts == [["alpha"]]))
        self.assertFalse(self.cwd.exists())  # worktree removed
        report = last_reply(tg)
        self.assertIn("Setup changed", report["text"])
        button = report["reply_markup"]["inline_keyboard"][0][-1]
        self.assertEqual(button["text"], "Revert")
        self.assertIn("Changed the thing.", (b.cfg.data / "reports" / f"{j['name']}.md").read_text())

        tap(b, button["callback_data"])
        self.assertTrue(wait_for(lambda: "Reverted" in last_reply(tg)["text"], 30), last_reply(tg))
        self.assertEqual(git(root, "show", "origin/main:bots/alpha/PROMPT.md"), "You are alpha.")
        self.assertTrue(wait_for(lambda: self.restarts == [["alpha"], ["alpha"]]))

    def test_failing_tests_leave_main_alone(self):
        def edit(wt):
            (wt / "bots" / "alpha" / "PROMPT.md").write_text("Broken\n")
            (wt / "tests" / "test_ok.py").write_text(
                "import unittest\n\nclass T(unittest.TestCase):\n    def test_bad(self):\n        self.fail()\n")
        b, tg, root = self.make(edit)
        before = git(root, "rev-parse", "origin/main")
        b.jobs.start("setup", "Break things", "break")
        self.assertTrue(wait_for(lambda: b.jobs.all()[0]["status"] != "running", 30))
        self.assertEqual(b.jobs.all()[0]["status"], "reverted")
        self.assertEqual(git(root, "rev-parse", "origin/main"), before)
        self.assertEqual(self.restarts, [])
        self.assertIn("not applied", last_reply(tg)["text"])

    def test_affected_bots(self):
        root = testing.make_repo()
        for n in ("a", "b"):
            (root / "bots" / n).mkdir(parents=True)
            (root / "bots" / n / "bot.toml").write_text("")
        self.assertEqual(affected_bots(["bots/a/PROMPT.md"], root), ["a"])
        self.assertEqual(affected_bots(["bots/a/x", "core/chat.py"], root), ["a", "b"])
        self.assertEqual(affected_bots(["README.md"], root), [])


class Web(unittest.TestCase):
    def test_local_server(self):
        from core.web import LocalHandler, serve
        b, tg, _ = make(lambda m, r: [text("answered")])
        local = serve(LocalHandler, b, "127.0.0.1", 0)
        threading.Thread(target=local.serve_forever, daemon=True).start()
        lp = local.server_address[1]

        def req(url, data):
            r = urllib.request.Request(url, json.dumps(data).encode(), {"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(r) as resp:
                    return resp.status, resp.read()
            except urllib.error.HTTPError as e:
                return e.code, e.read()

        self.assertEqual(req(f"http://127.0.0.1:{lp}/notify", {"text": "a < b"})[0], 200)
        self.assertEqual(last_reply(tg)["text"], "a &lt; b")
        self.assertEqual(req(f"http://127.0.0.1:{lp}/message", {"text": "hi", "channel": "clerk"})[0], 200)
        self.assertTrue(wait_for(lambda: last_reply(tg)["text"] == "answered"))
        local.shutdown()
        local.server_close()

    def test_menu_button_lists_commands(self):
        b, tg, _ = make()
        b.setup()
        self.assertEqual(tg.last("setChatMenuButton")["menu_button"], {"type": "commands"})

if __name__ == "__main__":
    unittest.main()
