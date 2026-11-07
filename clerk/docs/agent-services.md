# Services the agents act on

How the `agent` user's runs (desk pipeline, mail assistant, errands, delegated sessions)
reach each outside service. Every service needs a route that keeps working without anyone
logging in again: a broker route or claude.ai connector where the service has an API,
otherwise Alejo's Chrome with a login he keeps. A password in 1Password is not a route:
agents never type passwords into login forms, and runs don't get the 1Password token.

When a run needs a service that isn't here, or whose route fails (logged out, token
rejected), it logs a friction instead of working around it, and the fix adds or repairs
the row here.

| Service | Route | Notes |
|---|---|---|
| GitHub | broker: `gh` (socket), git over the `github` HTTP route | `gh` must resolve to `~/.local/bin/gh`; the job units put `~/.local/bin` first on PATH. The broker itself uses `/usr/bin/gh` as `alejo`, so keep that installed. |
| Google (Gmail, Calendar, Drive, Docs) | broker: `gog -a <account>`; claude.ai connectors | Accounts `you@gmail.com` and `you@work.example`. Files passed to gog go in `/srv/agent-share`. |
| Slack | broker routes `slack-bot`, `slack-team`, `slack-work`; claude.ai connector | Browser-session routes read only; the bot posts only as the bot. |
| Granola | broker route `granola`; claude.ai connector | |
| Signal | `signal-cli` 0.14.9 (`~/.local/bin`) as a linked device of Alejo's account, **read only**; `signal-receive.timer` appends new messages every 15 min to `~/.local/share/signal-archive/messages-YYYY-MM.jsonl` | Set up 2 Nov 2026; live once Alejo runs `ssh agent-server 'sudo -iu agent /home/agent/work/clerk/signal/link'` and scans the code. Only messages from linking on: earlier history stays on his phone and Mac. Agents never send with it. The data in `~/.local/share/signal-cli/` is the account's keys. See [signal/](../signal/). |
| WhatsApp | Baileys 6.7.24 linked device of Alejo's account, **read only**; `whatsapp-receive.timer` appends new messages every 15 min to `~/.local/share/whatsapp-archive/messages-YYYY-MM.jsonl` | Set up 2 Nov 2026; live once Alejo runs `ssh agent-server 'sudo -iu agent /home/agent/work/clerk/whatsapp/link'` and scans the code. Linking brings the recent history WhatsApp gives new devices. Agents never send with it. `~/.local/share/whatsapp-cli/` is the account's keys. See [whatsapp/](../whatsapp/). |
| Telegram | Telethon 1.45.0 user session on Alejo's account, **read only**; `telegram-receive.timer` appends new messages every 15 min to `~/.local/share/telegram-archive/messages-YYYY-MM.jsonl` | Set up 2 Nov 2026; live once Alejo makes an app at my.telegram.org and runs `ssh -t agent-server 'sudo -iu agent /home/agent/work/clerk/telegram/link'`. First run takes 30 days of history. Agents never send with it. `~/.local/share/telegram-cli/` is a full login. See [telegram/](../telegram/). |
| Telegram (on demand) | broker: `tg` (socket), read commands only | [telegram-cli](/Users/you/best/projects/2026-11-05-telegram-cli/AGENTS.md), set up 5 Nov 2026: reads chats, messages and search live, without the archive timer. Its API app's keys are in `server-agents` item `Telegram API (tg cli)`; the archive's link step can use them instead of a new app. |
| Anthropic API | broker route `anthropic` | |
| Netlify | claude.ai connector | |
| Supabase | claude.ai connector | |
| Fathom, Wispr Flow | claude.ai connectors | read only |
| Vercel | **none lasting**: Chrome login only | Add a `vercel` broker route (below). Until then, runs can act only while Chrome happens to be logged in. |
| Shops and accounts with no API (grocery shop, phone provider, bank) | Alejo's Chrome | Alejo keeps these logged in; agents stop before paying or ordering. |

## Copies on Alejo's Mac

`mac/mirror-archives`, run every 15 minutes by the Mac's launchd job
`com.you.clerk.mirror-archives` (plist in `mac/`, installed in
`~/Library/LaunchAgents/`), copies the server's Signal and WhatsApp archives to the same
paths on the Mac: `~/.local/share/signal-archive/` and `~/.local/share/whatsapp-archive/`.
Log: `~/Library/Logs/clerk-mirror-archives.log`.

## Adding a broker route

Create an access token in the service, save it to a 1Password item in the `server-agents`
vault, add a route to [routes.json](/Users/you/best/stash/server/server/agent-broker/routes.json) whose header
embeds `{op://server-agents/<item id>/credential}`, deploy, and restart
`agent-broker.service` as `alejo`. The broker reads every route's secret at start-up and
won't start if one is missing, so add the item before the route.

For Vercel (token from https://vercel.com/account/tokens, scoped to the team that owns the
projects):

```json
"vercel": {
  "upstream": "https://api.vercel.com",
  "headers": {"Authorization": "Bearer {op://server-agents/<item id>/credential}"}
}
```

Agents then call `http://127.0.0.1:8790/vercel/v9/projects/<name>` and so on.
