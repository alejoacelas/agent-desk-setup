"""Files every bot keeps.

In bots/<name>/data/ (committed in batches by gitsync):
  chats/<day>.jsonl   the day's conversation, both sides
  latency.jsonl       one line per chat reply or job: speed, tokens, errors
  memory.md           the chat model's curated memory (see memory.py)
  reports/            job reports, with charts as <report>-1.png and so on
In the state directory (not committed): Telegram offset, run-once markers,
jobs, the pinned message and anything else a bot keeps with state_get/state_set.
"""
import datetime as dt
import fcntl
import json
import re
import threading

from .config import now


class SharedLock:
    """A thread lock that, once `path` is set, also holds a file lock shared by every bot process.
    Every bot runs from the same checkout: data writes and git commands take this lock, so one bot's
    commit or rebase never runs while another bot is writing a data file. Re-entrant within a thread."""

    def __init__(self):
        self._thread = threading.RLock()
        self._depth = 0
        self._file = None
        self.path = None

    def __enter__(self):
        self._thread.acquire()
        self._depth += 1
        if self._depth == 1 and self.path:
            self._file = open(self.path, "w")
            fcntl.flock(self._file, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        self._depth -= 1
        if self._depth == 0 and self._file:
            fcntl.flock(self._file, fcntl.LOCK_UN)
            self._file.close()
            self._file = None
        self._thread.release()
        return False


lock = SharedLock()


def read_json(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def write_json(path, obj):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


def append_jsonl(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def read_jsonl(path):
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


class Store:
    def __init__(self, cfg):
        self.cfg = cfg
        self.d = cfg.data
        for sub in ("chats", "reports"):
            (self.d / sub).mkdir(parents=True, exist_ok=True)
        cfg.state_dir.mkdir(parents=True, exist_ok=True)
        if (cfg.repo / ".git").is_dir() and not cfg.dry_run:
            lock.path = cfg.repo / ".git" / "telegram-bots.lock"

    def day_of(self, t=None):
        """The conversation day: messages before day_starts_hour belong to the previous day."""
        return ((t or now()) - dt.timedelta(hours=self.cfg.day_starts_hour)).date().isoformat()

    # ---------- state directory ----------

    def state_get(self, name, default=None):
        return read_json(self.cfg.state_dir / f"{name}.json", default)

    def state_set(self, name, obj):
        with lock:
            write_json(self.cfg.state_dir / f"{name}.json", obj)

    # ---------- chats ----------

    def chat_path(self, day):
        return self.d / "chats" / f"{day}.jsonl"

    def chat(self, day):
        return read_jsonl(self.chat_path(day))

    def add_chat(self, day, role, text, channel="telegram", **extra):
        with lock:
            append_jsonl(self.chat_path(day), {"time": now().isoformat(timespec="seconds"), "role": role,
                                               "channel": channel, "text": text, **extra})

    # ---------- latency ----------

    def log_latency(self, rec):
        with lock:
            append_jsonl(self.d / "latency.jsonl", rec)

    def latencies(self):
        return read_jsonl(self.d / "latency.jsonl")

    # ---------- reports ----------

    def reports(self):
        return sorted((self.d / "reports").glob("*.md"))

    # ---------- search ----------

    def search(self, query, limit=12):
        """Paragraphs or lines from past chats and the bot's search_files that contain every query word."""
        words = [w.lower() for w in re.findall(r"\w+", query) if len(w) > 2]
        if not words:
            return []
        hits = []
        sources = [self.cfg.bot_dir / f for f in self.cfg.search_files]
        sources += sorted((self.d / "chats").glob("*.jsonl"))
        for path in sources:
            if not path.exists():
                continue
            text = path.read_text()
            chunks = text.split("\n- ") if path.suffix == ".md" else text.splitlines()
            for chunk in chunks:
                if all(w in chunk.lower() for w in words):
                    hits.append(f"[{path.name}] {chunk.strip()[:800]}")
        return hits[-limit:]


def latency_summary(store, days=14):
    """Median seconds from receiving a message to first visible text and to the sent reply, per model."""
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    by = {}
    for r in store.latencies():
        if r.get("error") or r.get("day", "") < since:
            continue
        by.setdefault(r["model"], []).append(r)

    def med(rs, key):
        vals = sorted(r[key] for r in rs if r.get(key) is not None)
        return vals[len(vals) // 2] if vals else None

    lines = []
    for model, rs in sorted(by.items()):
        first, done = med(rs, "first_visible_s"), med(rs, "done_s")
        parts = [f"{model}: {len(rs)} {'jobs' if 'claude -p' in model else 'replies'}"]
        if first is not None:
            parts.append(f"first text {first:.1f} s")
        if done is not None:
            parts.append(f"done {done:.0f} s" if done >= 60 else f"done {done:.1f} s")
        lines.append(", ".join(parts) + (" (medians)" if len(parts) > 1 else ""))
    return lines
