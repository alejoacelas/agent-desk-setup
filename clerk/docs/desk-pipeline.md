# Desk pipeline

The server records Alejo's conversations into `~/best/desk/comms/` and his Google Docs
into `notes/`, files each Granola call with a shared Google Doc, prepares work it expects him to want in
`desk/generated/`, and sends him one Slack DM at 8 am, the docket, listing what awaits his decision.
He answers in plain language in that thread and the server applies it. It drafts and
Alejo sends; the server notices the send and files a frozen copy in `sent/`.

Status: running since 31 October 2026. The first docket went out on 1 November 2026 at
08:00, under the name "Digest". Code: [`desk-pipeline/`](../desk-pipeline/); operation: [Running it](#running-it).

## Who receives anything

The server sends nothing to anyone except:

1. Slack DMs to Alejo from Clerk, the pipeline's Slack bot: the docket, its thread replies, and one line
   per filed call.
2. Call docs, shared with the call's participants with Google's notification email
   (Alejo's standing authorization). This is the only message other people get.

Everything else is a draft for Alejo: Gmail drafts, unshared Google Docs, Slack text to
paste, a grocery trolley left at checkout.

## How this fits the server

- Everything runs as the `agent` user under systemd user units. Slack, Granola and
  Anthropic calls go through the [credential broker](/Users/you/best/stash/server/docs/setup.md#agent-user)'s HTTP routes;
  `gog` and git pushes go through the broker too, so no job holds Alejo's tokens.
- Agent work runs as `claude -p` on the server's Claude plan login, with the latest Opus
  (`--model opus`). The Anthropic API (personal Console key, broker route `anthropic`)
  is used only for bulk Haiku calls: deciding whether an email thread is a person
  writing (`claude-haiku-5-5`). No spending cap.
- Every source is polled from the server; nothing needs a webhook endpoint.
- The [mail assistant](../mail/AGENTS.md)'s
  sort and errands runs continue as before. The docket absorbs the mail digest; see
  [Retiring the mail digest](#retiring-the-mail-digest).

## Desk and who writes what

[`~/best/desk/AGENTS.md`](/Users/you/best/desk/AGENTS.md) defines the layout and the
shared frontmatter. The server's clone is `/home/agent/best/desk`, so paths relative to
`~/best` are the same on the server and the Macs. Each job pulls with rebase, writes,
commits and pushes. Server commits carry the committer name `Desk pipeline (agent
server)`.

| Folder | Written by |
|---|---|
| `comms/` | Server |
| `notes/` | Server; the Google Doc is the source, so edits to a note are overwritten |
| `generated/` | Server, including Alejo's review decisions on its items |
| `requested/` | Alejo's Macs; the server for items Alejo queues in a Clerk message |
| `sent/` | Server when it [detects a send](#detecting-sends); Alejo's Macs |
| `people/` | Server adds files and identities; Alejo edits any of them |

When a rebase conflicts, Alejo's version wins (`pull --rebase -X ours`) and the server
redoes its change on the next pass if it still applies.

## Recording conversations

Every 15 minutes (`desk-record.timer`), `record.py` polls:

1. **Granola.** Each new call starts `calls.py` in its own unit; see [Calls](#calls).
2. **Gmail** for `you@gmail.com` and `you@work.example`, through `gog`,
   across every inbox tab. It keeps a thread when Alejo
   wrote in it to a person (forwards and unsubscribe mail don't count), drops it when
   every other sender is automated (list headers, `noreply`-style addresses), follows
   the mail sorter's label on the personal account (`1 People` keeps, the others drop),
   and otherwise asks Haiku whether a person wrote it.
3. **Slack**, in Team and Work, with Alejo's browser-session tokens:
   every DM and group DM; every thread he posted in or was mentioned in; and in channels
   he posted in during the last 90 days, every message. The engaged-channel list is
   recomputed daily. Threads are followed for 14 days after their last message. The
   DM with Clerk isn't recorded.

WhatsApp isn't recorded yet. The first pass recorded the previous seven days.

**Source alerts.** Each pass records whether each of the six sources (two Gmail
accounts, two Slack workspaces, Granola, Google Docs) worked, in `source-health.json`. On a source's
second failure in a row, Clerk DMs Alejo one line: the source, the error in
plain words and the fix, e.g. "Work Slack session expired (invalid_auth): refresh
the browser session into 1Password item 'Slack browser session work' (vault
server-agents)". Expired credentials (Slack `invalid_auth` and similar, Google sign-in
errors, Granola 401/403) get their fix; timeouts, 5xx and rate limits are called likely
temporary. It doesn't repeat while the source stays broken, DMs once when it recovers,
and the docket starts with the same line until then.

**Job alerts.** Recording, generation (hourly and the 07:30 run) and reply runs record each
run's outcome in `job-health.json`. On a job's second failure in a row, whatever the cause,
Clerk DMs Alejo the job and its first error line, once, and again when it recovers. Reply
and generation runs commit every desk folder they changed, since their agents can edit
anything; an uncommitted change would block every job's next pull.

**Frontmatter check.** After each generation and reply run, `check_frontmatter` parses
the frontmatter of every file in `generated/`, `requested/` and `people/`. Files that
aren't valid YAML (usually an unquoted value containing `: `) would otherwise read as
having no frontmatter at all; they are listed in an open `unparsable-frontmatter` entry
in the frictions log, which the docket raises.

Each thread is one file, `comms/YYYY-MM/<start date>-<slug>.md`, under the month it
started; later messages update the same file. A thread is a Gmail thread, a Slack
thread, or, for Slack messages outside threads, a run of messages with no gap longer
than three days. Gmail files are rebuilt from the whole thread on each change; runs are
appended to.

Body: each message in order with sender, time and text, quoted replies and signatures
removed. Attachments are listed by name with a link.

Server-specific frontmatter:

- `source:` `granola`, `gmail <account>` or `slack <workspace>`.
- `thread:` the source's thread ID (Gmail thread ID; `<team>/<channel>/<thread ts>` for
  Slack; the Granola note ID), used to find the file when the thread continues.
- `link:` the thread's web URL.

`people:` lists everyone in the thread except Alejo. Identities are matched against
`people/` by email, then by Slack ID (`<workspace>:<user id>`), then by exact name;
a match by name adds the new identity to that file. An unknown person gets a new
`people/` file and recording continues.

## Google Docs

Each pass also records the Google Docs Alejo owns in `you@gmail.com` into
`notes/YYYY-MM/<created date>-<slug>.md`, filed under the month the doc was created. A
doc is recorded once nobody has edited it for 30 minutes, and rebuilt whenever it
changes. The first pass started 90 days back (`notes_backfill_days`); each pass handles
at most 120 docs, oldest first.

- Docs already linked from a desk item's `gdoc:` (call docs, Clerk's drafts) are skipped.
- Haiku labels each doc from its title, its first 2,500 characters and its Drive Activity
  timeline: `alejo` (he typed it), `ai` (an agent wrote it), `mixed`, or `test` (fixtures
  from developing gdoc). Drive Activity shows every edit as Alejo, Claude's included, so
  timing is the signal: his typing logs edits every few minutes and a rename right after
  creation; an agent's doc is finished within seconds. Test docs are not recorded; their
  ids and titles are kept in `record.json` under `notes.skipped_tests`.
- Body: the doc exported as Markdown, embedded images replaced by `(image)`, then its
  comment threads, resolved ones marked.
- Frontmatter: `people:` (people already in `people/` the doc is shared with), `source: gdoc <account>`,
  `gdoc:`, `title:` and `written_by:`.

Notes don't trigger generation; Clerk reads them as context.

## Calls

`calls.py <note id>` runs the [summarize-call](https://github.com/you/dotfiles/blob/main/skills/summarize-call/SKILL.md)
skill's pipeline: [`jobs/call.md`](../desk-pipeline/jobs/call.md) tells Claude to follow
the skill's Steps 2–9 from the server's clone of dotfiles (`~/best/stash/dotfiles`,
pulled before each call), so the skill and the server share one set of instructions,
references and `granola.py`. For each call it:

1. cleans the transcript and writes the summary, filed as
   `comms/YYYY-MM/<date>-<slug>-sum.md` and `-trans.md`;
2. creates the Google Doc with Summary and Transcript tabs, in the Work account
   for Work calls and the personal one otherwise;
3. shares it as a writer with every participant whose email it confirmed, with Google's
   notification email on (`share_call_docs` in `config.json`);
4. commits to desk and DMs Alejo one line with the doc link and who it was shared with.

A call is processed once Granola stops updating its note (5 minutes), so a call appears
about 20 minutes after it ends. A failed run, including one that crashed, is retried
once; after the second failure Clerk DMs Alejo the call and the reason. Status is in
`calls/<note id>.json` in the data folder. The skill stays the manual fallback for a
call the server missed.

## Generated work

`generate.py` runs Clerk, the agent that writes `generated/`: Claude with [`jobs/generate.md`](../desk-pipeline/jobs/generate.md)
hourly from 09:40 to 22:40 London time when recording brought new conversations, and
every morning at 07:30. It reads the new conversations, the next two days of calendar
and past decisions, and creates whatever items it judges useful in
`generated/YYYY-MM/<date>-<slug>.md`, with `people:`, `from:`, `why:` (the trigger) and
`next:` (the proposed action); the body's first line repeats `from:` as a relative link.
It runs with full access and Alejo's Chrome, like reply runs, so it can build and test
solutions and create GitHub repositories. [`generate-settings.json`](../desk-pipeline/generate-settings.json)
denies Chrome clicking and typing and every connector tool that writes; its brief keeps
destructive GitHub actions and anything else others would see waiting for Alejo's
approval.

Its instructions: be proactive; whenever someone tells Alejo about a problem, deliver a
solution, built in full when one can be inferred; make each item cheap to judge from its docket line and
as short as it can be; take facts only from `comms/`, `sent/` and the notes Alejo wrote; stop
producing what Alejo keeps dropping or ignoring; revise an item until it has
`closed:` or `draft:`.

**Item status.** An item is open until it has `closed:` (the date) and `outcome:`
(`done` or `dropped`, with `reason:` when dropped). Approving an item that needs nothing
sent closes it as done. Approving a send adds `drafted:` (date and time), `draft:` (the
Gmail draft link, or `slack`) and `send_thread:` (`gmail/<thread id>` or
`slack/<team>/<channel>/<ts>`); the item stays open, and on the docket, until
[send detection](#detecting-sends) sees Alejo's message in that thread.

**Recurring tasks** are briefs in [`recurring/`](../desk-pipeline/recurring/), each with
the weekdays it runs (`days:`), the item text, and what to do when Alejo answers. The
07:30 run creates that day's item. The first is the Friday
grocery order (the brief is not included here): once Alejo answers, the
server fills the trolley in his Chrome up to checkout, and he places the order and pays.

The 07:30 run also moves items still open after 30 days to `generated/archive/YYYY-MM/`
with `archived:`.

## Queued items

Alejo can put anything on the next docket: a `requested/` item with `queued:`, the date of
the first docket that should show it. The docket lists it with the generated items until it
has `closed:`; replies, skips, snoozes and detected sends treat it the same way. Three
ways to add one:

1. In Slack: a message to Clerk that says "queue", "for the docket" or "tomorrow" becomes a
   queued item for tomorrow's docket, and Clerk confirms in one line
   ([`jobs/reply.md`](../desk-pipeline/jobs/reply.md)). This needs a docket from the last
   seven days to reply to.
2. From any agent session: the `queue` skill in dotfiles writes the item from the
   session's context, with the command to resume the session, then commits and pushes.
3. By hand: write the file in `requested/` with `queued:`.

## Daily docket

At 08:00 in the time zone of Alejo's primary Google Calendar (Europe/London; re-read on
every run, so it follows his travel), `docket.py` builds the docket and sends a Slack DM
in the Team workspace from Clerk, the Slack app's bot (its token is the `Team
Slack API` item), linking to the [docket page](#docket-page). Claude
([`jobs/docket.md`](../desk-pipeline/jobs/docket.md), read-only) writes the entries, most
urgent first, each a decision with a recommendation: who · what, why now, the recommended
action and whether it means do, skip or snooze, a suggested snooze date, and a few
sentences of detail. Entries Alejo would act on the same way (small notices he'd ignore,
threads about the same event) are one entry.

It lists:

1. every generated item without `closed:`, including drafts waiting to be sent; an
   item with `show_from: <date>` waits until that date;
2. mail that needs Alejo, which replaces the mail digest: threads in the personal inbox
   (the sorter keeps only mail needing action there), errands waiting on him, and what
   was done with mail he forwarded to `you+ai@gmail.com`. Mail he skipped or
   snoozed on the page stays out (`page-decisions.json`);
3. open frictions, last.

Unimportant entries with nothing pressing are shown only on Fridays (`weekly_day` in
`config.json`), like the old weekly mail summary; other days the DM says how many wait.

On a day with nothing pending and no broken source, no message is sent. If the docket fails, Alejo gets one
DM saying so and it retries every 15 minutes.

With `docket_page_dm` in `config.json` set to `false`, the DM lists the entries as
numbered lines instead of only linking to the page.

### Docket page

`docket_page.py` (`desk-docket-page.service`, `127.0.0.1:8773`) serves
`https://agent-server.your-tailnet.ts.net/docket` through Tailscale Serve, tailnet only.
It shows the latest docket, or `?d=<date>`. Keys: ↑↓ move, → shows detail and links,
Space takes the recommendation, `s` snoozes to the suggested date, `S` opens a date
picker (arrows move by day and week, Enter snoozes), Enter opens an instruction box
(Enter sends), `x` skips, `u` undoes, `o` opens the source.

The page only queues actions, in `page-actions/<docket>.json`. Every 2 minutes
`replies.py` applies those at least a minute old, so undo has time to work:

- skip: a generated item gets `closed:` and `outcome: dropped`; a mail thread is archived and recorded in
  `page-decisions.json`;
- snooze: a generated item gets `show_from:`; a mail thread is archived, recorded, and
  listed in the mail data folder's `snoozed.json`, from which the sorter returns it to
  the inbox on that date;
- go on a "do" entry, and instructions, start the same Claude run as a reply.

What was done is posted in the docket's Slack thread.

### Replies in Slack

Alejo can also reply in the thread, e.g. "send 2 after cutting the pricing section, 4 for
Friday's call, drop 5 because she already chose a provider". Every 2 minutes
`replies.py` picks up new replies (it adds 👀), runs Claude with
[`jobs/reply.md`](../desk-pipeline/jobs/reply.md) with full access and Alejo's Chrome,
commits, and answers in the thread with what it did, so a misreading can be corrected
with another reply:

1. Approved items with nothing to send are closed as done, after any edit he asked for;
   a new use updates `next:`.
2. Dropped items are closed as dropped, with his `reason:`.
3. Items to send get a Gmail draft in the account and thread the conversation used, or,
   for Slack, the text in the thread ready to paste, plus `drafted:`, `draft:` and
   `send_thread:`; they stay open until he sends. An item that should go as a Google
   Doc gets one, unshared, recorded in `gdoc:`.
4. Recurring items follow their brief; mail entries follow the mail assistant's brief,
   including errands.

## Detecting sends

`record.py` treats a message from Alejo as a send of an item when:

- it is his first message in the item's `send_thread:` after its `drafted:` time (for a
  Slack thread, a top-level message in the same channel also counts); the message text is
  what was sent; or
- it links a `generated/` or `requested/` item (its GitHub page or `/o` link) or the
  item's `gdoc:`; the Google Doc exported as Markdown at that moment, or the file as it
  was in git when the message went out, is what was sent.

It then:

1. copies what was sent to `sent/YYYY-MM/<send date>-<slug>.md`, with `from:` and
   `source:` pointing to the item and `via:` to the message;
2. closes a generated or queued item as done.

Attachments aren't matched to items.

## Opening items

Docket links are `https://agent-server.your-tailnet.ts.net/o?p=<path relative to ~/best>`,
served by `open.py` (`desk-open.service`, `127.0.0.1:8772`) through Tailscale Serve, so
they work only on devices on the tailnet. The page rejects absolute paths, `~`, `..`, and
paths that resolve outside a clone under `/home/agent/best`.

Before showing a file, the page fast-forwards its clone if the clone is behind its
upstream and has no uncommitted changes; if it can't, it shows the server's copy with a
one-line notice. The page looks like a Umi Markdown pane: a 30-point bar with the file's
icon, "folder / name", Save (in Source), Preview / Source and GitHub; Markdown rendered
with Umi's preview style (raw HTML shown as text, front matter collapsed to one muted
line that opens to a table of its keys, relative links and links into `~/best` turned into
`/o` links). Other text files open only as source, as in Umi; folders list their entries,
followed by their `README.md`. The style is copied from Umi's `UmiMarkdownStyle.swift` and
`UmiPaneHeader.swift`; `open.py` says which values come from where. The Roboto font is
served from `desk-pipeline/o-assets/` (OFL).

Inside Umi (a web pane, whose origin is in Umi's `umi-web-origin`), the page hides its bar:
Umi's header shows the path and the Preview / Source switch, the page posts its state to
Umi and Umi switches it (Umi's SPEC E-12). Save then floats at the top right in Source.

Source shows the text with line numbers; Save or ⌘S sends the text with the sha256 of the
version loaded. The server refuses with 409 if the file changed since, and the page offers a
reload while keeping the draft. Drafts stay in the browser's localStorage until saved.
A save fast-forwards the clone, writes the file, commits only that file as
`Edit <path> from /o`, then pulls with rebase and pushes, all under the jobs' `git` lock.
If the push fails, the commit stays on the server and the page says so.

Anyone on the tailnet can read. Saving needs the `Tailscale-User-Login` header that
Tailscale Serve adds to be `you@gmail.com`. The page's Content-Security-Policy
allows only its own nonce-tagged script and images from the server itself.

## Retiring the mail digest

Done on 4 November 2026, by hand, because the morning generation had failed on 3 and 4
November and the automatic check needs three clean runs: `gmail-digest.timer` is
disabled, `gmail-sort-morning.timer` (the 07:00 sort without the digest) is enabled, and
`/mail` is gone from Tailscale Serve. The review page's process keeps running because it
watches for mail forwarded to `you+ai@gmail.com`. `retire_mail_digest.py` and its
timer are kept for the record; the timer is disabled.

## Running it

| Unit (user `agent`) | When | Does |
|---|---|---|
| `desk-record.timer` | every 15 min | `record.py`: Gmail, Slack, Granola, Google Docs; send detection |
| `desk-call-<note>` | per call, started by `record.py` | `calls.py` |
| `desk-generate.timer` | hourly 09:40–22:40 London | `generate.py` if there are new conversations |
| `desk-docket.timer` | every 15 min | `docket.py`: 07:30 generation, 08:00 docket |
| `desk-replies.timer` | every 2 min | `replies.py` |
| `desk-open.service` | always | `/o` page |
| `desk-docket-page.service` | always | `/docket` page |

Code is in `/home/agent/work/clerk/desk-pipeline`, a checkout of this repository. State and logs are in
`/home/agent/.local/share/desk-pipeline/`: `record.json` (per-source progress),
`state.json` (DM channel, pending conversations, last docket), `source-health.json`, `dockets/<date>.json`
(each docket's numbered entries and thread; `<date>-preview.json` from `docket.py --preview`,
which the page shows with actions off), `page-actions/`, `page-decisions.json`, `docket-runs.json`, `calls/`, and every
Claude run's JSON output in `logs/`. Settings are in `config.json`.

Deploy from the Mac: push, then pull on the server. Runs that edit the checkout commit and
push from it, so don't rsync over it.

```bash
git push
ssh agent-server 'sudo -iu agent git -C /home/agent/work/clerk pull --rebase -q'
ssh agent-server 'sudo -iu agent bash -c "cp ~/work/clerk/desk-pipeline/systemd/desk-*.{service,timer} ~/.config/systemd/user/ && XDG_RUNTIME_DIR=/run/user/\$(id -u) systemctl --user daemon-reload"'
```

Run a step by hand as `agent` from `~/work/clerk/desk-pipeline`: `python3 record.py
[--only gmail|slack|granola|notes] [--no-commit]`, `python3 calls.py <note id> [--force]
[--no-share]`, `python3 generate.py [--morning]`, `python3 docket.py --test` (sends a test docket),
`--dry-run` (prints it) or `--preview` (saves it for the page, sends nothing).

To test source alerts, run `python3 record.py --only slack --test-alerts --bad-credential
slack-work` twice (the route's service is called directly with a made-up token; one
DM labelled TEST), `python3 docket.py --dry-run --test-alerts` to see the docket's line,
then `python3 record.py --only slack --test-alerts` for the recovery DM. Test runs keep
their state in `source-health-test.json`.

Secrets reach the jobs only through broker routes, which read these `server-agents`
items with `op-agent` and re-read them every 5 minutes, so rotating a key needs only a
vault update:

| Route | 1Password item (vault `server-agents`) | Fields |
|---|---|---|
| `granola` | `GRANOLA_API_KEY — desk-pipeline` | `credential` |
| `anthropic` | `ANTHROPIC_API_KEY — personal-apps` | `credential` |
| `slack-bot` | `Team Slack API` | `bot_token` |
| `slack-team` | `Slack browser session team` | `xoxc`, `xoxd`, `user_agent` |
| `slack-work` | `Slack browser session work` | `xoxc`, `xoxd`, `user_agent` |

The browser-session routes allow only Slack's read methods, so nothing can post as
Alejo; the bot route can post, react and remove its own reactions only as the bot. When a
browser session expires (Slack signs it out), the [source alert](#recording-conversations)
says so; refresh the item from the Mac's `use-slack` setup.

## Measures after two weeks

Computed from desk frontmatter and `sent/` on 15 November 2026:

1. Share of generated items closed as done, and share eventually sent.
2. Time from creation to `closed:`: median and 90th
   percentile, plus the number archived with no decision.
3. Discard reasons, grouped by trigger (`why:`).

## Open questions

1. WhatsApp: recording needs the bridge, still open in
   [the server setup](/Users/you/best/stash/server/docs/setup.md#remaining-steps).
