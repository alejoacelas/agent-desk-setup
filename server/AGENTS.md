# Agent server

Alejo's Hetzner server, where AI workers (Claude Code, Codex) run delegated tasks and his
recurring systems run unattended. This repository holds the server's own setup: the
rebuild scripts (`server/bootstrap.sh`, `server/cloud-init.yaml`), the credential broker
(`server/agent-broker/`) and [docs/setup.md](docs/setup.md), which records the server's
current state, every service it runs and where each one's source lives.

- [Clerk](/Users/alejo/best/systems/clerk/AGENTS.md): the desk pipeline and mail
  assistant, run as the `agent` user.
- [Find](/Users/alejo/best/systems/projects/2026-09-26-search/AGENTS.md): the Wikipedia search
  prototype.
- Clerk's read-only Signal and WhatsApp receivers, which archive Alejo's messages as linked
  devices ([capabilities](/Users/alejo/best/systems/clerk/docs/capabilities.md#signal-and-whatsapp-linked-devices)).

Visibility: private, because it holds the tailnet address and private service names.
Use the personal identity (`you@example.com`) for cloud writes. Record secrets only
as 1Password references (account, vault, item, field); never commit tokens or WhatsApp data.

Run agent work as the `agent` user (`sudo -iu agent`), never as `alejo`. It reaches
Alejo's GitHub and Google accounts through the credential broker and never holds the
tokens; see [Agent user](docs/setup.md#agent-user). After changing the broker, copy
`server/agent-broker/` to `~/.local/lib/agent-broker/` on the server and restart
`agent-broker.service` as `alejo`.

The server's `OP_SERVICE_ACCOUNT_TOKEN` is in personal 1Password account
`my.1password.com`, vault `Personal`, item `<item title>`,
field `credential`. It grants read-only access to `server-agents`. Use
`~/.local/bin/op-agent` for unattended retrieval and injection; see `docs/setup.md`.

`.env` holds `HCLOUD_TOKEN`, the Hetzner Cloud API token: personal 1Password account
`my.1password.com`, vault `Personal`, item `<item title>`, field `credential`.
`.env.tpl` injects it with `op inject`.
