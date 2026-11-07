"""BaseBot: what every bot does. A bot subclasses it in bots/<name>/bot.py and fills in the hooks.

Hooks (all optional):
  COMMANDS                      [(command, argument, description)] added to the core ones
  HELP_INTRO                    first line of /help
  bot_command(cmd, arg)         handle a bot command; return True if handled
  bot_callback(parts, mid)      handle a button whose data starts with a bot prefix
  tick(t)                       called every 30 s; use self.due() and self.mark() for run-once jobs
  context_sections(t)           [(title, text)] added to the chat model's context
  tools(), run_tool(name, args, runner)   the bot's own chat tools
  report_job(job, summary)      report a job of the bot's own kind; return True if handled
  after_reply()                 called after each chat reply has been sent and its writes applied
  threads()                     extra loops to run (servers, watchers)
"""
import base64
import html
import datetime as dt
import mimetypes
import os
import random
import subprocess
import tempfile
import threading
import time
import traceback
import urllib.error
from pathlib import Path

from .chat import ChatEngine
from .config import TZ, now
from .gitsync import GitSync
from .jobs import Jobs
from .memory import Memory
from .store import Store, latency_summary
from .telegram import TelegramError, strip_tags, to_html

DRAFT_EVERY_S = 0.6
SEND_RETRIES_S = (1, 3)  # waits before retrying a send that hit a network error
TRANSCRIBE = os.path.expanduser("~/.local/bin/transcribe")

CORE_COMMANDS = [
    ("jobs", "", "reply speed and recent Opus jobs"),
    ("research", "<question>", "start an Opus research job"),
    ("new", "", "start a fresh conversation"),
    ("help", "", "this list"),
]


def log(*args):
    print(now().strftime("%Y-%m-%d %H:%M:%S"), *args, flush=True)


class Turns:
    """Chat turns one at a time, in the order the messages arrived. A plain Lock wakes waiting
    threads in any order, so two quick messages could be answered the wrong way round."""

    def __init__(self):
        self.cond = threading.Condition()
        self.next_ticket = 0
        self.serving = 0

    def ticket(self):
        with self.cond:
            self.next_ticket += 1
            return self.next_ticket - 1

    def wait(self, ticket):
        with self.cond:
            self.cond.wait_for(lambda: self.serving == ticket)

    def done(self):
        with self.cond:
            self.serving += 1
            self.cond.notify_all()


