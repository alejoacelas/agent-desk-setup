# What the agents can do

The one list of what the `agent` user's runs on the agent server (desk pipeline, mail
assistant, errands, watches, Telos, delegated sessions) can reach and how: one row per
capability, with what it is, how to use it and how to check it works right now. Read it
before deciding that something can't be done from the server or is Alejo's to do.

- **State is checked, never read.** This file says how each thing works, not whether it
  works today. To know that, run the row's check, or all of them at once:
  `~/work/clerk/desk-pipeline/live.py` prints one line per row (`ok`, `down`, `stale` or
  `unknown`). The docket and reply runs get that output in their context as `live`.
- **Missing or failing.** When a run needs something that isn't here, or a row's check
  fails (logged out, token rejected), it logs a friction instead of working around it, and
  the fix adds or repairs the row here.
- **A password is not a route.** Agents never type passwords into login forms, and runs
  don't get the 1Password token. A service needs a broker route or connector where it has
  an API, otherwise a login Alejo keeps in Chrome.
- Other files link to a row here instead of restating it.
  `desk-pipeline/tests/test_capabilities.py` fails when a job brief names a tool or route
  this file doesn't list.

## Who can do what

| Who | Starts when | Can | Can't |
|---|---|---|---|
| `agent` on the server | every job, watch and Telos turn | read Alejo's mail, Slack, calls and messages; write files, drafts and Google Docs; act on GitHub; use the rows below | send anything to other people (mail only Alejo's own addresses); sudo; read `/home/alejo` or 1Password; reach the Mac other than through `mac-run` and Chrome; reach BB |
| the deputy on the server | Alejo confirms the request's exact text on the docket's deputy panel | what `agent` can, and send as Alejo (mail, Slack, an invitation, a share); sudo | start by itself, or do more than the confirmed request |
| the deputy on the Mac | the same panel, with "your Mac" chosen | everything Alejo can on his Mac: 1Password, Chrome with its logins, apps and files | start by itself; work while the Mac sleeps or BB is closed |
| Alejo's own hands | | sign in, 2FA, Touch ID, pay, sign, judge, choose | |

