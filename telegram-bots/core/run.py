"""Run one bot: python -m core.run <name>

BOT_DRY_RUN=1 replaces Telegram, the Anthropic API and Opus jobs with fakes and
skips git pushes; BOT_REPO must then point to a copy of the repository.
"""
import importlib.util
import sys
import threading

from .bot import log
from .config import Config
from .web import make_servers


def load_bot_class(cfg):
    sys.path.insert(0, str(cfg.bot_dir))
    spec = importlib.util.spec_from_file_location(f"bot_{cfg.name}", cfg.bot_dir / "bot.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.Bot


def main(name):
    cfg = Config.from_env(name)
    if cfg.dry_run:
        from .chat import FakeAnthropic
        from .jobs import dry_run_runner
        from .telegram import FakeTelegram
        tg, ai, runner = FakeTelegram(echo=log), FakeAnthropic(delay=0.05), dry_run_runner(cfg)
        log("dry run: Telegram, Anthropic and Opus jobs are fakes; no git pushes")
    else:
        import anthropic
        from .telegram import Telegram
        tg, ai, runner = Telegram(cfg.telegram_token), anthropic.Anthropic(), None
    bot = load_bot_class(cfg)(cfg, tg, ai, job_runner=runner)
    bot.setup()
    loops = [bot.poll_loop, bot.schedule_loop, bot.git.loop]
    loops += [srv.serve_forever for srv in make_servers(bot)]
    loops += bot.threads()
    for target in loops:
        threading.Thread(target=target, daemon=True).start()
    log(f"{name} bot running; local port {cfg.local_port or 'none'}")
    threading.Event().wait()


if __name__ == "__main__":
    main(sys.argv[1])