class BaseBot:
    COMMANDS = []
    HELP_INTRO = "Message me any time."

    def __init__(self, cfg, tg, ai, logger=log, job_runner=None):
        self.cfg = cfg
        self.tg = tg
        self.log = logger
        self.store = Store(cfg)
        self.memory = Memory(cfg)
        self.git = GitSync(cfg, logger)
        self.jobs = Jobs(self, job_runner)
        self.engine = ChatEngine(self, ai)
        self.turns = Turns()

    # ---------- hooks ----------

    def bot_command(self, cmd, arg):
        return False

    def bot_callback(self, parts, mid):
        pass

    def tick(self, t):
        pass

    def context_sections(self, t):
        return []

    def tools(self):
        return []

    def run_tool(self, name, args, runner):
        raise ValueError(f"unknown tool {name}")

    def report_job(self, job, summary):
        return False

    def after_reply(self):
        pass

    def threads(self):
        return []

    # ---------- commands ----------

    def commands(self):
        return self.COMMANDS + CORE_COMMANDS

    def help_text(self):
        lines = [self.HELP_INTRO, ""]
        for c, a, d in self.commands():
            lines.append(f"/{c}" + (f" {to_html(a)}" if a else "") + f" {d}")
        return "\n".join(lines)

    def setup(self):
        """Register the command list; the menu button opens the command list."""
        try:
            self.tg.call("setMyCommands", commands=[{"command": c, "description": d} for c, _, d in self.commands()])
            self.tg.call("setChatMenuButton", chat_id=self.cfg.chat_id, menu_button={"type": "commands"})
        except TelegramError as e:
            self.log("setup failed:", e)

    def handle_command(self, text):
        cmd, _, arg = text.partition(" ")
        cmd = cmd.split("@")[0].lower()
        arg = arg.strip()
        if self.bot_command(cmd, arg):
            return
        if cmd in ("/start", "/help"):
            self.send(self.help_text())
        elif cmd in ("/jobs", "/model"):
            lines = [f"Chat model: {self.cfg.chat_model}. Longer work goes to Opus jobs.", "",
                     "<b>Speed, last 14 days</b>"] + (latency_summary(self.store) or ["No replies logged yet."])
            lines += ["", "<b>Opus jobs</b>"] + ([to_html(j) for j in self.jobs.describe()] or ["None yet."])
            self.send("\n".join(lines))
        elif cmd == "/research":
            if not arg:
                self.send("Usage: /research &lt;question&gt;")
            else:
                job = self.jobs.start("research", arg, None, "command")
                self.send(f"Started Opus job #{job['id']}. I'll send the summary when it's done, usually 5–20 min.")
        elif cmd == "/new":
            self.store.state_set("history-cut", {"time": now().isoformat(timespec="seconds")})
            self.send("Started a fresh conversation. Earlier messages stay searchable.")
        else:
            self.send("I don't know that command. /help lists them.")

    # ---------- sending ----------

    def send(self, text, markup=None):
        chunks = [text[i:i + 4000] for i in range(0, len(text), 4000)] or [""]
        msg = None
        for i, chunk in enumerate(chunks):
            last = i == len(chunks) - 1
            try:
                msg = self._send_call(chat_id=self.cfg.chat_id, text=chunk, parse_mode="HTML",
                                      reply_markup=markup if last else None, link_preview_options={"is_disabled": True})
            except TelegramError as e:
                if "can't parse entities" not in str(e):
                    raise
                # Unbalanced tags from the model: send the same words without formatting.
                self.log("HTML rejected, sending plain text:", e)
                msg = self._send_call(chat_id=self.cfg.chat_id, text=html.unescape(strip_tags(chunk)),
                                      reply_markup=markup if last else None)
        return msg

    def _send_call(self, **params):
        """sendMessage, retried on network errors (a reset connection on 2026-11-05 lost a reply)."""
        for wait in (*SEND_RETRIES_S, None):
            try:
                return self.tg.call("sendMessage", **params)
            except (urllib.error.URLError, OSError) as e:
                if isinstance(e, urllib.error.HTTPError) or wait is None:
                    raise
                self.log(f"sendMessage network error, retrying in {wait}s:", e)
                time.sleep(wait)

    def edit(self, message_id, text, markup=None):
        try:
            self.tg.call("editMessageText", chat_id=self.cfg.chat_id, message_id=message_id, text=text,
                         parse_mode="HTML", reply_markup=markup)
        except TelegramError as e:
            if "message is not modified" not in str(e):
                raise

    def send_file(self, name, data, caption="", markup=None):
        """Send bytes as a document, with an HTML caption (under 1024 characters)."""
        return self.tg.upload("sendDocument", "document", name, data, chat_id=self.cfg.chat_id,
                              caption=caption[:1000] or None, parse_mode="HTML" if caption else None,
                              reply_markup=markup)

    def send_photo(self, name, data, caption=""):
        return self.tg.upload("sendPhoto", "photo", name, data, chat_id=self.cfg.chat_id,
                              caption=caption[:1000] or None, parse_mode="HTML" if caption else None)

    # ---------- updates ----------

    def handle_update(self, u):
        try:
            if "callback_query" in u:
                self.handle_callback(u["callback_query"])
            elif "message" in u:
                self.handle_message(u["message"])
        except Exception:
            self.log("update error:", traceback.format_exc())

    def handle_message(self, msg):
        if msg.get("chat", {}).get("id") != self.cfg.chat_id:
            return
        received = time.time()
        mid = msg.get("message_id")
        audio = msg.get("voice") or msg.get("audio")
        if audio:
            threading.Thread(target=self.voice_note, args=(audio, mid, received), daemon=True).start()
            return
        if msg.get("photo") or msg.get("document"):
            threading.Thread(target=self.file_message, args=(msg, received, self.turns.ticket()),
                             daemon=True).start()
            return
        text = (msg.get("text") or "").strip()
        if not text:
            self.send("I can read text, voice notes, photos and files.")
            return
        if text.startswith("/"):
            return self.handle_command(text)
        threading.Thread(target=self.reply, args=(text, "telegram", mid, received),
                         kwargs={"ticket": self.turns.ticket()}, daemon=True).start()

    def voice_note(self, audio, message_id, received):
        """Transcribe a voice note locally with ~/.local/bin/transcribe (Whisper, about
        1.4x the note's length on the server), then answer it like a typed message."""
        secs = audio.get("duration") or 0
        self.send(f"Transcribing your {secs}s note (about {max(1, round(secs * 1.5 / 60))} min)…")
        try:
            with tempfile.TemporaryDirectory() as d:
                dest = os.path.join(d, "note.ogg")
                self.tg.download(audio["file_id"], dest)
                r = subprocess.run([TRANSCRIBE, dest], capture_output=True, text=True, timeout=1800,
                                   stdin=subprocess.DEVNULL,
                                   env={**os.environ,
                                        "PATH": os.path.expanduser("~/.local/bin:") + os.environ.get("PATH", "")})
            text = r.stdout.strip()
            if r.returncode or not text:
                raise RuntimeError(r.stderr[-500:] or "empty transcript")
        except Exception:
            self.log("transcription failed:", traceback.format_exc())
            self.send("Couldn't transcribe that note. Could you type it?")
            return
        self.send(f"Heard: {to_html(text)}")
        self.reply(text, "telegram", message_id, received)

    def file_message(self, msg, received, ticket=None):
        """Save a photo or file to the state directory's inbox. Photos go to the chat model as images;
        other files are named by path. `ticket` keeps its turn in arrival order."""
        ticket = self.turns.ticket() if ticket is None else ticket
        try:
            inbox = self.cfg.state_dir / "inbox"
            inbox.mkdir(parents=True, exist_ok=True)
            if msg.get("photo"):
                f = max(msg["photo"], key=lambda p: p.get("file_size") or 0)
                name = f"{now():%Y%m%d-%H%M%S}.jpg"
            else:
                f = msg["document"]
                name = f"{now():%Y%m%d-%H%M%S}-{os.path.basename(f.get('file_name') or 'file')}"
            dest = inbox / name
            self.tg.download(f["file_id"], str(dest))
            caption = (msg.get("caption") or "").strip()
            ctype = mimetypes.guess_type(name)[0] or ""
            # The API takes images up to 5 MB; bigger ones are passed by path like other files.
            images = [dest] if ctype in ("image/jpeg", "image/png", "image/gif", "image/webp") \
                and dest.stat().st_size <= 5_000_000 else []
        except Exception:
            self.log("download failed:", traceback.format_exc())
            self.turns.wait(ticket)  # give up the turn in order, or every later message would wait
            try:
                self.send("Couldn't download that file.")
            finally:
                self.turns.done()
            return
        label = "photo" if images else "file"
        text = f"[{label} saved at {dest}] {caption}".strip()
        self.reply(text, "telegram", msg.get("message_id"), received, images=images, ticket=ticket)

    # ---------- chat reply ----------

    def reply(self, text, channel, message_id=None, received=None, images=None, ticket=None):
        """Show typing at once, stream the reply into a draft, send it, then apply deferred writes.
        Turns run one at a time in ticket order; handle_message takes the ticket when the message arrives."""
        received = received or time.time()
        ticket = self.turns.ticket() if ticket is None else ticket
        try:
            self.tg.call("sendChatAction", chat_id=self.cfg.chat_id, action="typing")
        except Exception as e:
            self.log("typing failed:", e)

        self.turns.wait(ticket)
        try:
            self._turn(text, channel, received, images)
        finally:
            self.turns.done()
        self.after_reply()

    def _turn(self, text, channel, received, images):
        t = now()
        day = self.store.day_of(t)
        draft_id = random.randint(1, 2**31 - 1)
        marks = {"first_token": None, "first_visible": None, "last_draft": 0.0, "drafts_ok": True}

        def draft(partial, force=False):
            tnow = time.time()
            if marks["first_token"] is None and partial:
                marks["first_token"] = tnow
            if not marks["drafts_ok"] or (not force and tnow - marks["last_draft"] < DRAFT_EVERY_S):
                return
            marks["last_draft"] = tnow
            try:
                # Drafts are plain text: partial HTML may have unclosed tags.
                self.tg.call("sendMessageDraft", chat_id=self.cfg.chat_id, draft_id=draft_id,
                             text=strip_tags(partial)[-4000:], timeout=10)
                if partial and marks["first_visible"] is None:
                    marks["first_visible"] = time.time()
            except TelegramError as e:
                # Streaming preview only; the full reply is still sent below.
                self.log("draft failed, no live preview for this reply:", e)
                marks["drafts_ok"] = False

        draft("", force=True)  # "Thinking…" placeholder
        error, tools, usage = None, None, {}
        try:
            answer, tools, usage = self.engine.reply(text, channel, t, draft, images=self._images(images))
        except Exception as e:
            self.log("AI error:", traceback.format_exc())
            answer, error = f"Something went wrong on my side: {type(e).__name__}.", str(e)
        if not answer:
            answer = "(no reply)"
        delivered = True
        if answer.strip() != "(none)":
            try:
                self.send(to_html(answer))
            except Exception as e:
                self.log("sending reply failed:", traceback.format_exc())
                error = error or f"send failed: {e}"
                delivered = False
        done = time.time()

        self.store.add_chat(day, "user", text, channel)
        # An undelivered reply is kept, marked, so the next turn knows he never saw it.
        self.store.add_chat(day, "assistant", answer, channel, model=self.cfg.chat_model,
                            tools=tools.used if tools else [], **({} if delivered else {"delivered": False}))
        if tools:
            failed = tools.apply()
            if failed:
                self.log("deferred writes failed:", failed)
                error = error or "; ".join(failed)
                self.send("Couldn't save part of that: " + to_html("; ".join(failed))[:500])
        self.store.log_latency({
            "time": t.isoformat(timespec="seconds"), "day": day, "channel": channel, "model": self.cfg.chat_model,
            "first_token_s": round(marks["first_token"] - received, 2) if marks["first_token"] else None,
            "first_visible_s": round(marks["first_visible"] - received, 2) if marks["first_visible"] else None,
            "done_s": round(done - received, 2), "chars": len(answer), "usage": usage,
            "tools": tools.used if tools else [], "error": error,
        })
        self.git.mark_dirty()

    @staticmethod
    def _images(paths):
        out = []
        for p in paths or []:
            ctype = mimetypes.guess_type(str(p))[0] or "image/jpeg"
            out.append({"type": "image", "source": {"type": "base64", "media_type": ctype,
                                                    "data": base64.b64encode(Path(p).read_bytes()).decode()}})
        return out

    # ---------- buttons ----------

    def handle_callback(self, cq):
        if cq.get("from", {}).get("id") != self.cfg.chat_id:
            return
        # Acknowledge first so the button stops spinning.
        try:
            self.tg.call("answerCallbackQuery", callback_query_id=cq["id"])
        except TelegramError as e:
            self.log("callback ack failed (the tap is still recorded):", e)
        parts = cq.get("data", "").split("|")
        mid = cq.get("message", {}).get("message_id")
        if parts[0] == "rv":
            self.edit(mid, f"Reverting {to_html(parts[1])}: running the tests…")
            self.jobs.setup.revert(parts[1])
        else:
            self.bot_callback(parts, mid)

    # ---------- schedule ----------

    def due(self, name, at, t, key=None):
        """True once `at` has passed today and the job `name` hasn't run under `key` (default: today)."""
        key = key or t.date().isoformat()
        return t.time() >= at and self.store.state_get("sent", {}).get(name) != key

    def mark(self, name, t, key=None):
        sent = self.store.state_get("sent", {})
        sent[name] = key or t.date().isoformat()
        self.store.state_set("sent", sent)

    def schedule_loop(self):
        while True:
            try:
                self.tick(now())
            except Exception:
                self.log("schedule error:", traceback.format_exc())
            time.sleep(30)

    def poll_loop(self):
        offset = int(self.store.state_get("telegram-offset", 0))
        while True:
            try:
                updates = self.tg.call("getUpdates", offset=offset, timeout=50,
                                       allowed_updates=["message", "callback_query"])
                for u in updates:
                    offset = u["update_id"] + 1
                    self.store.state_set("telegram-offset", offset)
                    self.handle_update(u)
            except Exception:
                self.log("telegram poll error:", traceback.format_exc())
                time.sleep(10)


def combine(date, at):
    return dt.datetime.combine(date, at, TZ)
