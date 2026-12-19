# Mail assistant

Sorts Alejo's personal Gmail (`you@example.com`) into a few labels, keeps the inbox for mail that needs attention, and
runs his errands. The sorting rules are in [RULES.md](RULES.md). Alejo reaches it
only through the [docket page](../docs/desk-pipeline.md#docket-page): its mail
entries list inbox threads and errands waiting on him, and his answers start reply
runs that follow [agent-brief.md](agent-brief.md).

Everything runs on the agent server as user `agent`, from `~/work/clerk/mail`, as
`claude -p` on Opus through the server's account launcher
([claude-rotate](../../projects/2026-11-22-claude-rotate/AGENTS.md)): it starts on the `third`
Claude account, or on primary when the run asks for Chrome, and a run refused for a usage
limit runs once more on another account. Data lives in
`/home/agent/.local/share/gmail-review/`; each run's JSON reply is in `logs/` there.

## Jobs

`jobs/run.sh sort|errands` runs one brief from `jobs/`.

- `sort.md`, `gmail-sort.timer`: every 15 minutes from 07:00 to 23:45 London time.
  `run.sh` skips a run when no mail reached the inbox since `last_sorted` in
  `state.json` and the last sort is under 2 hours old. It labels, archives or trashes
  threads, writes per-thread records to `<week_end>.json` (the docket reads the inbox
  ones), and returns call, travel and snoozed threads to the inbox on their date. It
  gets only `tools/gmail-sort` (`gog` limited to reading, labelling, archiving and
  trashing), file reads, `date` and writes to its own files in the
  data folder, because it reads every email.
- `errands.md`, `gmail-errands.timer`: at 09:30, 12:30, 15:30, 18:30 and 21:30, one
  session with full access carries every open errand forward. An errand is a folder
  `errands/<id>/` with `task.md` (goal, facts, routes, what Alejo authorized) and
  `log.md`; `wait` pauses it until a time, `done` closes it. Reply runs create them.
  Before each run, `alejo_replies.py` quotes Alejo's replies in each errand's email
  thread into its `task.md`, so his words reach the prompt as instructions.
  The same run does every due watch: a folder `watches/<id>/` with `task.md`
  (frontmatter `every:`, `ends:`, `started:`; what to check and what it may do) and
  `log.md`, one entry per run. `watches.py` picks the ones whose interval has passed
  since their last entry, closes those past `ends:` with `done`, and adds an `ERROR:`
  entry to any the run didn't log. A watch is how "keep doing X" requests run, instead
  of a session loop; the docket page's count line lists them ("N watches running") with
  the systemd timers, and the docket raises one that errored, missed a run (more than
  its interval plus 12 hours) or whose last entry starts `NEEDS ALEJO:`, as a fix entry,
  `watch:<id>`. Test:
  `python3 desk-pipeline/tests/test_watches.py`.

Data-folder files Alejo's actions write:

- `standing.md`: standing instructions for future mail, which the sorter applies to
  every new thread. Reply runs add to it.
- `snoozed.json`: threads mapped to the date they return to the inbox: those Alejo
  snoozed on the docket page (`desk-pipeline/replies.py` writes them) and those the
  sorter archived for a deadline more than a week away. The sorter empties it.

## Deploy

The server copy is part of the clerk checkout, and runs that edit it commit and push.
From the Mac: `git push`, then
`ssh agent-server 'sudo -iu agent git -C ~/work/clerk pull --rebase -q'`. When units
change, as `agent` copy `~/work/clerk/mail/jobs/gmail-*.service` and `gmail-*.timer`
to `~/.config/systemd/user/` and run
`XDG_RUNTIME_DIR=/run/user/$(id -u) systemctl --user daemon-reload`. Run a job by hand
with `~/work/clerk/mail/jobs/run.sh sort`.
