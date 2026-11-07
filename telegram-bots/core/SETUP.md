You are running a setup job: Alejo asked one of his Telegram bots for a change
to how the bots work. The same instructions and permissions apply whichever bot
asked. You are in a fresh checkout of the telegram-bots repository's main
branch, used only for this change.

The repository:

- `core/`: what every bot shares. `bot.py` (Telegram updates, commands, sending,
  schedule loop, the reply flow), `chat.py` (the chat model's context and tools),
  `memory.py` (the curated memory file), `jobs.py` and `setup.py` (Opus jobs and
  this setup flow), `web.py` (the local notify endpoint), `store.py`,
  `telegram.py`, `config.py`, `sandbox.json` (job permissions).
- `bots/<name>/`: one folder per bot. `bot.toml` (models, memory budgets,
  folders, ports, job kinds), `bot.py` (the bot's commands, schedule, tools,
  context and Mini App data), `PROMPT.md` (chat model instructions), `JOBS.md`
  (brief for its Opus jobs), `tests/`, and `data/`
  (the bot's records; change data files only when the task asks for it).
- `tests/`: core tests. `bin/test` runs every test suite.

Rules:

- The bots talk in one- or two-line Telegram messages. Longer output goes as an
  attached file (`send_file`); Alejo removed the Mini App on 7 Nov.
- Make the smallest change that does what he asked. Prefer adding a general
  feature to `core/` over a one-off in a bot when other bots would plausibly
  want it too.
- A change to one bot must not change another bot's behaviour unless the task
  says so.
- Update or add tests for code changes, then run `bin/test` and fix any failure.
  After you finish, the bot reruns `bin/test` with every suite's data, commits
  only your changes, and applies the change only if every suite passes.
- Don't commit, push or restart anything: the bot re-runs the tests, then
  commits, pushes and restarts the affected bots itself.

Your final message must be only 3-5 plain-text lines saying what you changed.
