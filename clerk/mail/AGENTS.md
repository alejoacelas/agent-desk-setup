# Mail assistant

Scope: sort Alejo's personal Gmail into a few labels, keep the inbox for mail
that needs attention, and keep a daily digest of everything else that Alejo
can act on. The rules are in [RULES.md](RULES.md).

- Visibility: the original is private, because test outputs quote other people's emails (not included here).
- Google account: you@gmail.com, through the claude.ai Gmail connector.
- Still running or billing: the jobs and review page on the agent server (below).
  Jobs use the server's Claude plan login, not API credits.

## Jobs

`jobs/` holds the scheduled work, each a brief run by `jobs/run.sh` as
`claude -p` on Opus. Sort, digest and backfill get only the Gmail connector,
file reads, `date`, a JSON check and writes inside the data folder
`~/.local/share/gmail-review/`, because they read every email; errands get
full access. Each run's JSON reply is in
`logs/` there.

- `sort.md`: every two hours from 09:00 to 23:00 London time
  (`gmail-sort.timer`), and at 07:00 before the digest. It sorts threads with messages since `last_sorted` in
  `state.json`, writes per-thread records to `<week_end>.json`, and returns or
  archives call and travel emails by date, and returns threads Alejo snoozed on the
  docket page (`snoozed.json`) when their date comes.
- `digest.md`: daily at 07:00 (`gmail-digest.timer`), after a sort. It
  rewrites `digest.json`, the rolling digest, dropping topics in `done.json`,
  merging new mail into open topics, and revisiting topics Alejo commented on.
  On Fridays it also adds a grocery order topic asking what to add; Space then
  fills the trolley in Alejo's Chrome up to checkout (`server/agent/CLAUDE.md`).
- The [desk pipeline](../docs/desk-pipeline.md)'s
  8 am Slack docket absorbs the digest: it lists inbox mail needing action, errands
  waiting on Alejo and results of forwarded instructions, and Alejo's replies there can
  start errands. On 4 November 2026 a check retires `gmail-digest.timer` and the `/mail`
  route if the docket ran cleanly on 1–3 November; `gmail-sort-morning.timer` then keeps
  the 07:00 sort. The review page's process keeps running for forwarded instructions.
- `errands.md`: at 09:30, 12:30, 15:30, 18:30 and 21:30 (`gmail-errands.timer`).
  One session with full access carries every open errand forward (see Review
  page).
- `backfill.md`: the one-off sort of 1 January to 23 October 2026, run by
  `backfill-2026.sh` one month per run; results are in `backfill/<month>.json`.

Install or update the timers as `agent` (`ssh agent-server`, then
`sudo -iu agent`): copy `~/work/clerk/mail/jobs/gmail-*.service` and `gmail-*.timer` to
`~/.config/systemd/user/` and run `systemctl --user daemon-reload`. Run a job
by hand with `~/work/clerk/mail/jobs/run.sh sort`.

## Review page

`server/` was the digest page at https://agent-server.your-tailnet.ts.net/mail; the route
was removed on 4 November 2026, when the [docket page](../docs/desk-pipeline.md#docket-page)
took over. The process still runs for forwarded instructions (below). On the old page, Space on a topic sends Alejo's instruction to
`claude -p --chrome --dangerously-skip-permissions` as the server's `agent`
user: full access to that user, the claude.ai connectors, the web, and Alejo's
Chrome on the Mac (relayed through the claude.ai account; the Mac must be awake
with Chrome open). `gh`, `gog` and git pushes go through the credential broker
described in the [agent server setup](/Users/you/best/stash/server/docs/setup.md#agent-user), so runs never hold Alejo's tokens.
`server/agent/CLAUDE.md` is its brief.
A second instruction on the same topic resumes that session. Enter marks a
topic done (`done.json`); it is hidden from then on, and `z` undoes.

Alejo can also send or forward mail to `you+ai@gmail.com`, with his
instruction above the forwarded part. Every two minutes the server searches
the Sent folders of `you@gmail.com` and `you@work.example` for
mail to that address with `gog`. Each new one becomes a topic under
"Forwarded" at the top of the page (`forwards.json` in the data folder) and
starts a run with his note as the instruction. A Gmail filter on the personal
account archives and marks read everything sent to the address, so none of it
shows in the inbox.

An instruction about future mail becomes a standing instruction in
`standing.md` in the data folder, which the sorter applies to every new
thread. An instruction that can't finish in one run becomes an errand: the run writes
`errands/<run id>/task.md` (goal, facts, routes, and what Alejo authorized) and
`log.md` in the data folder. The errands job then appends to `log.md`, writes
`wait` to pause until a time, and creates `done` when finished. The page shows
each errand's state and latest log entry under the instruction that started
it, and the daily digest rewrites that topic as the errand moves. Later
instructions on that topic are added to the errand's log.

- Everything runs as the server user `agent`: the code at
  `/home/agent/work/clerk/mail`, the user service
  `server/gmail-review.service` on `127.0.0.1:8771`, and the job timers.
  Tailscale Serve proxies `/mail` to it.
- The digest and per-thread sorting files live in `/home/agent/.local/share/gmail-review/`
  (`digest.json`, `done.json`, `<week>.json`); each instruction and its result
  is a file in `runs/`. The weekly `digest-<week>.json` files predate the
  rolling digest.
- The server copy is part of the clerk checkout `~/work/clerk`, and runs that edit it commit
  and push. Deploy from the Mac: `git push`, then
  `ssh agent-server 'sudo -iu agent git -C ~/work/clerk pull --rebase -q'`,
  then `ssh agent-server 'sudo -u agent XDG_RUNTIME_DIR=/run/user/$(id -u agent) systemctl --user restart gmail-review.service'`
  (without `XDG_RUNTIME_DIR`, systemctl can't reach agent's user bus).

`tests/` holds the dry runs on past weeks: per-thread sorting (`<week>.json`),
paragraph digests (`digest-<week>.json`), and `summaries.md` rendered from the
per-thread files by `render.py`.
