"""Bot settings: bots/<name>/bot.toml, overridden by the environment.

Tests and dry runs build a Config with temporary paths instead.
"""
import datetime as dt
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parents[1]
TZ = ZoneInfo("Europe/London")
OPUS = "claude-opus-5-5"
OWNER_ID = int(os.environ.get("TELEGRAM_OWNER_ID", "123456789"))  # your Telegram user ID, which is also your private chat with each bot


def now():
    return dt.datetime.now(TZ)


def expand(p):
    return Path(os.path.expanduser(str(p)))


@dataclass
class Config:
    name: str
    repo: Path = REPO
    state_dir: Path = None          # not committed: offsets, markers, jobs, raw inputs
    telegram_token: str = ""
    chat_id: int = OWNER_ID
    # Chat level: the same model and effort for every bot
    chat_model: str = OPUS
    chat_effort: str = "low"
    history_days: int = 14          # days of earlier conversation the chat model sees
    history_max_chars: int = 60_000
    day_starts_hour: int = 4        # messages before this hour belong to the previous day
    memory_sections: dict = field(default_factory=dict)   # heading -> character budget
    memory_locked: list = field(default_factory=list)     # headings only setup jobs change
    read_roots: list = field(default_factory=list)        # extra folders the chat model may read
    write_roots: list = field(default_factory=list)       # extra folders the chat model may write
    search_files: list = field(default_factory=list)      # data files search_past looks through
    # Job level
    job_kinds: dict = field(default_factory=dict)         # bot-specific kinds: name -> instructions
    share_with_jobs_of: list = field(default_factory=list)  # other bots whose jobs may read this bot's data
    # Web
    local_port: int = 0             # 127.0.0.1 only: POST /notify and /message from other services
    # Running
    dry_run: bool = False
    git_interval_min: int = 30
    claude_bin: str = str(Path.home() / ".local/bin/claude")
    extra: dict = field(default_factory=dict)             # [extra] table: bot-specific settings

    def __post_init__(self):
        self.repo = Path(self.repo)
        if self.state_dir is None:
            self.state_dir = Path.home() / ".local/state/telegram-bots" / self.name
        self.state_dir = Path(self.state_dir)
        self.read_roots = [expand(p) for p in self.read_roots]
        self.write_roots = [expand(p) for p in self.write_roots]

    @property
    def bot_dir(self):
        return self.repo / "bots" / self.name

    @property
    def data(self):
        return self.bot_dir / "data"

    @property
    def python(self):
        return str(self.repo / ".venv/bin/python")

    @classmethod
    def load(cls, name, repo=REPO, **over):
        raw = tomllib.loads((Path(repo) / "bots" / name / "bot.toml").read_text())
        chat, jobs, web = raw.pop("chat", {}), raw.pop("jobs", {}), raw.pop("web", {})
        kw = dict(name=name, repo=repo, extra=raw.pop("extra", {}))
        kw.update(chat)
        if "kinds" in jobs:
            kw["job_kinds"] = jobs["kinds"]
        if "share_with_jobs_of" in jobs:
            kw["share_with_jobs_of"] = jobs["share_with_jobs_of"]
        kw.update(web)
        kw.update(over)
        return cls(**kw)

    @classmethod
    def from_env(cls, name):
        dry = os.environ.get("BOT_DRY_RUN") == "1"
        repo = Path(os.environ.get("BOT_REPO", REPO))
        if dry and "BOT_REPO" not in os.environ:
            raise SystemExit("Dry runs write data files: set BOT_REPO to a copy of the repository")
        over = {"dry_run": dry, "telegram_token": os.environ.get("TELEGRAM_BOT_TOKEN", "")}
        for env, key, conv in (("BOT_STATE_DIR", "state_dir", Path), ("LOCAL_PORT", "local_port", int),
                               ("GIT_INTERVAL_MIN", "git_interval_min", int), ("CLAUDE_BIN", "claude_bin", str)):
            if env in os.environ:
                over[key] = conv(os.environ[env])
        c = cls.load(name, repo, **over)
        if not dry and not c.telegram_token:
            raise SystemExit("TELEGRAM_BOT_TOKEN is not set (or set BOT_DRY_RUN=1)")
        if not dry and not os.environ.get("ANTHROPIC_API_KEY"):
            raise SystemExit("ANTHROPIC_API_KEY is not set (or set BOT_DRY_RUN=1)")
        c.state_dir.mkdir(parents=True, exist_ok=True)
        return c


def all_bots(repo=REPO):
    return sorted(p.parent.name for p in (Path(repo) / "bots").glob("*/bot.toml"))
