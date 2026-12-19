# Clerk

Alejo's assistant systems. They run on the agent server as the `agent` user, from the
checkout `/home/agent/work/clerk`.

- `desk-pipeline/`: records Alejo's Gmail, Slack and Granola conversations into
  `~/best/systems/desk`, files calls, drafts work he is likely to want, and publishes the 8 am
  docket on the docket page, his only way in: its actions and its / message box start the
  reply runs, whose answers and alerts show on the page. Its one Slack message is a direct message to Alejo when a call
  recorded to share has a doc waiting for his review, which he asked for. The
  reply runs can't send to other people; the page hands such work to the `deputy` user by
  opening the deputy runner's confirm panel, and must never be able to start a deputy run
  by itself. Spec and operation: [docs/desk-pipeline.md](docs/desk-pipeline.md).
  The docket's organizing principle: easy to skim and review, focused on quick actions.
  Anything that isn't (explanations, run reports, his own message echoed back) shows only
  when he clicks for it, or goes to a full Claude Code or Codex session. The main page shows
  only the entries and the count line above them; anything that needs him becomes an entry.
- `mail/`: sorts Alejo's personal Gmail and runs his errands. Read
  [mail/AGENTS.md](mail/AGENTS.md) before changing it.
- `frictions.md`: the frictions log. Runs add an entry when something was harder than it
  should have been; the docket raises every `open` entry, and the reply run applies
  Alejo's decision. `bin/commit-frictions` commits and pushes the log after each run that
  may write it.
- `docs/capabilities.md`: the one list of what the agents can do (broker routes and
  commands, connectors, Chrome, the Mac, the deputy, copies of Alejo's data, file tools),
  each with how to use it and how to check it works now. Briefs and docs link to its rows
  and never restate them; `desk-pipeline/tests/test_capabilities.py` fails when a brief
  names a tool or route it doesn't list. When you add a tool or route, add its row.

Two kinds of fact are kept apart, because both went wrong when mixed:

- **State** (is it set up, working, sent, done) is never written down as a fact. It is
  checked where it lives. `desk-pipeline/live.py` checks every capability at once, and the
  docket and reply runs get its output in their context. Something that waits on a
  condition carries the check itself: `until:` on a friction or a desk item
  (`desk-pipeline/until.py`), which the docket job runs before each docket, closing the
  entry when it passes.
- **Knowledge** (what exists and how to use it) lives in one place, `docs/capabilities.md`
  for capabilities and the job briefs for what each job does, and every other file links
  there. What holds for every run on the server is `agent`'s `~/.claude/CLAUDE.md`
  (source: `server/server/agent-claude.md`).

The server itself (the credential broker, rebuild steps, Alejo's own services) is
[`~/best/systems/server`](/Users/alejo/best/systems/server/AGENTS.md).

## Running and deploying

- Units: `desk-pipeline/systemd/` and `mail/jobs/`, installed in `agent`'s
  `~/.config/systemd/user/`.
- State and logs stay outside the checkout, in `/home/agent/.local/share/desk-pipeline/`
  and `/home/agent/.local/share/gmail-review/`.
- Runs on the server commit and push to this repository, so pull before editing.
- After changing `desk-pipeline/docket.html` (or its tests), run `desk-pipeline/tests/run_browser_tests.sh`
  before committing, on the server or a Mac. It runs every `tests/test_*_browser.py` with `uv` and
  Playwright and fails, never skips, when either is missing. A JavaScript syntax check is not enough.
- Deploy: `git push`, then `ssh agent-server 'sudo -iu agent git -C /home/agent/work/clerk pull --rebase -q'`.
  When units change, copy them and reload as the docs for each part describe.

## Secrets

Nothing secret is committed. Jobs reach Slack, Granola, Anthropic, GitHub and Google
through the broker, which reads items in the personal 1Password account
(`my.1password.com`), vault `server-agents`; the route-to-item table is in
[docs/desk-pipeline.md](docs/desk-pipeline.md#running-it). The `agent` user's Claude
Code login is its own and is not stored in 1Password.

The repository is private: it holds the tailnet address, Slack IDs, private names in the
frictions log, and test outputs that quote other people's emails. Cloud writes use the
personal identity, `you@example.com`.
