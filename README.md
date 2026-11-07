# Agent desk setup

A snapshot of how Alejo runs his work with coding agents on a small Linux server, shared as a
starting point. It contains code, prompts and conventions only, with no real records. Names,
addresses and IDs are placeholders.

| Folder | What it is |
| --- | --- |
| [`desk/`](desk/) | The conventions for "desk", a Git repository of Markdown files where every conversation and piece of work is filed: `comms/` (calls, threads), `sent/`, `notes/`, `requested/` (work he asked for), `generated/` (work an agent started on its own) and `people/`. [`desk/AGENTS.md`](desk/AGENTS.md) holds the rules agents follow; the other files are made-up examples. |
| [`clerk/`](clerk/) | Clerk, the pipeline around desk. It records calls (Granola), mail, Slack and Google Docs into desk, has Claude Code draft items in `generated/`, and sends a morning "docket" over Slack with links to a small web viewer and editor (`open.py`). Also a Gmail sorter and errand runner (`mail/`) and receivers for Signal, Telegram and WhatsApp. Start with [`clerk/docs/desk-pipeline.md`](clerk/docs/desk-pipeline.md). |
| [`telegram-bots/`](telegram-bots/) | A small framework for personal Telegram bots (`core/`), plus Telos (`bots/telos/`): every Telegram message runs a Claude Code session on the server and the final answer comes back as a reply, with files passed both ways. |
| [`skills/`](skills/) | Claude Code skills that work with desk: `queue` (put something on the next docket), `summarize-call` (file a call transcript and summary), `day` (what happened on a given day). |

Paths, account names and services are those of the original setup (`~/best/desk`, an
`agent` user, 1Password through a credential broker, Tailscale). Change them to fit your own.
Nothing here works out of the box; read it as a worked example, or hand it to an agent to adapt.
