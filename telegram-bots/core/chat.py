"""The chat level: one model turn through the Anthropic Messages API.

What the model sees, in cache-friendly order:
  system   bots/<name>/PROMPT.md (cached)
  history  both sides of the conversation on earlier days (cached; changes once a day)
  context  the time, the memory file (memory.py), recent Opus jobs, and the bot's own context sections
  today    today's messages
It gets the core tools below plus the bot's own. File tools exist only for bots
that list folders in [chat] read_roots; they can't reach other bots' folders.
"""
import datetime as dt
import json
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

from .memory import TOOL as MEMORY_TOOL
from .store import lock

MAX_TOOL_ROUNDS = 12
MAX_READ_CHARS = 40_000
CONTEXT_JOBS = 6
UNDELIVERED = " [not delivered: Telegram failed, he never saw this]"

SEARCH_TOOL = {
    "name": "search_past",
    "description": ("Search earlier conversations and the bot's archive files for lines containing every word "
                    "of the query. Use when he asks about the past or you need a specific earlier detail."),
    "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
}


def job_tool(kinds):
    return {
        "name": "start_job",
        "description": (
            "Hand the conversation to Opus, which runs in the background for 5-20 minutes with full access "
            "(shell, files, the web), then sends him one line with the full report attached as a file. Opus receives "
            "everything you see here (history, context and today's messages) and works out from it what Alejo "
            "wants, so you pass no instructions. Kinds: research (evidence from the web); analysis (numbers and "
            "charts from the bot's data); task (other multi-step work); setup (a change to how the bots work, or "
            "other work that needs full access; bot changes go live only if all tests pass, and the report has a "
            "Revert button)" + "".join(f"; {k}" for k in kinds) + ". After calling it, tell him in one line that "
            "it's on its way."),
        "input_schema": {
            "type": "object",
            "properties": {"kind": {"type": "string", "enum": ["research", "analysis", "task", "setup", *kinds]},
                           "slug": {"type": "string", "description": "2-5 word kebab-case name"}},
            "required": ["kind", "slug"],
        },
    }


FILE_TOOLS = [
    {"name": "read_file",
     "description": "Read a text file. Paths may start with ~. Long files: pass offset and limit (lines).",
     "input_schema": {"type": "object", "properties": {
         "path": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}},
         "required": ["path"]}},
    {"name": "list_files",
     "description": "List files under a folder, optionally matching a glob such as **/*.md (at most 300).",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "glob": {"type": "string"}},
                      "required": ["path"]}},
    {"name": "grep",
     "description": "Search files under a folder for a regular expression; returns matching lines with paths.",
     "input_schema": {"type": "object", "properties": {"pattern": {"type": "string"}, "path": {"type": "string"},
                                                       "glob": {"type": "string"}},
                      "required": ["pattern", "path"]}},
    {"name": "write_file",
     "description": "Create or replace a whole file in a folder you may write.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                      "required": ["path", "content"]}},
    {"name": "edit_file",
     "description": ("Replace one exact, unique piece of text in a file you may write (old must occur once). "
                     "To append a line to a JSONL or Markdown file, use append_line."),
     "input_schema": {"type": "object", "properties": {
         "path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}},
         "required": ["path", "old", "new"]}},
    {"name": "append_line",
     "description": "Append one line (without its newline) to a file you may write, creating it if needed.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "line": {"type": "string"}},
                      "required": ["path", "line"]}},
]


