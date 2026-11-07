# Telegram bots

Personal Telegram bots on a shared `core/` (see the docstring of `core/bot.py` for the hooks a
bot fills in, and `core/SETUP.md` for the setup flow, where a bot edits its own code in a
worktree, runs `bin/test`, then commits and restarts). Only Telos is included here.

Telos (`bots/telos/`) skips the chat model and jobs: each message goes to `claude -p`, run
through sudo as the server's `agent` user from its home folder, resuming one session until
`/new`. Files go through `/srv/agent-share/telos/` (`inbox/`, `outbox/`); a line
`[send /path]` in the answer attaches that file. The prompt it appends is
`bots/telos/PROMPT.md`.

Run as a systemd user service (`systemd/telegram-bot@.service`), Python in `.venv`
(`pip install -r requirements.txt`), secrets from `bots/<name>/.env.tpl` through
`op run`. Tests: `.venv/bin/python bin/test`.