How the limits are enforced (the send gate, the broker's checks, the runner's guard) is in
[the server's setup](../../server/docs/setup.md#who-can-send). `agent` holding no BB
credential is checked by `server/server/checks/agent-has-no-bb.sh` (run as `alejo`).

## The broker

Alejo's credentials stay with the credential broker, which runs as `alejo`; `agent` never
sees a token. `curl -s 127.0.0.1:8790/_status` lists every HTTP route as `live` (its probe
passed), `readable` (secret read; the route has no probe), `unreadable` or `rejected`,
without secrets. A service that `/_status` doesn't list has no route.

| Name | What it is | How to use it | Check it works now |
|---|---|---|---|
| `gh` | GitHub's CLI as Alejo, through the broker's socket | `gh ...` (it must resolve to `~/.local/bin/gh`; the job units put that first on PATH). It runs in an empty folder as `alejo`, so nothing it writes locally works: no `gh repo clone`. It gives up after `AGENT_BROKER_TIMEOUT` seconds (default 120). Like every broker command it reads stdin when stdin is a file or has data, so give it `</dev/null` inside a script fed on stdin. [Editing one file without cloning](#editing-one-github-file-without-cloning) | `gh api user -q .login` prints `alejoacelas` |
| `github` route | git over HTTPS as Alejo: `agent`'s git rewrites `https://github.com/` to the route | `git clone https://github.com/<owner>/<repo>`, `git pull`, `git push` | `/_status`; `git ls-remote https://github.com/alejoacelas/systems HEAD` |
| `gog` | Google's CLI (Gmail, Calendar, Drive, Docs, Sheets) as Alejo, through the socket; accounts `you@example.com` and `you@work.example` | `gog -a <account> ...`. Every file it reads or writes must be inside `/srv/agent-share`. Run by `agent`, it refuses to send mail to anyone but Alejo's own addresses. `docs edit ... --suggest` proposes an edit as a suggestion. [Drafts with attachments](#gmail-drafts-with-attachments) | `gog -a you@example.com -j gmail search in:inbox --max 1` |
| `gmail-read`, `gmail-sort` | `gog` on `you@example.com` limited for jobs that read every email: `gmail-read` searches and reads; `gmail-sort` also labels, archives and trashes. Neither can send, draft or pick another account | `~/work/clerk/tools/gmail-read <gog gmail args>`, without the `gmail` word: `gmail-read search '<query>' -j`, `gmail-read thread get <threadId> -j` | `~/work/clerk/tools/gmail-read labels list -p` |
| `tg` | Alejo's Telegram account, read commands only ([telegram-cli](/Users/alejo/best/systems/agent-tools/telegram/cli/AGENTS.md)) | `tg chats`, `tg read`, `tg search`; `--write` is refused | `tg me` |
| `svc` | Alejo's own services (Telegram bots, daily-plans, search, modbot, reader-telemetry, book-requests, day-timeline) | `svc status <unit>`, `svc restart <unit>`, `svc logs <unit> [lines]`, `svc state <unit> [path]`; `svc` alone lists the units. `agent-broker` itself is status and logs only | `svc status agent-broker` |
| `anthropic` route | the Anthropic API on Alejo's personal Console key | `http://127.0.0.1:8790/anthropic/v1/messages` | `/_status` |
| `exa` route | Exa People Search and LinkedIn profile text for desk | POST to `http://127.0.0.1:8790/exa/search` or `/exa/contents`; the broker reads `server-agents/exa/credential` | `/_status` |
| `granola` route | Granola's API | `http://127.0.0.1:8790/granola/...`; `desk-pipeline/lib.py` `granola()` | `/_status` |
| `slack-ai-uplift` route | Alejo's Slack browser session in AI Uplift for EA, reads only: recording his conversations into desk | `desk-pipeline/lib.py` `slack()`. Nothing posts to Slack | `/_status`: `rejected` means Slack signed the session out; refresh it with `bin/refresh-slack-session ai-uplift` on the Mac |
| `slack-bot` route | the Clerk bot's Slack token, used only to send Alejo a direct message when a call recorded to share has a doc waiting for his review | `desk-pipeline/lib.py` `slack_dm_alejo()`. Never post anywhere else with it | `/_status` |
| `xai` route | xAI's API (Grok with the `x_search` tool), for `desk-pipeline/readings.py x-search` | `http://127.0.0.1:8790/xai/v1/...` | `/_status` |
| `openrouter` route | OpenRouter's API; it draws on the account's credits, with no limit set | `http://127.0.0.1:8790/openrouter/v1/chat/completions` | `/_status` |
| any other API | [Adding a broker route](#adding-a-broker-route): one 1Password item, no deploy | `http://127.0.0.1:8790/<route>/...` | `/_status` lists it within 5 minutes of the item being saved |

## Claude's own tools

| Name | What it is | How to use it | Check it works now |
|---|---|---|---|
| claude.ai connectors | Gmail, Calendar, Drive, Slack, Granola, Fathom, Wispr Flow (read only), Netlify, Supabase, Exa, connected only on `agent`'s primary Claude account. Runs start on the `third` account and reach primary only when they ask for Chrome, so use `gog` and the routes for Google, Slack and Granola, and treat these as present only when ToolSearch finds them | load them with ToolSearch. For `agent` the send gate refuses their sends (Gmail send, reply and forward; Slack send and schedule; a Calendar answer or new attendees; a Drive share); drafts work | ToolSearch finds the tool; a call that answers `needs authentication` means Alejo must sign that connector in again on claude.ai |
| the web | WebSearch, WebFetch, Exa's `web_fetch_exa` | | |
| skills | the skills dotfiles installs (`summarize-call`, `queue`, `messages`, ...) | the Skill tool | `ls ~/.claude/skills` |

## Alejo's Mac

Nothing here works while the Mac sleeps. The Mac is reached only these ways.

| Name | What it is | How to use it | Check it works now |
|---|---|---|---|
| `mac-run` | run one shell command on the Mac as Alejo, after he approves it in BB (he sees the command and the reason); through the `mac-run` route | `mac-run --why "<reason in one plain line>" [--cwd DIR] COMMAND`. Prints the command's output and exits with its code. Exit 126: he declined or nobody answered in 15 minutes; 125: the Mac is asleep or BB isn't running; 124: gave up waiting. For what only the Mac can do: his 1Password, Mac files and apps. How it is built: [bb-plugin](../../bb-plugin/AGENTS.md) | `live.py`'s `mac-run` line: it asks the Mac for a request that doesn't exist, which shows him nothing |
| the Mac deputy | a BB thread on the Mac, as Alejo with full permissions, started by the deputy runner after his confirmation | not callable by `agent`. Leave the work on a desk item as `by: deputy`, `where: mac`, stated so the deputy can do it unaided; the docket's `f` opens the panel | `live.py`'s `deputy runner` and `mac-run` lines (the runner listening, the Mac answering) |
| the server deputy | a `claude -p` run as `deputy` on the server, which can send as Alejo | not callable by `agent`. Leave the item as `by: deputy`; recurring sends are a recurring deputy request ([mail brief, Watches](../mail/agent-brief.md#watches)) | `live.py`'s `deputy runner` line. `agent` may not connect to the runner (ports 8791 and 8443 are closed to it) |
| Chrome | Alejo's real Chrome through the Claude in Chrome tools (`mcp__claude-in-chrome__*`), with the logins he keeps for agents: shops and accounts with no API (Waitrose, EE, banks) and any service without a route | load the tools with ToolSearch, then `list_connected_browsers`. If several answer, `select_browser` the main Mac's first: deviceId `<id>`; go by the deviceId, never the "Browser 1/2" name the extension gives it, which it reorders (the other is his other Mac's and holds none of these logins). Start with `tabs_context_mcp` (`createIfEmpty: true`), work in new tabs and close them when done, except a tab left ready for Alejo. Each session sees only its own tab group, so a later run can't find that tab: when you leave one, write `tab:` (its URL) and `tab_filled:` (what you entered, one line per field, never a password or card number) into the item or errand log it belongs to, and say in the answer it's ready. A run asked to finish that work reopens `tab:` in a new tab, refills from `tab_filled:` what the site didn't keep, and tells Alejo to close the older tab. He may be using the browser. Stop before paying or ordering; never type a password. For a public page that only needs JavaScript, use `render-page` instead | `live.py`'s `chrome` line: it asks the extension directly, with no model run (`claude --claude-in-chrome-mcp`: `list_connected_browsers`, `select_browser` the main Mac, `tabs_context_mcp`, 15 s), and names the deviceIds connected. `down` before a run that needs Chrome: the Mac is asleep, Chrome is closed or the extension hangs |
| Chrome logins | whether the sites runs depend on are still signed in. A source names, in `chrome_login:`, a page that shows whether he's signed in (a 404 is logged as `ERROR:`, not read as either); watch `b7c41e09d2f3` opens each the evening before the run is due and raises "sign in to <site>" on the docket | add `chrome_login:` to the source | `live.py`'s `chrome logins` line (the watch's latest check) |
| BB | none for `agent`: any BB credential can start a full-access thread on the Mac, so only the deputy runner holds one | to run something there, `mac-run` or the Mac deputy; to read threads, the `bb` copy below | |

## Copies of Alejo's data

Read only. `live.py` gives each copy's age (`copy <name>`).

| Name | What it is | How to use it | Check it works now |
|---|---|---|---|
| desk | Alejo's Gmail, Slack and Granola conversations, his Google Docs, the pages he read and his calendar, copied by the desk pipeline; each file's `synced:` says when its copy last changed | `~/best/systems/desk`; its `AGENTS.md` says what each folder holds and where anything it doesn't copy lives | `copy desk conversations`, `copy desk links` and `copy desk calendar` (each job's last run) |
| `chrome-history` | the Mac's Chrome history, last 3 days, copied hourly by its `com.alejoacelas.day-timeline` job (`day-timeline/publish` in this repository) | `/srv/agent-share/chrome-history/visits.json`; read by `desk-pipeline/links.py`. A titles-only timeline of 14 days is at `127.0.0.1:8777` | `copy chrome-history` |
| `bb` | Alejo's BB threads, copied hourly by the same job (`day-timeline/bb_export.py`) | `/srv/agent-share/bb/`: `threads.json` lists every thread (all projects, archived too) with project, status, times, parent and links (`appLink` opens BB on the Mac, `webLink` on any signed-in device); `threads/<id>.md` holds each conversation (Alejo's messages and the agent's final answer of each turn, attachments by name only, obvious API keys redacted); `activity.jsonl` is the Later plugin's activity log, last 14 days | `copy bb` |
| `signal-archive` | Alejo's Signal messages since 2 Nov 2026, appended every 15 minutes by `signal-receive.timer` ([linked devices](#signal-and-whatsapp-linked-devices)) | `msgs`, or `~/.local/share/signal-archive/messages-YYYY-MM.jsonl` | `copy signal-archive` (the receiver's last run) |
| `whatsapp-archive` | Alejo's WhatsApp messages since the 5 Nov 2026 history sync, appended every 15 minutes by `whatsapp-receive.timer` | `msgs`, or `~/.local/share/whatsapp-archive/messages-YYYY-MM.jsonl` | `copy whatsapp-archive` (the receiver's last run) |
| `msgs` | one search over the Signal and WhatsApp archives and live Telegram | `msgs QUERY [--since YYYY-MM-DD]`: matches text or a chat's name or number (a name returns the whole chat) | it says on stderr which channel it couldn't search |
| Dayflow (uninstalled 6 Dec 2026; no data after that) | Claude's notes on screenshots of the Mac, copied every 5 minutes by its `com.alejoacelas.goaltracker.upload` job (`telegram-bots/bots/plan/mac/upload.py`) to `~alejo/.local/share/goal-tracker/mac/Mac/dayflow/`; lines mentioning private bots stay on the Mac | readable by `alejo`'s services only (the plan bot's timeline), not by `agent` | |

## Files

Put downloaded files in their own new folder and pass the path; never run anything from
it. Missing a reader? Log a friction; don't build a venv in `/tmp`.

| Name | What it is | How to use it | Check it works now |
|---|---|---|---|
| `doctext` | text of a PDF, Word, Excel or PowerPoint file | `doctext FILE [FIRST [LAST]]` (pages or slides FIRST to LAST); `doctext --type FILE` names an unknown file's type. PDFs use `pdftotext -layout` when installed, else pypdf | `command -v doctext pdftotext file` |
| tools venv | Python with pypdf, python-docx, openpyxl, python-pptx and puremagic, for anything `doctext` doesn't cover | `~/.local/share/tools-venv/bin/python -I` | `~/.local/share/tools-venv/bin/python -I -c 'import pypdf, docx, openpyxl, pptx'` |
| `render-page` | the text (or HTML) of a PUBLIC web page after its JavaScript has run, in a headless Chromium on the server (Playwright in the tools venv): Ashby, Lever and similar job postings, single-page apps, any page a plain fetch shows empty | `render-page URL`; `--html` for the rendered HTML, `--timeout SECONDS` (default 30). Fresh browser each time, no cookies or logins: a page behind a sign-in still needs Chrome. Exit 2: the page didn't load in time | `live.py`'s `render-page` line (`render-page --check` starts the browser) |
| Google Docs, Sheets, Slides | | the Google connectors, or `gog` | as `gog` |
| X (Twitter) post | the public fxtwitter API | `https://api.fxtwitter.com/<user>/status/<id>` (JSON), or Chrome | |
| `invoice` | renders a contractor invoice PDF into `/srv/agent-share/invoices/` (ready for `gog ... --attach`) and takes the client's next number | `invoice CLIENT --date YYYY-MM-DD --line "DESCRIPTION\|QUANTITY\|RATE"`; a new client first needs `tools/invoices/clients/<slug>.json`, committed ([tools](../tools/AGENTS.md)) | `invoice CLIENT --show` prints the profile |
| `reflection-sync` | appends each finished Plans day's `## [name]` section to the "reflection" Google Doc; run daily by watch `ed26cf2efb2b` | `reflection-sync --state FILE [--dry-run]` | `--dry-run` |

## Work that outlasts a run

| Name | What it is | How to use it | Check it works now |
|---|---|---|---|
| errand | a goal that takes days (waiting on a reply or a deadline), carried forward every few hours | a folder in `~/.local/share/gmail-review/errands/`, as [the mail brief](../mail/agent-brief.md#errands) says | its `log.md` |
| watch | something to keep doing on a schedule, read and report only. Never a session loop, `/loop` or CronCreate, which die with the session | a folder in `~/.local/share/gmail-review/watches/`, as [the mail brief](../mail/agent-brief.md#watches) says | the docket page's Running line; a failed or missed watch becomes a docket entry |
| `until:` | a check on a friction or desk item that waits on a condition; the docket job closes the entry when it passes | `until: route <name> live`, `file <path> exists`, `gmail sent <thread id>` or `unit <name> ok` (`desk-pipeline/until.py`) | `~/work/clerk/desk-pipeline/until.py` lists every waiting entry and what its check finds |

## How-tos

### Gmail drafts with attachments

The Gmail connector's `create_draft` won't attach a file from disk, so make such a draft
with gog: copy the file into `/srv/agent-share/<task>/`, then
`gog -a <account> gmail drafts create --to … --subject … --body-file … --attach /srv/agent-share/<task>/<file>`
(repeat `--attach`; `--thread-id <id>` or `--reply-to-message-id <id>` keeps it in the
thread). To add files to an existing draft, `gog gmail drafts update <draftId>` needs
`--subject` and `--body` again and replaces the attachment list, so read the draft first
and pass everything. Delete the copied files once the draft exists.

### Editing one GitHub file without cloning

`gh api repos/<owner>/<repo>/contents/<path>` for its `sha`, then
`gh api -X PUT repos/<owner>/<repo>/contents/<path> --input /srv/agent-share/<body>.json`
with `{"message", "content" (base64), "sha"}`.

### Adding a broker route

Alejo creates an access token in the service and saves it in 1Password vault
`server-agents` as one item titled with the route's name (lowercase, e.g. `vercel`), with
fields:

- `credential`: the token.
- `upstream`: the API's base URL, e.g. `https://api.vercel.com`.
- `header` (optional): default `Authorization: Bearer`; `x-api-key` for a bare key.
- `allow` (optional): comma-separated API methods (first path segments) the route forwards.
- `probe` (optional): a cheap GET path that needs the token, e.g. `v2/user`. Without one
  the route can only ever show `readable`.

The broker lists the vault every 5 minutes and builds a route from every item with an
`upstream`, so there is nothing else to edit, deploy or restart. A bad item answers 503
with the reason and the other routes keep working; the docket raises any route that is
down. Routes one header can't express (github, the Slack browser sessions) stay in the
broker's `routes.json`.

When a run needs access it doesn't have, it leaves that one step in exact terms (for
Vercel: "create a token at https://vercel.com/account/tokens, scoped to the team that owns
the projects; save it in `server-agents` as item `vercel`, field `credential`, with
`upstream` `https://api.vercel.com` and `probe` `v2/user`"), as work for the Mac deputy
(`by: deputy`, `where: mac`) with only the sign-in left to Alejo, and gives the entry
`until: route vercel live` so it closes by itself.

The broker's source is `server/server/agent-broker/` in this repository (on the server
`~/work/server/server/agent-broker/`); Alejo deploys it, because the running copy is
`alejo`'s. How it works inside: [the server's setup](../../server/docs/setup.md#agent-user).

### Signal and WhatsApp linked devices

Both are linked devices of Alejo's accounts and only read: agents never send with them,
mark messages read or show presence. Receiving keeps each device linked (Signal drops
one unused for 30 days, WhatsApp for about 14). If one is dropped, Alejo reruns
[signal/link](../signal/link) or [whatsapp/link](../whatsapp/link) with his phone at
hand; removing the device from the phone's Linked devices revokes it. Only messages from
linking on are kept: earlier history stays on his phone and Mac.

- Signal: `signal-cli` 0.14.9, the native Linux build (no Java) in `~/.local/opt/`, its
  signature checked against AsamK's key `FA10826A74907F9EC6BBB7FC2BA2CD21B5B09570`. The
  account's keys are in `~/.local/share/signal-cli/`.
- WhatsApp: Baileys 7.0.1, unofficial and installed with `--ignore-scripts`; WhatsApp
  says unofficial clients risk restrictions, low for one that only reads. Each run
  connects for a minute and also records every group's current name. The account's keys
  are in `~/.local/share/whatsapp-cli/`. On the Mac, the `messages` skill reads the
  archive with names from the WhatsApp app.

### Copies on Alejo's Mac

`mac/mirror-archives`, run every 15 minutes by the Mac's launchd job
`com.alejoacelas.clerk.mirror-archives` (plist in `mac/`, installed in
`~/Library/LaunchAgents/`), copies the server's Signal and WhatsApp archives to the same
paths on the Mac: `~/.local/share/signal-archive/` and `~/.local/share/whatsapp-archive/`.
Log: `~/Library/Logs/clerk-mirror-archives.log`.