class Files:
    """Path checks for the file tools: the bot's own folder and its configured roots, nothing else."""

    def __init__(self, cfg):
        self.cfg = cfg
        own = cfg.bot_dir.resolve()
        inbox = (cfg.state_dir / "inbox").resolve()  # photos and files he sent
        self.read = [own, inbox, *[p.resolve() for p in cfg.read_roots + cfg.write_roots]]
        self.write = [cfg.data.resolve(), *[p.resolve() for p in cfg.write_roots]]
        others = (cfg.repo / "bots").resolve()
        self.blocked = [p for p in others.iterdir() if p.is_dir() and p.resolve() != own] if others.exists() else []

    def resolve(self, path, write=False):
        p = Path(str(path)).expanduser()
        if not p.is_absolute():
            p = self.cfg.bot_dir / p
        p = p.resolve()
        if any(p.is_relative_to(b.resolve()) for b in self.blocked):
            raise ValueError("that path belongs to another bot")
        if any(part in (".env", ".git") or "credential" in part or "secret" in part for part in p.parts):
            raise ValueError("credentials and git internals are off limits")
        roots = self.write if write else self.read
        if not any(p.is_relative_to(r) for r in roots):
            raise ValueError(f"outside the folders you may {'write' if write else 'read'}: "
                             + ", ".join(str(r) for r in roots))
        return p

    def run(self, name, a):
        if name in ("write_file", "edit_file", "append_line"):
            with lock:
                return self._run(name, a)
        return self._run(name, a)

    def _run(self, name, a):
        if name == "read_file":
            p = self.resolve(a["path"])
            lines = p.read_text(errors="replace").splitlines()
            off, lim = int(a.get("offset") or 0), int(a.get("limit") or 2000)
            out = "\n".join(lines[off:off + lim])
            more = f"\n[{len(lines)} lines in all; showing {off}-{min(off + lim, len(lines))}]" \
                if len(lines) > lim or off else ""
            return (out[:MAX_READ_CHARS] + ("\n[cut at 40,000 characters]" if len(out) > MAX_READ_CHARS else "")
                    + more) or "(empty file)"
        if name == "list_files":
            p = self.resolve(a["path"])
            files = sorted(x for x in p.glob(a.get("glob") or "**/*") if x.is_file())
            files = [f for f in files if not any(f.resolve().is_relative_to(b.resolve()) for b in self.blocked)]
            return "\n".join(str(f) for f in files[:300]) + (f"\n[{len(files)} files; first 300 shown]"
                                                           if len(files) > 300 else "") or "no files"
        if name == "grep":
            p = self.resolve(a["path"])
            cmd = ["grep", "-rIn", "-E", "--max-count=20", "--exclude=.env*", "--exclude-dir=.git"]
            if a.get("glob"):
                cmd.append(f"--include={a['glob']}")
            cmd += [f"--exclude-dir={b.name}" for b in self.blocked if b.is_relative_to(p)]
            r = subprocess.run(cmd + ["-e", a["pattern"], "--", str(p)], capture_output=True, text=True, timeout=30)
            if r.returncode > 1:
                raise ValueError(f"grep failed: {r.stderr.strip()[:300]}")
            out = r.stdout.strip()
            return (out[:MAX_READ_CHARS] + ("\n[cut]" if len(out) > MAX_READ_CHARS else "")) or "no matches"
        if name == "write_file":
            p = self.resolve(a["path"], write=True)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(a["content"])
            return f"wrote {p}"
        if name == "edit_file":
            p = self.resolve(a["path"], write=True)
            text = p.read_text()
            n = text.count(a["old"])
            if n != 1:
                raise ValueError(f"old occurs {n} times in {p}; it must occur exactly once")
            p.write_text(text.replace(a["old"], a["new"], 1))
            return f"edited {p}"
        if name == "append_line":
            p = self.resolve(a["path"], write=True)
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open("a") as f:
                f.write(a["line"].rstrip("\n") + "\n")
            return f"appended to {p}"
        raise ValueError(f"unknown tool {name}")


# ---------- messages ----------

def history_text(bot, day):
    """Both sides of the conversation on the days before `day`, oldest first, cut from the oldest end."""
    cfg, store = bot.cfg, bot.store
    end = dt.date.fromisoformat(day)
    cut = bot.store.state_get("history-cut", {}).get("time", "")
    lines = []
    for i in range(cfg.history_days - 1, 0, -1):
        d = (end - dt.timedelta(days=i)).isoformat()
        recs = [r for r in store.chat(d) if r["time"] >= cut]
        if recs:
            lines.append(f"## {d}")
            for r in recs:
                who = "Bot" if r["role"] == "assistant" else "Alejo"
                lines.append(f"[{r['time'][11:16]}] {who}: {r['text']}"
                             + (UNDELIVERED if r.get("delivered") is False else ""))
    text = "\n".join(lines)
    note = ""
    if len(text) > cfg.history_max_chars:
        text = text[-cfg.history_max_chars:]
        text = text[text.find("\n") + 1:]
        note = " (oldest messages cut for length)"
    return (f"<history days=\"{cfg.history_days - 1} before today\"{note}>\n" + (text or "No messages.")
            + "\n</history>")


