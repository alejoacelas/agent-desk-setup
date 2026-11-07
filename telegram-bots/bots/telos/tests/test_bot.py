"""Telos bot tests, with Telegram and Claude Code faked.

Run from the repository root: .venv/bin/python bin/test
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

BOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BOT.parents[1]))
sys.path.insert(0, str(BOT))

from core import testing  # noqa: E402
from core.testing import CHAT, last_reply, sent  # noqa: E402

botmod = testing.load_bot_module("telos")


def make_bot(answers=None):
    root = testing.make_repo("telos")
    b, tg, _ = testing.make_bot("telos", bot_class=botmod.Bot, repo=root,
                                extra={"share_dir": str(root.parent / "share")})
    b.calls = []
    answers = list(answers or ["done"])

    def claude(prompt, session):
        b.calls.append((prompt, session))
        return answers.pop(0), "sess-1"
    b.claude = claude
    b.read_file = lambda p: b"file body " + p.encode()
    return b, tg


def message(b, text):
    b.handle_update({"message": {"message_id": 1, "chat": {"id": CHAT}, "text": text}})


class Telos(unittest.TestCase):
    def test_reply_and_session_continues(self):
        b, tg = make_bot(["first", "second"])
        b.reply("hello", "telegram")
        b.reply("again", "telegram")
        self.assertEqual(b.calls, [("hello", None), ("again", "sess-1")])
        self.assertEqual(last_reply(tg)["text"], "second")

    def test_new_starts_fresh_session(self):
        b, tg = make_bot(["a", "b"])
        b.reply("hello", "telegram")
        message(b, "/new")
        b.reply("again", "telegram")
        self.assertEqual(b.calls[1], ("again", None))

    def test_send_lines_attach_files(self):
        b, tg = make_bot(["Here it is.\n[send /srv/agent-share/telos/outbox/r.md]"])
        b.reply("make a report", "telegram")
        out = sent(tg)
        self.assertEqual(out[0]["text"], "Here it is.")
        self.assertEqual(out[1]["method"], "sendDocument")

    def test_incoming_files_copied_to_share(self):
        b, tg = make_bot()
        src = b.cfg.state_dir / "inbox" / "x.pdf"
        src.parent.mkdir(parents=True)
        src.write_bytes(b"pdf")
        b.reply(f"[file saved at {src}] read this", "telegram")
        dest = b.share / "inbox" / "x.pdf"
        self.assertEqual(b.calls[0][0], f"[file saved at {dest}] read this")
        self.assertEqual(dest.read_bytes(), b"pdf")

    def test_failure_is_reported(self):
        b, tg = make_bot()

        def broken(prompt, session):
            raise RuntimeError("claude exited 1")
        b.claude = broken
        b.reply("hi", "telegram")
        self.assertIn("claude exited 1", last_reply(tg)["text"])

    def test_command_runs_as_agent_with_full_access(self):
        b, _ = make_bot()
        cmd = b.command("sess-1")
        self.assertEqual(cmd[:5], ["sudo", "-n", "-H", "-u", "agent"])
        for flag in ("--dangerously-skip-permissions", "--chrome", "--resume"):
            self.assertIn(flag, cmd)
        self.assertNotIn("--resume", b.command(None))

    def test_lost_session_restarts_fresh(self):
        b, tg = make_bot()
        outs = [{"is_error": True, "result": "No conversation found with session ID: x"},
                {"result": "ok", "session_id": "sess-2"}]
        with mock.patch.object(b, "_run", side_effect=lambda p, s: outs.pop(0)) as run:
            self.assertEqual(b.run_claude("hi", "old"), ("ok", "sess-2"))
        self.assertEqual(run.call_args_list[1].args, ("hi", None))

    def test_only_telos_commands_listed(self):
        b, _ = make_bot()
        self.assertEqual([c for c, _, _ in b.commands()], ["new", "stop", "help"])


if __name__ == "__main__":
    unittest.main()
