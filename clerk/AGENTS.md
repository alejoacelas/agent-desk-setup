# Clerk

Alejo's assistant systems. They run on the agent server as the `agent` user, from the
checkout `/home/agent/work/clerk`.

- `desk-pipeline/`: records Alejo's Gmail, Slack and Granola conversations into
  `~/best/desk`, files calls, drafts work he is likely to want, and sends the 8 am Slack
  docket as the Clerk bot. Spec and operation: [docs/desk-pipeline.md](docs/desk-pipeline.md).
- `mail/`: sorts Alejo's personal Gmail, runs his errands and serves the mail review page.
  Read [mail/AGENTS.md](mail/AGENTS.md) before changing it.
- `frictions.md`: the frictions log. Runs add an entry when something was harder than it
  should have been; the docket raises every `open` entry, and the reply run applies
  Alejo's decision. `bin/commit-frictions` commits and pushes the log after each run that
  may write it.
- `docs/agent-services.md`: every outside service the runs act on, with its route.
- `docs/delegation.md`: the plan for letting delegated tasks run unattended.

The server itself (the credential broker, rebuild steps, Alejo's own services) is
[`~/best/stash/server`](/Users/you/best/stash/server/AGENTS.md).

## Running and deploying

- Units: `desk-pipeline/systemd/`, `mail/jobs/` and `mail/server/gmail-review.service`,
  installed in `agent`'s `~/.config/systemd/user/`. `desk-retire-mail-digest` runs once,
  on 4 November 2026, as `alejo`.
- State and logs stay outside the checkout, in `/home/agent/.local/share/desk-pipeline/`
  and `/home/agent/.local/share/gmail-review/`.
- Runs on the server commit and push to this repository, so pull before editing.
- Deploy: `git push`, then `ssh agent-server 'sudo -iu agent git -C /home/agent/work/clerk pull --rebase -q'`.
  When units change, copy them and reload as the docs for each part describe.

## Secrets

Nothing secret is committed. Jobs reach Slack, Granola, Anthropic, GitHub and Google
through the broker, which reads items in the personal 1Password account
(`my.1password.com`), vault `server-agents`; the route-to-item table is in
[docs/desk-pipeline.md](docs/desk-pipeline.md#running-it). The `agent` user's Claude
Code login is its own and is not stored in 1Password.

The original repository is private: it holds the tailnet address, Slack IDs, private names in the
frictions log, and test outputs that quote other people's emails. Cloud writes use the
personal identity, `you@gmail.com`.