def context_text(bot, t):
    parts = [f"Now: {t:%a %d %b %Y %H:%M} (Europe/London). Conversation day: {bot.store.day_of(t)}."]
    mem = bot.memory.render()
    if mem:
        parts += ["", "<memory>", mem, "</memory>"]
    jobs = bot.jobs.all()[-CONTEXT_JOBS:][::-1]
    if jobs:
        parts += ["", "# Opus jobs (latest first; one you start this turn appears from the next turn)"]
        for j in jobs:
            started = j["started"][5:16].replace("T", " ")
            parts.append(f"#{j['id']} {j['kind']} {j['name']}: {j['status']}, started {started}"
                         + (f", finished {j['finished'][11:16]}" if j.get("finished") else ""))
    for title, body in bot.context_sections(t):
        parts += ["", f"# {title}", body.strip() or "None."]
    return "\n".join(parts)


def build_messages(bot, t, text, channel, images=None):
    day = bot.store.day_of(t)
    cut = bot.store.state_get("history-cut", {}).get("time", "")
    turns = []
    for rec in bot.store.chat(day):
        if rec["time"] < cut:
            continue
        role = "assistant" if rec["role"] == "assistant" else "user"
        body = rec["text"] if role == "assistant" else f"[{rec.get('channel', 'telegram')} · {rec['time'][11:16]}] {rec['text']}"
        if rec.get("delivered") is False:
            body += UNDELIVERED
        if turns and turns[-1]["role"] == role:
            turns[-1]["content"][-1]["text"] += "\n\n" + body
        else:
            turns.append({"role": role, "content": [{"type": "text", "text": body}]})
    new = [*(images or []), {"type": "text", "text": f"[{channel} · {t:%H:%M}] {text}"}]
    if turns and turns[-1]["role"] == "user":
        turns[-1]["content"] += new
    else:
        turns.append({"role": "user", "content": new})
    head = [{"type": "text", "text": history_text(bot, day), "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": "<context>\n" + context_text(bot, t) + "\n</context>"}]
    if turns[0]["role"] == "user":
        turns[0]["content"][0:0] = head
    else:
        turns.insert(0, {"role": "user", "content": head})
    return turns


# ---------- tools ----------

def transcript(messages):
    """The turn's messages as plain text, for handing the conversation to a job."""
    out = []
    for m in messages:
        who = "Bot" if m["role"] == "assistant" else "Alejo and context"
        blocks = m["content"] if isinstance(m["content"], list) else [{"type": "text", "text": m["content"]}]
        for b in blocks:
            get = b.get if isinstance(b, dict) else (lambda k, b=b: getattr(b, k, None))
            kind = get("type")
            if kind == "text":
                out.append(f"[{who}]\n{get('text')}")
            elif kind == "image":
                out.append(f"[{who}] (an image he sent)")
            elif kind == "tool_use":
                out.append(f"[Bot tool call] {get('name')} {dumps(get('input'))}")
            elif kind == "tool_result":
                out.append(f"[Tool result] {str(get('content'))[:4000]}")
    return "\n\n".join(out)


class ToolRunner:
    """Runs one turn's tool calls. Bot tools may queue writes with defer(); they run after the reply is sent."""

    def __init__(self, bot, day):
        self.bot = bot
        self.day = day
        self.deferred = []
        self.used = []
        self.files = Files(bot.cfg) if bot.cfg.read_roots or bot.cfg.write_roots else None
        self.messages = []  # the turn's messages so far, including the reply that is calling tools

    def defer(self, fn):
        self.deferred.append(fn)

    def schemas(self):
        tools = [MEMORY_TOOL, SEARCH_TOOL, job_tool(list(self.bot.cfg.job_kinds))]
        if self.files:
            tools += FILE_TOOLS
        return tools + self.bot.tools()

    def run(self, name, args):
        self.used.append(name)
        b = self.bot
        if name == "memory":
            return b.memory.change(args.get("action"), args.get("section"), args.get("text"), args.get("match"))
        if name == "search_past":
            hits = b.store.search(args["query"])
            return "\n\n".join(hits) if hits else "no matches"
        if name == "start_job":
            kinds = ("research", "analysis", "task", "setup", *b.cfg.job_kinds)
            if args["kind"] not in kinds:
                raise ValueError(f"kind must be one of {kinds}")
            context = transcript(self.messages)
            self.defer(lambda: b.jobs.start(args["kind"], f"handed over: {args['slug']}", args["slug"], "chat",
                                            context=context))
            return "job queued; it starts as soon as this reply is sent"
        if self.files and name in {t["name"] for t in FILE_TOOLS}:
            return self.files.run(name, args)
        return b.run_tool(name, args, self)

    def apply(self):
        """Run the queued writes; returns the errors of any that failed (the others still run)."""
        errors = []
        for fn in self.deferred:
            try:
                fn()
            except Exception as e:
                errors.append(f"{type(e).__name__}: {e}")
        self.deferred = []
        return errors


