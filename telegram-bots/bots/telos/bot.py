"""Telos (@your_telos_bot): a general-purpose agent. Each message goes to Claude Code on the server.

Claude runs as the `agent` user ([extra] agent_user), the same access as other agent work on
the server: `--dangerously-skip-permissions --chrome`, from ~/best, with GitHub, Google and
Telegram reads through the credential broker. The bot itself runs as alejo and starts it with
sudo. One session continues across messages until /new; /stop ends the running turn.

Files Alejo sends are copied into [extra] share_dir/inbox, which the agent can read. A line
`[send /path]` in Claude's final message attaches that file (read as the agent user).
"""
import json
import os
import re
import shutil
import subprocess
import threading
import traceback
from pathlib import Path

from core.bot import BaseBot
from core.config import now
from core.telegram import to_html

SAVED = re.compile(r"\[(photo|file) saved at (/[^\]\s]+)\]")
SEND = re.compile(r"^\[send (/[^\]]+)\]\s*$", re.M)
TYPING_EVERY_S = 5
MAX_FILE_BYTES = 50_000_000  # Telegram's limit for bots


class Bot(BaseBot):
    COMMANDS = [
        ("new", "", "start a fresh Claude session"),
        ("stop", "", "stop the running turn"),
        ("help", "", "this list"),
    ]
    HELP_INTRO = "Ask me anything; I run Claude Code on the server as the agent user."

    def __init__(self, cfg, tg, ai, **kw):
        super().__init__(cfg, tg, ai, **kw)
        x = cfg.extra
        self.user = x.get("agent_user", "agent")
        self.workdir = x.get("workdir", "~/best")
        self.model = x.get("model", "claude-opus-5-5")
        self.timeout_s = int(x.get("run_timeout_min", 120)) * 60
        self.share = Path(x.get("share_dir", "/srv/agent-share/telos"))
        self.proc = None
        self.stopped = False
        # Replaced in tests: claude(prompt, session) -> (answer, session_id); read_file(path) -> bytes
        self.claude = self.run_claude
        self.read_file = self.read_as_agent

    def commands(self):
        return self.COMMANDS

    def bot_command(self, cmd, arg):
        if cmd == "/new":
            self.store.state_set("session", None)
            self.send("Started a fresh session.")
        elif cmd == "/stop":
            proc = self.proc
            if proc and proc.poll() is None:
                self.stopped = True
                proc.terminate()
                self.send("Stopping the running turn.")
            else:
                self.send("Nothing is running.")
        elif cmd in ("/jobs", "/research", "/model"):
            self.send("Telos has no separate jobs: just ask.")
        else:
            return False
        return True

    # ---------- a turn ----------

    def _turn(self, text, channel, received, images):
        t = now()
        day = self.store.day_of(t)
        prompt = self.share_inbox(text)
        typing = threading.Event()
        threading.Thread(target=self.keep_typing, args=(typing,), daemon=True).start()
        try:
            answer, session = self.claude(prompt, self.store.state_get("session"))
            self.store.state_set("session", session)
        except Exception as e:
            self.log("claude failed:", traceback.format_exc())
            answer = f"Something went wrong: {str(e)[:400]}"
        finally:
            typing.set()
        answer, paths = self.split_files(answer)
        delivered = True
        try:
            if answer or not paths:
                self.send(to_html(answer or "(no reply)"))
            for p in paths:
                self.send_out(p)
        except Exception:
            self.log("sending reply failed:", traceback.format_exc())
            delivered = False
        self.store.add_chat(day, "user", text, channel)
        self.store.add_chat(day, "assistant", answer, channel, model=self.model, files=paths,
                            **({} if delivered else {"delivered": False}))
        self.git.mark_dirty()

    def keep_typing(self, done):
        while not done.wait(TYPING_EVERY_S):
            try:
                self.tg.call("sendChatAction", chat_id=self.cfg.chat_id, action="typing")
            except Exception:
                pass

    # ---------- files ----------

    def share_inbox(self, text):
        """Copy files the core saved in alejo's state folder to the shared inbox, and name the copy."""
        def copy(m):
            src = Path(m.group(2))
            inbox = self.share / "inbox"
            inbox.mkdir(parents=True, exist_ok=True)
            dest = inbox / src.name
            shutil.copy(src, dest)
            os.chmod(dest, 0o660)
            return f"[{m.group(1)} saved at {dest}]"
        return SAVED.sub(copy, text)

    @staticmethod
    def split_files(answer):
        paths = [p.strip() for p in SEND.findall(answer or "")]
        return SEND.sub("", answer or "").strip(), paths

    def send_out(self, path):
        try:
            data = self.read_file(path)
            if len(data) > MAX_FILE_BYTES:
                raise ValueError("over Telegram's 50 MB limit")
            self.send_file(os.path.basename(path), data)
        except Exception as e:
            self.log("file send failed:", path, e)
            self.send(f"Couldn't send {to_html(path)}: {to_html(str(e)[:200])}")

    def read_as_agent(self, path):
        r = subprocess.run(["sudo", "-n", "-u", self.user, "cat", "--", path], capture_output=True,
                           timeout=60, cwd="/")
        if r.returncode:
            raise OSError(r.stderr.decode(errors="replace").strip()[:200] or "unreadable")
        return r.stdout

    # ---------- Claude Code as the agent user ----------

    def command(self, session):
        args = ["claude", "-p", "--model", self.model, "--dangerously-skip-permissions", "--chrome",
                "--output-format", "json",
                "--append-system-prompt", (self.cfg.bot_dir / "PROMPT.md").read_text()]
        if session:
            args += ["--resume", session]
        # sudo resets the environment, so none of the bot's tokens reach the agent.
        return ["sudo", "-n", "-H", "-u", self.user, "bash", "-lc", f'cd {self.workdir} && exec "$@"', "telos",
                *args]

    def run_claude(self, prompt, session):
        out = self._run(prompt, session)
        if session and out.get("is_error") and "no conversation found" in str(out.get("result", "")).lower():
            self.send("The previous session is gone; starting a fresh one.")
            out = self._run(prompt, None)
        answer = out.get("result") or ""
        if out.get("is_error"):
            answer = f"Claude reported an error: {answer}"[:1000]
        return answer, out.get("session_id") or session

    def _run(self, prompt, session):
        self.stopped = False
        self.proc = subprocess.Popen(self.command(session), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, cwd="/")
        try:
            stdout, stderr = self.proc.communicate(prompt, timeout=self.timeout_s)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            self.proc.communicate()
            raise RuntimeError(f"stopped after {self.timeout_s // 60} min")
        finally:
            code = self.proc.returncode
        if self.stopped:
            raise RuntimeError("stopped with /stop")
        try:
            return json.loads(stdout)
        except ValueError:
            raise RuntimeError(f"claude exited {code}: {(stderr or stdout)[-300:]}")
