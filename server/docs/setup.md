# Server setup

Current state of the agent server and how to rebuild it.

## Server

- Hetzner Cloud project `agent-server`, personal account (`you@example.com`).
- Server `agent-server`: CX33 (4 x86 vCPU, 8 GB RAM, 80 GB disk), Nuremberg,
  Ubuntu 24.04, backups on. [amount]/month plus backups.
- Volume `canon`: 100 GB, about [amount]/month (not covered by server backups), mounted at
  `/mnt/HC_Volume_<id>` (fstab, `nofail`) with `/mnt/canon` pointing to it. It holds the
  canon library's data; see [canon](/Users/alejo/best/personal/canon/AGENTS.md).
- Hetzner firewall `agent-server` allows inbound Tailscale (41641/udp) only, so SSH
  is reachable only over Tailscale. `ufw` on the server does the same (allow
  `tailscale0` and 41641/udp), in case the Hetzner firewall is ever detached.
- Unattended upgrades also cover tailscale, gh, nodejs and 1password-cli, and
  reboot at 04:30 UTC when an update needs it (`/etc/apt/apt.conf.d/52agent-server`).
- SSH as `alejo` with OpenSSH key login. `~/.ssh/authorized_keys` holds both Macs'
  `~/.ssh/id_ed25519` keys (Hetzner key `alejo-mac` is the main Mac's). Root login
  and password login are disabled. Tailscale SSH is off (`tailscale set --ssh=false`).

Why this size: in September 2026 Hetzner's ARM (CAX) plans and the larger CX plans
were sold out in every location, and the June 2026 price rise made the CPX plans
2.4–2.75x more expensive. The CX33 was the only in-stock plan at the cost-optimised
price. Resize in place within the CX family (`hcloud server change-type`) when a
larger one is back in stock; keep the disk size to stay able to downgrade.
Check real availability with the `locations[].available` field of
`GET /v1/server_types`; the datacenter listing is deprecated and wrong.

## Secrets

| Variable | Where it lives | Used for |
|---|---|---|
| `HCLOUD_TOKEN` | 1Password `my.1password.com` › Personal › `<item title>` › `credential` | `hcloud` on the Mac |
| `OP_SERVICE_ACCOUNT_TOKEN` | 1Password `my.1password.com` › Personal › `<item title>` › `credential` | `op` on the server |

Rebuild the Mac's `.env` with `op inject --account my.1password.com -i .env.tpl -o .env`.
On the server the service-account token is in `~/.config/agent-server/op.env`
(mode 600). It can read only the 1Password vault `server-agents`; copy an item
into that vault to make it available to agents.

The existing server vault was renamed from `agent-server`; its token remains valid.
The Mac has a separate read-only service account for `mac-agents`, also in the
personal 1Password account.

Agent-vault items are copies of approved items in `Personal`, preserving existing
`op://Personal/...` references. Copies do not synchronize: when rotating a
credential, update the original and each approved agent-vault copy. Copied items
carry an `agent-copy-source/<original-item-id>` tag for matching, including when
two originals have the same title. Use item IDs in secret references for those
ambiguous titles. Keep inventories containing private item names off this repository.

Use `~/.local/bin/op-agent` on the server or `~/best/systems/dotfiles/bin/op-agent` on the
Mac. It loads the machine’s service-account token and forwards arguments to `op`.
For example, `op-agent run --env-file .env.tpl -- your-command` injects references
to that machine’s agent vault without approval prompts. Ordinary `op` on the Mac
retains its interactive authentication for other vaults.

The Mac token is stored in `~/.config/mac-agents/.env` (mode 600, directory 700).
Rebuild it from `my.1password.com` › `Personal` ›
`<item title>` › `credential`, assigning the value to
`OP_SERVICE_ACCOUNT_TOKEN`. Keep both bootstrap tokens outside the agent vaults.
The helper source is `~/best/systems/dotfiles/bin/op-agent`; copy it to the server’s
`~/.local/bin/op-agent` when rebuilding.

## Agent user

Agent work on the server runs as the Unix user `agent`, not `alejo`: the mail
jobs, and any Claude Code or Codex session started for
delegated work (`ssh agent-server`, then `sudo -iu agent`). It has no sudo and can't read `/home/alejo` (mode 750), so it can't read Alejo's tokens: the
1Password service-account token, the GitHub token, gog's keyring, Claude's
login, or other services' environments. `agent` has its own Claude Code login
to the same claude.ai account (connectors and the Chrome relay come with it),
lingering enabled for its user services, and git commits as Alejandro Acelas.
Codex isn't signed in for `agent`.

What holds for every run of `agent` (who it acts for, what it may not do, where state is
checked) is [server/agent-claude.md](../server/agent-claude.md), linked as
`/home/agent/.claude/CLAUDE.md` so a `git pull` updates it. What `agent` can reach and
how, one row per capability with its check, is clerk's
[capabilities.md](/Users/alejo/best/systems/clerk/docs/capabilities.md); this file keeps
only how the server enforces it.

The credential broker, [server/agent-broker](../server/agent-broker/broker.py),
runs as `alejo` (`agent-broker.service`, installed in
`~/.local/lib/agent-broker/`) and acts for `agent` without handing over
secrets:

- `gh`, `gog`, `tg` and `svc` in `agent`'s `~/.local/bin` are
  [client.py](../server/agent-broker/client.py), which sends the command over
  `/srv/agent-broker/broker.sock`. It forwards stdin only when stdin is a file or
  already has data (an agent's shell leaves a pipe open that never ends), and
  gives up after `AGENT_BROKER_TIMEOUT` seconds (default 120) with a message
  instead of hanging. The broker runs it as `alejo` from an empty
  folder and refuses `gh`'s `auth`, `config`, `alias`, `extension` (`ext`),
  `ssh-key`, `gpg-key` and `codespace` (`cs`), `gog`'s `auth`, `config`, `login`
  and `logout`, `--access-token`, `--home`, and any file path outside `/srv/agent-share`
  (`alejo:agent`, mode 2770), the folder for files passed between them.
  `tg` reads Alejo's Telegram account through
  [telegram-cli](/Users/alejo/best/systems/agent-tools/telegram/cli/AGENTS.md) (checkout
  `~/work/telegram-cli`, linked as `alejo`'s `~/.local/bin/tg`); the broker allows only its
  read commands and refuses `--write`.
  `svc status|restart|logs <unit> [lines]` runs fixed `systemctl --user` and
  `journalctl --user` calls on the `alejo` units agents maintain (the broker's
  `SERVICES`: the Telegram bots, daily-plans, search, modbot, reader-telemetry,
  book-requests, day-timeline; the broker itself is status and logs only), and
  `svc state <unit> [path]` lists or prints files in that unit's state folder
  (`STATE`: `~/.local/state/telegram-bots/` for `telegram-bot@*`). Add a unit to
  both lists when agents start maintaining it.
  Share files the command names are copied into a folder only `alejo` can
  open, and new or changed ones copied back, so `agent` can't swap a checked
  path for a symlink to Alejo's files before `gh` or `gog` opens it.
- An HTTP proxy on `127.0.0.1:8790` (only under that name, so a web page
  can't reach it by rebinding a domain) forwards `/<route>/...` and adds that
  route's headers ([routes.json](../server/agent-broker/routes.json)). `agent`'s
  git rewrites `https://github.com/` to `http://127.0.0.1:8790/github/`, so
  clones and pushes use Alejo's GitHub token without seeing it.
  To give agents an API key, save one item in `server-agents`, as
  [Adding a broker route](/Users/alejo/best/systems/clerk/docs/capabilities.md#adding-a-broker-route)
  says. The broker lists the vault every 5 minutes and builds a route from each item with
  an `upstream`, so there is nothing to edit or restart. Routes a single header
  can't express (github's `gh auth token`, the Slack browser sessions) stay in
  routes.json, whose header values embed `{op://server-agents/...}` references;
  it is re-read every 5 minutes too, and wins over a vault item of the same
  name. Secrets are read again after an hour, or as soon as the upstream answers
  401, and then the request is sent once more with the new secret. After a
  start the socket and proxy answer at once, but the proxy answers 503
  `routes loading` until the routes have loaded (about a minute); a first load
  that couldn't read the vault or a secret is retried every 30 s for 5 minutes.
  A route whose item or secret is bad answers 503 with the reason and the
  others keep working. `curl -s 127.0.0.1:8790/_status` lists every route as
  `live`, `readable` (secret read, no probe), `unreadable` or `rejected` (probe
  got 401/403), without secrets. A route with `allow` forwards only requests whose
  path is exactly one of those API methods; the Slack browser-session routes allow only reads. `gh repo clone` is
  refused, because it would run in the broker's empty folder; use `git clone`. The
  routes the desk pipeline uses are listed in
  [clerk's desk-pipeline.md](/Users/alejo/best/systems/clerk/docs/desk-pipeline.md#running-it).

The Telos bot (`telegram-bot@telos`, `@examplebot`) is the Telegram way in to
agent work: the service runs as `alejo` and starts each turn as
`sudo -n -H -u agent claude -p --dangerously-skip-permissions --chrome` from
`/home/agent/best`.

Deliberate exception: the other Telegram bots (`~/best/systems/telegram-bots`) run
Claude as `alejo`, because they edit files `alejo` owns. Their Opus jobs run
Bash in Claude Code's sandbox (bubblewrap), with communications connectors,
their credentials and their domains blocked; see `core/sandbox.json` in that
repository. The sandbox needs `bubblewrap`, `socat` and the AppArmor
profile `/etc/apparmor.d/bwrap`, which lets `/usr/bin/bwrap` create user
namespaces under Ubuntu 24.04's restriction; `bootstrap.sh` installs all three.

## Who can send

Only the Unix user `deputy` sends messages to other people. Everyone else on the server
drafts, and may mail only Alejo's own addresses. Two places enforce it, and both read
`/etc/claude-code/gate.json` (root-owned: `senders`, `self`, and `also`, other addresses
anyone may mail):

- [server/send-gate](../server/send-gate/send_gate.py) is a Claude Code hook set in
  `/etc/claude-code/managed-settings.json`, which no user's settings override. It refuses
  the claude.ai connectors' sends (Gmail send, reply and forward, Slack send and schedule,
  a Calendar answer or new attendees, a Drive share). It holds when a session skips
  permissions and when a user's settings disable hooks (tested 2026-11-23).
- The broker reads the calling user from its socket and runs everyone else's `gog` with
  `--gmail-no-send` unless every recipient is in `self` or `also`. `tg --write` is also
  for senders only.

`deputy` (home mode 750, groups `agent`, full `sudo`) is for requests Alejo delegates
himself, so it works in `agent`'s folders and has copies of the broker clients in its
`~/.local/bin`. Its standing instructions are [server/deputy-claude.md](../server/deputy-claude.md),
copied to `/home/deputy/.claude/CLAUDE.md` and never linked: `agent` can write the checkout,
and must not be able to change what the deputy is told. `agent` can't start a deputy run or
reach BB; check that with `server/checks/agent-has-no-bb.sh` and the guard below, not with
this sentence. Not covered: Alejo's Chrome, where an agent can still press Send; `gog`'s
calendar invitations; and `deputy`'s `claude`, which is a link into `agent`'s own install,
so `agent` could change what a confirmed deputy run executes (friction
`deputy-runs-agents-binary`).

A deputy run starts only through the [deputy runner](../server/deputy-runner/runner.py)
(`deputy-runner.service`, a user unit of `alejo`, on `127.0.0.1:8791`, published as
`https://agent-server.example.ts.net:8443` with
`sudo tailscale serve --bg --https=8443 http://127.0.0.1:8791`). The docket opens its
confirm page with the request; Alejo's Enter there starts
`claude -p --dangerously-skip-permissions --chrome` as `deputy` in `/home/agent/best`, and
the answer goes to the docket's answers strip. The confirm page also offers "your Mac":
then the runner starts a BB thread in the `systems` project, which runs on the Mac as Alejo with full
permissions, waits for its turn to end and posts its final message. It reaches BB through the
server's BB machine `agent-server`, which is enrolled as `alejo` (data in
`~/.bb-machines/<account>.getbb.app`, a systemd user unit), with the CLI wrapper from
[`server/bb-connect/`](../server/bb-connect/bb) copied to `~/.local/lib/bb-connect/`. `agent` has no
BB credential: any BB credential can start a full-access thread on the Mac, so the confirm page is
the only way a server-side run gets there. `server/checks/agent-has-no-bb.sh` fails if that changes.
A request can repeat daily, weekly or
monthly; the list is in `~/.local/state/deputy-runner/recurring.json` and the docket's
Recurring view stops one through the same confirm page. `deputy-runner-guard.service`
(system unit, script in `/usr/local/sbin/deputy-runner-guard`) rejects `agent`'s
connections to ports 8791 and 8443: on the local port it could write the login header
itself, and from the server Tailscale Serve names any caller as Alejo. The Slack connector
on `deputy`'s login posts as Alejo in AI Uplift for EA.

Install after a change: copy `runner.py` to `~/.local/lib/deputy-runner/` and restart
`deputy-runner`; copy `send_gate.py`, `gate.json` and `managed-settings.json` to
`/etc/claude-code/` as root, mode 644; copy `deputy-claude.md` with
`sudo install -o deputy -g deputy -m 644 server/deputy-claude.md /home/deputy/.claude/CLAUDE.md`.

## Rebuild

1. `hcloud server create --name agent-server --type cx33 --image ubuntu-24.04 --location nbg1 --ssh-key alejo-mac --firewall agent-server --user-data-from-file <cloud-init with key filled in>`,
   using `server/cloud-init.yaml` with `SSH_KEY_PLACEHOLDER` replaced by the public key.
2. `hcloud server enable-backup agent-server`.
3. `ssh alejo@<ip> 'bash -s' < server/bootstrap.sh` installs Node, gh, Go, uv,
   1Password CLI, Tailscale, Claude Code and Codex, and adds 8 GB swap.
4. Put the service-account token in `~/.config/agent-server/op.env`.
5. Sign-ins that need Alejandro: Tailscale; Claude (`claude`, then `/login`);
   Codex (`codex login --device-auth`, after enabling device-code login in
   ChatGPT's security settings); GitHub CLI as `alejoacelas` (`gh auth login --web`,
   HTTPS, set up as git's credential helper). Set git's author to Alejandro Acelas
   <you@example.com>.
6. Agent user: `sudo useradd -m -s /bin/bash agent`, `sudo chmod 750 /home/agent`,
   `sudo usermod -aG agent alejo`, `sudo loginctl enable-linger agent`; install
   Claude Code as `agent` and sign in (`sudo -iu agent claude`, then `/login`).
   Create `/srv/agent-broker` (`alejo:agent`, 2750), `/srv/agent-broker/empty`
   (`alejo`, 555) and `/srv/agent-share` (`alejo:agent`, 2770); copy
   `server/agent-broker/` to `~/.local/lib/agent-broker/`, enable its service,
   install `client.py` as `agent`'s `~/.local/bin/gh`, `gog`, `tg` and `svc`, and set
   `agent`'s git `url.http://127.0.0.1:8790/github/.insteadOf https://github.com/`.
   As `agent`, link its standing instructions:
   `ln -sfn ~/work/ops/server/server/agent-claude.md ~/.claude/CLAUDE.md`.

## Planned

A Val Town endpoint for webhooks, from which the server pulls jobs. The
whatsapp-mcp bridge, run as its own user with sending disabled.

## Services

| Runs as | Unit | Source | Notes |
|---|---|---|---|
| `alejo` | `agent-broker.service` | `server/agent-broker/` here, installed in `~/.local/lib/agent-broker/` | [Agent user](#agent-user) |
| `alejo` | `search.service` | [`~/best/systems/projects/2026-09-26-search`](/Users/alejo/best/systems/projects/2026-09-26-search/AGENTS.md), installed in `~/.local/share/agent-server-search/` | http://agent-server/ |
| `alejo` | `telegram-bot@mood.service` | [`~/best/systems/telegram-bots`](/Users/alejo/best/systems/telegram-bots/AGENTS.md), checkout `~/work/telegram-bots` | Telegram `@examplebot2`, panel port 8787, local 8781 |
| `alejo` | `daily-plans.service` | [`~/best/systems/daily-plans`](/Users/alejo/best/systems/daily-plans/AGENTS.md), checkout `~/work/daily-plans` | `/plans` |
| `alejo` | `telegram-bot@plan.service` | [`~/best/systems/telegram-bots`](/Users/alejo/best/systems/telegram-bots/AGENTS.md), checkout `~/work/telegram-bots` | Telegram `@examplebot3`, local 8782; tracker data in `~/.local/share/goal-tracker/` |
| `alejo` | `telegram-bot@telos.service` | [`~/best/systems/telegram-bots`](/Users/alejo/best/systems/telegram-bots/AGENTS.md), checkout `~/work/telegram-bots` | Telegram `@examplebot`; each message runs Claude Code as `agent` (sudo), files in `/srv/agent-share/telos/` |
| `alejo` | `modbot.service` | [`~/best/systems/agent-tools/slack-bots/moderation`](/Users/alejo/best/systems/agent-tools/slack-bots/moderation/AGENTS.md), checkout `~/work/slack-moderation-bot` | AI Uplift Slack |
| `alejo` | `reader-telemetry.service` | [`~/best/systems/agent-tools/phone-apps`](/Users/alejo/best/systems/agent-tools/phone-apps/morning-reader/README.md#telemetry), checkout `~/work/phone-apps` | `/reader` (`127.0.0.1:8774`); data in `~/.local/share/reader-telemetry/` |
| `alejo` | `book-requests.service` | [`~/best/systems/agent-tools/phone-apps`](/Users/alejo/best/systems/agent-tools/phone-apps/morning-reader/AGENTS.md), checkout `~/work/phone-apps`, `./pack serve` | `/books` and `/read`, the web reader (`127.0.0.1:8775`); requests in `morning-reader/cache/requests.json`, packs in `morning-reader/packs/` |
| `alejo` | `reader-today.timer` (runs `reader-today.service` at 05:00 London time) | same checkout, `./pack today`; units linked from `morning-reader/server/` | writes the morning reader's Today list to `~/.local/share/reader-today/today.json` with `claude -p` |
| `alejo` | `feed.service` | [`~/best/personal/feed`](/Users/alejo/best/personal/feed/AGENTS.md), sparse checkout `~/work/personal` (`feed/` only) | `/feed` (`127.0.0.1:8779`); edition and reading log in `~/.local/share/feed/` |
| `alejo` | `day-timeline.service` | [`~/best/systems/day-timeline`](/Users/alejo/best/systems/day-timeline/AGENTS.md), unit in `server/` there, copied to `~/.config/systemd/user/` | `/day` (`127.0.0.1:8777`); serves `~/.local/share/day-timeline/index.html`, which the Mac's `com.alejoacelas.day-timeline` launchd job rebuilds and copies hourly |
| `alejo` | `slack-assistant.service` | [`~/best/work/projects/2026-12-07-slack-assistant`](/Users/alejo/best/work/projects/2026-12-07-slack-assistant/AGENTS.md), checkout `~/work/slack-assistant` (link into the `~/work/work` clone) | AI Uplift Slack bot "Alejo's Claude (prototype)"; each Claude turn runs as `agent` via sudo, reading only `/srv/slack-assistant/work` |
| `agent` | `desk-*`, `gmail-*` | [`~/best/systems/clerk`](/Users/alejo/best/systems/clerk/AGENTS.md), checkout `/home/agent/work/clerk` | `/o`, `/docket` |

The Telegram bots transcribe voice notes with `~/.local/bin/transcribe` (`server/transcribe/`
here; local Whisper large-v3-turbo, about 1.4x the audio's length; copy it there after changes).

Units of `alejo` are in `~/.config/systemd/user/`; for `agent`, run `systemctl --user`
as `sudo -u agent XDG_RUNTIME_DIR=/run/user/$(id -u agent) systemctl --user ...`.
The checkouts are subfolders of monorepo clones: `~/work/agent-tools` (telegram-cli,
phone-apps, slack-moderation-bot) and `~/work/ops` (daily-plans, telegram-bots) for
`alejo`, `/home/agent/work/ops` (clerk, server) for `agent`. Each old checkout path,
such as `~/work/telegram-bots`, is a symlink to its subfolder, so units keep their paths.

Deploy to server checkouts with `git pull`, never rsync: clerk and mood runs commit and
push from theirs.

`agent` also has clones of desk (`/home/agent/best/systems/desk`) and dotfiles
(`/home/agent/best/systems/dotfiles`). `agent`'s `~/.claude/skills` holds hand-made links to
chosen skills in that dotfiles clone; after pulling it, relink any skill that was renamed
or removed. Tailscale Serve proxies these tailnet-only paths of
`https://agent-server.example.ts.net`: `/o` (desk links, `127.0.0.1:8772`), `/docket`
(the docket page, `127.0.0.1:8773`),
`/plans` (`127.0.0.1:8770`), `/reader` (phone-app telemetry, `127.0.0.1:8774`), `/books` (morning reader book requests, `127.0.0.1:8775`), `/read` (morning reader in a browser, `http://127.0.0.1:8775/read`, added with `sudo tailscale serve --bg --set-path /read http://127.0.0.1:8775/read`), `/day` (day timeline, `127.0.0.1:8777`), `/feed` (reading feed, `127.0.0.1:8779`); tailnet HTTP
port 80 serves search.


## Google CLI (gog)

`gog` is in `~/.local/lib/gog/`. Run it through
the wrapper `~/.local/bin/gog`, which loads `~/.config/gogcli/keyring.env` (mode 600:
`GOG_KEYRING_BACKEND=file` and a random `GOG_KEYRING_PASSWORD`) because the server has
no system keychain. Encrypted tokens are in `~/.local/share/gogcli/keyring/`.

The wrapper hands any call with `--suggest` to `~/.local/lib/gog/gog-suggest`, a build of
gog's open PR #1355 (edits proposed as suggestions), which Clerk's call job uses to
prepare docs for a guest's review. Build it from the PR's head with
`GOOS=linux GOARCH=amd64 CGO_ENABLED=0 go build ./cmd/gog`. When the released `gog` has
the flag, delete the binary and the wrapper's branch.

It holds the Mac's three accounts: `you@example.com` and `you@work.example`
on the `default` OAuth client, `you@other.example` on `other`. They were copied from
the Mac on 2026-10-24 rather than signed in again: client files from
`~/Library/Application Support/gogcli/`, client secrets from the Keychain items
`gogcli` › `client/<client>/client-secret` (loaded with `gog --client <client> auth
credentials set`), and refresh tokens with `gog auth tokens export` and `import`.
Check with `gog auth doctor --check`. The other account has no Gmail and no Drive
access on either machine.