# ---------- engine ----------

class ChatEngine:
    def __init__(self, bot, client):
        self.bot = bot
        self.client = client

    def system(self):
        return [{"type": "text", "text": (self.bot.cfg.bot_dir / "PROMPT.md").read_text(),
                 "cache_control": {"type": "ephemeral"}}]

    def reply(self, text, channel, t, on_text, images=None):
        """Run one turn. Calls on_text(full_text_so_far) as text streams in.
        Returns (reply_text, ToolRunner, usage dict)."""
        cfg = self.bot.cfg
        messages = build_messages(self.bot, t, text, channel, images)
        tools = ToolRunner(self.bot, self.bot.store.day_of(t))
        schemas = tools.schemas()
        parts, usage = [], {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
        for _ in range(MAX_TOOL_ROUNDS):
            with self.client.messages.stream(
                model=cfg.chat_model, max_tokens=16000, system=self.system(), tools=schemas,
                messages=messages, thinking={"type": "adaptive"},
                output_config={"effort": cfg.chat_effort}, cache_control={"type": "ephemeral"},
            ) as stream:
                current = ""
                for event in stream:
                    if event.type == "text":
                        current += event.text
                        on_text("\n\n".join(parts + [current]))
                msg = stream.get_final_message()
            u = msg.usage
            usage["input"] += u.input_tokens or 0
            usage["output"] += u.output_tokens or 0
            usage["cache_read"] += getattr(u, "cache_read_input_tokens", 0) or 0
            usage["cache_write"] += getattr(u, "cache_creation_input_tokens", 0) or 0
            if current.strip():
                parts.append(current.strip())
            if msg.stop_reason == "refusal":
                parts.append("(The model declined to continue this reply.)")
                break
            uses = [b for b in msg.content if b.type == "tool_use"]
            if not uses:
                break
            if msg.stop_reason == "max_tokens":
                raise RuntimeError("reply hit max_tokens during a tool call")
            results = []
            tools.messages = messages + [{"role": "assistant", "content": msg.content}]
            for b in uses:
                try:
                    out = tools.run(b.name, b.input if isinstance(b.input, dict) else {})
                    results.append({"type": "tool_result", "tool_use_id": b.id, "content": str(out)})
                except Exception as e:  # report bad input back to the model
                    results.append({"type": "tool_result", "tool_use_id": b.id, "content": str(e) or repr(e),
                                    "is_error": True})
            messages.append({"role": "assistant", "content": msg.content})
            messages.append({"role": "user", "content": results})
        return "\n\n".join(parts).strip(), tools, usage


# ---------- fake client for dry runs and tests ----------

class FakeAnthropic:
    """Mimics client.messages.stream. `script(messages, round)` returns a list of blocks:
    {"type": "text", "text": ...} or {"type": "tool_use", "name", "input"}."""

    def __init__(self, script=None, delay=0.0):
        self.script = script or (lambda messages, round_: [{"type": "text", "text": "(dry run) Noted."}])
        self.delay = delay
        self.requests = []
        self.messages = self

    def stream(self, **kw):
        self.requests.append(kw)
        round_ = sum(1 for m in kw["messages"] if m["role"] == "assistant" and isinstance(m["content"], list)
                     and any(getattr(b, "type", None) == "tool_use" for b in m["content"]))
        return _FakeStream(self.script(kw["messages"], round_), self.delay)


class _FakeStream:
    def __init__(self, blocks, delay):
        self.blocks = blocks
        self.delay = delay

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        for b in self.blocks:
            if b["type"] == "text":
                for word in b["text"].split(" "):
                    if self.delay:
                        time.sleep(self.delay)
                    yield SimpleNamespace(type="text", text=word + " ")

    def get_final_message(self):
        content, n = [], 0
        for b in self.blocks:
            if b["type"] == "text":
                content.append(SimpleNamespace(type="text", text=b["text"]))
            else:
                n += 1
                content.append(SimpleNamespace(type="tool_use", id=f"tu_{n}", name=b["name"], input=b["input"]))
        stop = "tool_use" if any(c.type == "tool_use" for c in content) else "end_turn"
        return SimpleNamespace(content=content, stop_reason=stop,
                               usage=SimpleNamespace(input_tokens=100, output_tokens=20,
                                                     cache_read_input_tokens=80, cache_creation_input_tokens=0))


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False)
