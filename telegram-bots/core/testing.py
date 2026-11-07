"""Helpers for tests: a throwaway copy of the repository and a bot with Telegram, Anthropic and jobs faked."""
import datetime as dt
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .chat import FakeAnthropic
from .config import OWNER_ID, REPO, TZ, Config
from .telegram import FakeTelegram

CHAT = OWNER_ID
SKIP = shutil.ignore_patterns("chats", "latency.jsonl", "days.jsonl", "reports", "pages", "android", "mac",
                              "tests", "__pycache__", ".venv", "*.png")


def make_repo(*bots, src=REPO):
    """A temporary repository with core/'s non-code files and the named bots' folders (without their logs)."""
    root = Path(tempfile.mkdtemp()) / "repo"
    (root / "core").mkdir(parents=True)
    for name in ("SETUP.md", "sandbox.json"):
        shutil.copy(src / "core" / name, root / "core" / name)
    shutil.copy(src / ".gitignore", root / ".gitignore")
    for b in bots:
        shutil.copytree(src / "bots" / b, root / "bots" / b, ignore=SKIP)
    return root


def load_bot_module(name, repo=REPO):
    d = Path(repo) / "bots" / name
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))
    spec = importlib.util.spec_from_file_location(f"bot_{name}", d / "bot.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_bot(name, script=None, runner=None, bot_class=None, repo=None, **cfg):
    """(bot, fake Telegram, fake Anthropic) for bots/<name>, running on a temporary copy."""
    root = repo or make_repo(name)
    c = Config.load(name, root, state_dir=root.parent / f"state-{name}", telegram_token="123:abc",
                    dry_run=True, **cfg)
    c.state_dir.mkdir(exist_ok=True)
    tg, ai = FakeTelegram(), FakeAnthropic(script)
    runner = runner or (lambda prompt, cwd: "summary line 1\nline 2\nline 3")
    cls = bot_class or load_bot_module(name).Bot
    return cls(c, tg, ai, logger=lambda *a: None, job_runner=runner), tg, ai


def at(y, mo, d, h, mi=0):
    return dt.datetime(y, mo, d, h, mi, tzinfo=TZ)


def tap(b, data, mid=5):
    b.handle_update({"callback_query": {"id": "cb", "from": {"id": CHAT}, "data": data,
                                        "message": {"message_id": mid}}})


def sent(tg):
    """Messages sent, documents included (their caption as "text")."""
    out = []
    for m, p in tg.calls:
        if m == "sendMessage":
            out.append(p)
        elif m in ("sendDocument", "sendPhoto"):
            out.append({**p, "text": p.get("caption") or "", "method": m})
    return out


def last_reply(tg):
    return (sent(tg) or [None])[-1]


def wait_for(pred, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.02)
    return False


def git(cwd, *args):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def make_git_repo(root):
    """Turn a temporary repository into a git checkout with a local bare remote."""
    remote = root.parent / "remote.git"
    git(root.parent, "init", "-q", "--bare", "-b", "main", str(remote))
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "t@t")
    git(root, "config", "user.name", "t")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "init")
    git(root, "remote", "add", "origin", str(remote))
    git(root, "push", "-q", "-u", "origin", "main")
    return remote
