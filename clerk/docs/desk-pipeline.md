# Desk pipeline

The server records Alejo's conversations into `~/best/systems/desk/comms/` and his Google Docs
into `notes/`, copies docs other people share in those conversations into `comms/`, files each Granola call with a shared Google Doc, prepares work it expects him to want in
`systems/desk/generated/`, and at 8 am publishes the docket on the [docket page](#docket-page),
listing what awaits his decision. He acts on it there, with keys or in plain language, and
the server applies it and shows what it did on the same page. It drafts and Alejo sends;
the server notices the send and files a frozen copy in `sent/`.

Status: running since 31 October 2026. The first docket went out on 1 November 2026 at
08:00, under the name "Digest". Until 17 November 2026 it went out as a Slack DM from Clerk,
the pipeline's Slack bot, and Alejo could answer in its thread; since then the page is the
only way in; the pipeline's one Slack message is the review request for a call recorded to share ([Calls](#calls)). Code: [`desk-pipeline/`](../desk-pipeline/); operation: [Running it](#running-it).

## Who receives anything

The server sends nothing to anyone except call docs, shared with the call's participants
with Google's notification email (Alejo's standing authorization). This is the only message
other people get.

Alejo himself gets one kind of message: after each filed call, one email from and to
`you@example.com` with the call's doc and the links he could share with the other
participants ([Calls](#calls)). Everything else the server has for him is on the [docket
page](#docket-page): the docket, what his actions there did and the reply runs' answers
(the answers strip), and alerts that need him now (a source or job failing twice, a call
that couldn't be filed, the docket failing), at the top of the latest docket. Nothing that
only reports: no line per filed call, no recovery notices.

Everything else is a draft for Alejo: Gmail drafts, unshared Google Docs, Slack text to
paste, a Waitrose trolley left at checkout.

## How this fits the server

- Everything runs as the `agent` user under systemd user units. Slack, Granola and
  Anthropic calls go through the [credential broker](/Users/alejo/best/systems/server/docs/setup.md#agent-user)'s HTTP routes;
  `gog` and git pushes go through the broker too, so no job holds Alejo's tokens.
- Agent work runs as `claude -p` on the server's Claude plan login, with the latest Opus
  (`--model opus`). The Anthropic API (personal Console key, broker route `anthropic`)
  is used only for bulk Haiku calls: deciding whether an email thread is a person
  writing (`claude-haiku-5-5`). No spending cap.
- Every source is polled from the server; nothing needs a webhook endpoint.
- The [mail assistant](../mail/AGENTS.md)'s
  sort and errands runs continue as before. The docket replaced its mail digest on
  4 November 2026.

## Desk and who writes what

[`~/best/systems/desk/AGENTS.md`](/Users/alejo/best/systems/desk/AGENTS.md) defines the layout and the
shared frontmatter. The server's clone is `/home/agent/best/systems/desk`, so paths relative to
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
| `links/` | Server ([Links](#links)) |
| `calendar/` | Server ([Calendar](#calendar)) |

Every file the server copies from outside (a thread, a call, a Google Doc, a day's pages
or events) carries `synced:`, when its copy was last brought in line with its source
(`lib.stamp_synced`: the stamp changes only when the content does, so a pass that finds
nothing new rewrites nothing). Desk's rule 9 is why: mirrors are checked copies, items
are documented claims, and state is read from the first kind only.
| `people/` | Server adds files and identities; Alejo edits any of them |
| `links/` | Server ([Links](#links)); its last 3 days are rebuilt each hour, so edits there are overwritten |

When a rebase conflicts, Alejo's version wins (`pull --rebase -X ours`) and the server
redoes its change on the next pass if it still applies.

**Leftovers.** Before every pull, the sync commits whatever is uncommitted in the clone,
whichever job left it, so a stray file can't block the jobs.

**Clone repair.** When a job can't pull or push desk (a rebase left half done, a conflict `-X ours` can't settle, a rejected push), `lib.repair_clone`
runs an agent ([`jobs/repair.md`](../desk-pipeline/jobs/repair.md)) on the clone while the
job holds the git lock, then the job tries again and goes on. The agent reads what is
there, commits real work, finishes or redoes the rebase and pushes. It has only git, Read
and Edit ([`repair-settings.json`](../desk-pipeline/repair-settings.json) denies the git
commands that discard work), and before it starts every changed or untracked file, the diff
and the state are copied to `repairs/<time>-<clone>/` in the data folder, with HEAD kept
as `refs/repair/<same name>`. Each repair is recorded in the
[frictions log](../frictions.md) as an open entry (what it did, which job caused it, the
fix), so the docket shows it; the same cause again adds to that entry's `seen:`. When the
agent judges a case unsafe it changes nothing and the entry says what Alejo must decide;
the job then fails as before, and while the clone stays in that state the agent isn't run
again for 6 hours (`repairs.json`). It also isn't run while a generation, reply or call
agent is working in the clone, whose half-written changes aren't leftovers: the blocked job
fails once and its next run retries. `commit_frictions` does the same for the code checkout
when the frictions log can't be pushed. The clones' remotes are broker routes
(`127.0.0.1:8790/github/...`), so when a sync fails with a connection error to the broker,
or `GET /_status` doesn't answer, no agent is run: the job checks the broker again over
about 2.5 minutes (`BROKER_WAITS`), retries the sync once it answers, and otherwise fails
with an alert on the docket page that the broker is down, once per outage (`broker.json`).
The agent runs with `--add-dir` on its snapshot folder: in don't-ask mode a Bash command
naming a path outside the clone is refused, along with the compound command around it.
Test: `python3 desk-pipeline/tests/test_repair.py`.

## Recording conversations

Every 15 minutes (`desk-record.timer`), `record.py` polls:

1. **Granola.** Each new call starts `calls.py` in its own unit; see [Calls](#calls).
2. **Gmail** for `you@example.com` (`gmail_accounts`; `you@work.example` was removed when Google deleted it, Dec 2026), through `gog`,
   across every inbox tab. It keeps a thread when Alejo
   wrote in it to a person (forwards and unsubscribe mail don't count), drops it when
   every other sender is automated (list headers, `noreply`-style addresses), follows
   the mail sorter's label on the personal account (`1 People` keeps, the others drop),
   and otherwise asks Haiku whether a person wrote it.
3. **Slack**, in AI Uplift for EA, with Alejo's browser-session tokens:
   every DM and group DM; every thread he posted in or was mentioned in; and in channels
   he posted in during the last 90 days, every message. The engaged-channel list is
   recomputed daily. Threads are followed for 14 days after their last message. The
   DM with Clerk (the bot that sent the docket until 17 November 2026) isn't recorded.

WhatsApp isn't recorded yet. The first pass recorded the previous seven days.

**Source alerts.** Each pass records whether each of the five sources (two Gmail
accounts, Slack, Granola, Google Docs) worked, in `source-health.json`. On a source's
second failure in a row, an alert gives Alejo one line: the source, the error in
plain words and the fix, e.g. "AI Uplift Slack session expired (invalid_auth): on the Mac,
run `~/best/systems/clerk/bin/refresh-slack-session ai-uplift`". Expired credentials (Slack `invalid_auth` and similar, Google sign-in
errors, Granola 401/403) get their fix; timeouts, 5xx and rate limits are called likely
temporary. It is raised once while the source stays broken, and the latest docket's page
shows the same line at the top until it recovers, which is only logged.

**Job alerts.** Recording, generation (hourly and the 07:30 run) and reply runs record each
run's outcome in `job-health.json`. On a job's second failure in a row, whatever the cause,
an alert gives Alejo the job and its first error line, once; the recovery is only logged.
The 07:30 run has its own entry, `generate-morning`, and alerts on its first failure, since
it runs once a day: a failed one is retried on the next `desk-docket` runs, up to three
times a day (`generate_tries` in `docket-runs.json`), but not while the 08:00 docket is due
and unpublished, so the docket goes out on time either way. Reply,
generation and call runs commit every desk folder they changed, failed runs too, since their
agents can edit anything; an uncommitted change would block every job's next pull.

**Frontmatter check.** After each generation and reply run, `check_frontmatter` first
double-quotes any top-level value holding ` #` (YAML would read the rest as a comment and
cut the value with no error) and commits that, then parses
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

Each pass also records the Google Docs Alejo owns in `you@example.com` into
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

## Google Docs shared with Alejo

Each pass also copies Google Docs that other people own and that are linked in a comms
item from the last 90 days (`notes_backfill_days`). The copy sits in the same folder as
that item, as `<item's date>-<slug>.md`, so a doc linked in an email thread is filed
beside the thread.

- Each pass also copies Docs in each account's "Shared with me" that someone in `people/` owns and
  that were edited in the same 90 days, so docs that arrive without a recorded message linking them
  are filed too: Google's "shared with you" emails (dropped as automated mail) and links pasted into
  a call's chat, which Granola doesn't record. Such a doc goes beside that day's item with its owner,
  a call summary first, or else on its own under the date Drive says it was shared, with no `from:`.
- Each copy also gets `shared_by:` (Drive's sharer, else `unknown`), `shared:`, `arrived_via:`, `size:` and
  `closeness:` (desk AGENTS.md rule 12), recomputed on each rewrite; fields added later (`gist:`) are kept.
- Last, it copies Docs Alejo opened in Chrome (any Docs link in desk `links/` day files from
  the same 90 days, public docs included) that no rule above filed, into
  `links/docs/YYYY-MM/<date first opened>-<slug>.md` with `source: gdoc-opened <account>` and no
  `from:`. They are tracked and kept current like the others.
- Docs owned by one of Alejo's accounts, docs already in a desk item's `gdoc:`, and links
  inside shared-doc copies are left out.
- The doc is opened with the Gmail account that received the message, then with the other
  accounts. A doc no account can open is tried again after 24 hours.
- Body: a `[from]` link to the message item, the doc exported as Markdown, then its
  comment threads.
- Frontmatter: `people:` (the owner and last editor, when already in `people/`),
  `source: gdoc-shared <account>`, `gdoc:`, `title:`, `owner:`, `from:`, and `modified:`,
  the doc's last edit as Drive reports it. To check a copy is current, compare
  `modified:` with `gog drive get <id> --fields modifiedTime`.
- Every tracked doc is checked each pass. A text edit changes Drive's `modifiedTime`, and
  the doc is exported again once nobody has edited it for 30 minutes. Comments leave
  `modifiedTime` and `version` unchanged (tested 9 November 2026), so each pass also
  lists the comments and rewrites the copy when they differ from it.
- When no account can open the doc any more, the copy keeps its last text and gets
  `access: lost`; the field goes away if access comes back.
- Progress is in `record.json` under `shared`: `docs` (tracked), `skipped` (Alejo's own)
  and `unreachable`.

Shared docs don't trigger generation; Clerk reads them as context.

## Removing items

Slack channels named `zz-…` are test channels (the slk benchmarks) and are never recorded. To remove an item
for good, delete it from desk and add its `thread:` key (Gmail, Slack) or Google Doc id (notes, copied docs)
to desk `.dropped`, one per line with a `#` comment; every writer skips what is listed there.

## Gists

At the end of each pass, `annotate()` gives a `gist:` (one line on what the item is and what it is for, not its details, and never how it relates to Alejo) to
every copied doc that lacks one and to conversations, notes and sent items dated in the last 7 days that lack
one, with Haiku. The same call sets `projects:` to the purpose tags the item serves, from desk's `tags.json`
(written on the Mac by the `desk-tags` skill from the `Purpose:` lines in `AGENTS.md` files under `~/best`), and
`tagged:` to a short hash of that file. For copied docs it also adds `people:` (everyone the doc is by or about).
Then up to 40 items never tagged (mostly `requested/` and `generated/` items, which get no gist) get tags only.
Old `projects:` values that are still tags are kept, renamed ones mapped (`OLD_TAGS`), the rest dropped. Call
transcripts are skipped: their summary has the gist and tags. A gist is written once and not redone when the item
changes. Annotated files are committed but not added to `new_comms`, so a gist alone doesn't send an item to
generation. `record.py --annotate-since YYYY-MM-DD` backfills older gists; `record.py --tag-backfill` re-tags every
item not tagged with the current `tags.json`; `record.py --retag TAG` re-tags the items carrying one tag.
The gist-and-tags call runs Sonnet (`judge_model`) through `claude -p` on the server's Claude plan
(`lib.plan_model`): Haiku 5.5 forced wrong tags onto items that fit no purpose.

## Calls

`calls.py <note id>` runs the [summarize-call](https://github.com/alejoacelas/dotfiles/blob/main/skills/summarize-call/SKILL.md)
skill's pipeline: [`jobs/call.md`](../desk-pipeline/jobs/call.md) tells Claude to follow
the skill's Steps 2–10 from the server's clone of dotfiles (`~/best/systems/dotfiles`,
pulled before each call), so the skill and the server share one set of instructions,
references and `granola.py`. For each call it:

1. cleans the transcript and writes the summary, filed as
   `comms/YYYY-MM/<date>-<slug>-sum.md` and `-trans.md`;
2. creates the Google Doc with Summary and Transcript tabs, in the [org] account
   for [org] calls and the personal one otherwise;
3. shares it as a writer with every participant whose email it confirmed, with Google's
   notification email on (`share_call_docs` in `config.json`);
4. commits every desk folder the run changed (it also closes the call's prep item) and keeps its open questions in its status file. It raises no alert: the next
   docket gets the calls filed since the previous one that left questions, and gives an
   entry to those Alejo must act on;
5. emails Alejo, from and to `you@example.com` only, the doc link, the links hinted
   at in the call and at most 7 others he could share, picked from his Google Docs (both
   accounts), desk `sent/` and his notes, his public repositories and [`links/`](#links),
   each marked private when only he can open it (the skill's Step 10 and
   `references/call-links.md`; the run returns the links and `calls.py` sends, after the
   doc is shared; `call_links_email` in `config.json`). A failed send leaves the call
   filed, with `email_error` in its status. `python3 calls.py <note id> --email-preview`
   prints a filed call's email without sending it.

A call recorded to share with people who weren't on it (Alejo publishes the notes to a group) is
prepared for the guest, who reviews it before anyone else reads it. A subagent in the run decides
this from the call and Alejo's earlier messages with the guest; the test and the preparation are in
the skill's `references/share-prep.md`. The run proposes the cuts as
suggested edits (the server's `gog` hands `--suggest` calls to a build of gog PR #1355, see the
server's setup doc), flags lines the guest may want out as comments, adds a comment that Alejo hasn't reviewed the doc
yet, shares it with the guest like any other call doc, and returns `to_share`.
`calls.py` then sends Alejo a direct message from the Clerk bot (`slack_dm_alejo`, the `slack-bot`
route) with the doc, the reason and each guest's email, so he reviews it and then messages the guest. If
the message fails, the same text becomes an alert on the docket page.

A call is processed once Granola stops updating its note (5 minutes), so a call appears
about 20 minutes after it ends. A failed run, including one that crashed, is retried
once; after the second failure an alert gives Alejo the call and the reason. Status is in
`calls/<note id>.json` in the data folder. The skill stays the manual fallback for a
call the server missed.

## Links

`links.py` files the pages Alejo reads in Chrome into desk `links/` (format in its
`README.md`): `links/<work|other>/YYYY-MM/YYYY-MM-DD.md`, one section per sub-split. Its
sources come from the Mac's day timeline job (`com.alejoacelas.day-timeline`, hourly,
`day-timeline/publish` in this repository):

1. `/srv/agent-share/chrome-history/visits.json`: the last 3 days of every Chrome
   profile's history with full URLs (`day-timeline/chrome_export.py`), copied by `publish`.
2. The day timeline page (`127.0.0.1:8777`): visits with title and site but no URL, for
   pages the export lacks.

It skips his own apps, inboxes, logins, searches, banks and feeds and drops query strings
except page-naming ones. Domain rules class the clear sites; Haiku classes the rest (a
tweet by its topic), cached in `links-classes.json`. Each run rebuilds the last 3 days
from `links/<date>.json` in the data folder, so reruns are idempotent, and commits
`links/` when a file changed. `python3 links.py --dry-run [--days N]` prints the files;
`--days 14` backfills from the timeline.

Other routes to the history were ruled out: Chrome extensions can't read
`chrome://history`, Google offers no Chrome Sync history API without a new OAuth consent
(the Data Portability API), and X bookmarks need a paid X API token. Tweets he opens are
in the history.

## Calendar

`calendar_sync.py` (`desk-calendar.timer`, hourly at :20) copies the primary calendar of
Alejo's personal Google account into `calendar/YYYY-MM/YYYY-MM-DD.md`, one file per day
that has events, from 14 days back to 60 days ahead: time, title, guests with their
answers, his own answer, place or video link, the event's link and when it last changed.
A day whose events were moved or deleted loses its file, so the window always matches the
calendar; older files stay as they last were. `--dry-run` prints the files.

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

**Sources.** Every way something reaches Alejo has a file in
[`sources/`](../desk-pipeline/sources/) ([`sources.py`](../desk-pipeline/sources.py) gives
the format): asks, which post an item each time they're due, like the Friday
[Waitrose order](../desk-pipeline/sources/waitrose-order.md); checks, which post only when
they find something, like the Mac's tidy-ups (`mac/tidy-checks`) and `commit-leftovers`;
the always-on streams (mail, generated items, frictions); pings outside the docket; and
the rules about when things show. The 07:30 run creates the items of the asks due that
day. Items carry `source:`, and docket entries get `source` and `kind` (decision, send,
ask or notice). The docket page's Recurring view lists every source with its schedule,
next date and what it raised in the last 30 days; the reply run follows a source's "When
Alejo answers" or "When Alejo approves" section.

**Usage review.** On the day [`sources/patterns.md`](../desk-pipeline/sources/patterns.md)
names (Friday), the morning run computes statistics on how Alejo used the docket over 30
days ([`stats.py`](../desk-pipeline/stats.py): hit rate per source, recommendations taken,
by section and weekday, entries shown without action) and an agent
([`jobs/patterns.md`](../desk-pipeline/jobs/patterns.md)) adds findings and suggested
changes, saved as `patterns/<date>.json`. The page's Patterns view shows them; Alejo takes,
skips, snoozes or instructs each suggestion as on the docket, and the reply run applies
approved ones to the pipeline and answers in that review's answers strip.
`python3 patterns.py` runs a review at once.

The 07:30 run also moves items still open after 30 days to `generated/archive/YYYY-MM/`
with `archived:`; nothing reads the archive again except the Done view. A snoozed item's 30
days count from its `show_from:` date, so one snoozed ahead stays; todos and items with
`draft:` or `send_thread:` (waiting for send detection) are never archived.

## Slack post drafts

`post_drafts.py` (`desk-post-drafts.timer`, daily at 07:10 London time) runs GPT Astra
through Codex, read-only, in desk with [`jobs/post-drafts.md`](../desk-pipeline/jobs/post-drafts.md).
It picks up to 2 things Alejo read or watched in the last 2 days that he would plausibly
share in #too-much-ai or #ai-enablement-champions and predicts each post, as in the
predict-slack-posts eval (`work/projects/2026-12-07-predict-slack-posts`), where Astra did
best. Each draft becomes `generated/YYYY-MM/<date>-post-<slug>.md` with `unasked: true`, so
the docket shows it in its optional section; the post sits under "## Slack draft", ready
for the page to copy. `post-drafts.json` in the data folder holds the URLs drafted, so none
is drafted twice. What approval does is in [`sources/post-drafts.md`](../desk-pipeline/sources/post-drafts.md).

Codex runs with `CODEX_HOME` set to `codex-home/` in the data folder, which holds only a
copy of `~/.codex/auth.json`, so `agent`'s global Codex instructions don't change how it
writes. The job copies the login in when the original is newer and back when the run
refreshed it. `python3 post_drafts.py --dry-run` prints the items and writes nothing.

## Queued items

Alejo can put anything on the next docket: a `requested/` item with `queued:`, the date of
the first docket that should show it. The docket lists it with the generated items until it
has `closed:`; replies, skips, snoozes and detected sends treat it the same way. Three
ways to add one:

1. On the docket page: a message typed after `/` that says "queue", "for the docket" or
   "tomorrow" becomes a queued item for tomorrow's docket, and the answer confirms it in one
   line ([`jobs/reply.md`](../desk-pipeline/jobs/reply.md)).
2. From any agent session: the `queue` skill in dotfiles writes the item from the
   session's context, with a link that reopens the session in BB,
   then commits and pushes.
3. By hand: write the file in `requested/` with `queued:`.

An item carries its session link as `bb:` (from `bb later link`, written by the `queue`
skill in a BB thread). The docket copies it onto the entry's refs: the page shows "Work on
this in BB" in the entry's links (key `w`). It opens the thread in the BB app, and only on
the Mac that runs BB; `bb_web:` (from `bb later link --web`) is the same thread on BB
Connect, shown beside it as "from another device". Items queued before 27 Nov 2026 carry
`umi:` lines from the retired Umi app; the docket ignores them.

An item with a review page can carry `page:`, the page's `/o?p=…/page.html&run=1` link.
The docket then links the entry to the page instead of the item's folder: "Open the page"
in its links, and `o` opens it.

## Daily docket

At 08:00 in the time zone of Alejo's primary Google Calendar (Europe/London; re-read on
every run, so it follows his travel), `docket.py` builds the docket and publishes it on the
[docket page](#docket-page) (`dockets/<date>.json`); nothing is sent. Claude
([`jobs/docket.md`](../desk-pipeline/jobs/docket.md), read-only) writes the entries, most
urgent first, each a decision with a recommendation: who · what, why now, the recommended
action and whether it means do, skip or snooze, who can carry it out (`by`: the agent or
only Alejo), a suggested snooze date, and a few sentences of detail. Entries Alejo would act on the same way (small notices he'd ignore,
threads about the same event) are one entry.

It lists:

1. every generated item without `closed:`, including drafts waiting to be sent; an
   item with `show_from: <date>` waits until that date;
2. mail that needs Alejo, which replaces the mail digest: threads in the personal inbox
   (the sorter keeps only mail needing action there) and errands waiting on him. Mail he
   skipped or snoozed on the page stays out (`page-decisions.json`). Mail entries decided
   (skipped, done or dropped) in the last 30 days are passed to it as `mail_decided`, with
   title, sender and decision, and new threads on the same matter stay out unless they add a
   new deadline or ask; reply runs record their mail decisions there too, and add a
   `standing.md` rule when the matter keeps mailing;
3. open frictions, last. A friction or item that waits on a condition can carry
   `until:` (`route <name> live`, `file <path> exists`, `gmail sent <thread id>`,
   `unit <name> ok`); `until.py` runs those checks before the docket is built, and one
   that passes closes its entry (`status: fixed`, or `closed:` with `outcome: done`) so it
   isn't listed. `until.py` alone prints every waiting entry and what its check finds;
4. watches (`mail/AGENTS.md`) that errored or missed a run, as fix entries `watch:<id>`, added by
   `docket.py` itself. The page's count line says how many watches run ("N watches running");
   clicking it shows one line per watch (last run and result) and the systemd timers, read live
   by `docket_page.py` (`lib.running()`).

The run also gets `live`, what each capability in [capabilities.md](capabilities.md)
answered a moment before (`live.py`: broker routes and commands, whether the Mac answers,
the deputy runner, Chrome logins, the age of the copied data), so no entry asks Alejo for
something that already works. Status is never taken from an item's or a doc's prose.

Unimportant entries with nothing pressing are shown only on Fridays (`weekly_day` in
`config.json`), like the old weekly mail summary; other days the page says how many wait.

The page's count line also says how many mail threads the sorter archived on the docket's day or the
day before ("N mail filed"); clicking it lists them, one line each with a link to the thread, read
live from the sorter's `summary` records (`docket_page.filed`). Alejo asked for it on 2026-12-07 after a
reply was archived unseen.

From Friday 12:00 the page ends with a **mail roundup**: one sentence for each thread of the seven
days up to then that the sorter filed (archived, bulk or deleted) and that Alejo might have wanted to see,
in two to four sections (People, Events and Money first), at most 12. `mail_roundup.py` writes it to `roundups/<date>.json` with
[`jobs/mail-roundup.md`](../desk-pipeline/jobs/mail-roundup.md); `--day` writes an earlier one,
`--dry-run` prints it.

A day with nothing pending gets an empty docket, so the page never shows yesterday's as
today's. If the docket fails, Alejo gets one alert saying so and it retries every 15 minutes.

### Docket page

`docket_page.py` (`desk-docket-page.service`, `127.0.0.1:8773`) serves
`https://agent-server.example.ts.net/docket` through Tailscale Serve, tailnet only.
Anyone on the tailnet can read it; its actions need the `Tailscale-User-Login` header that
Tailscale Serve adds to be `you@example.com`, as saving on `/o` does, since an
instruction starts a full-access run. It shows the latest docket, or `?d=<date>`.

Keys. Actions on one entry have a single key; actions on the whole docket are in the Hyper
menu only. On an entry: ↑↓ move, → shows detail and links, ← hides them, `f` does what is
recommended, `r` hands the entry to the deputy, Enter opens an instruction box for the
agent (Enter sends), `d` marks it done (he did it himself), `x` skips, `s` snoozes to the
suggested date, `S` opens a date picker (arrows move by day and week, Enter snoozes), `u`
undoes, `o` opens the document or the prepared draft, `w` opens the entry's session link in
BB. Space does nothing. `/` opens a message box for the docket as a whole (on the phone,
tap "/ message" in the count line). ⌘⇧[ and ⌘⇧] go to the previous and next day, as in the
Plans app. Tap Hyper or press Hyper+Space to open the bottom command menu. It stays open
after release. Use a displayed key, click a command, or press `/` to search. Escape or
another Hyper tap closes it. The menu holds what has no bare key: `1`–`4` switch views
(Docket, Recurring, Patterns, Done), Tab toggles between the docket and Done, `c` clears,
`m` opens the message box. With the menu closed these run as Hyper+key, which the menu
shows as `;-1`, `;-C` and so on (`;` pressed with the key sends Hyper; the `hyper-menu`
skill in dotfiles has the pattern).
Escape in Recurring, Patterns or Done goes back to the docket.

**Who acts.** Each entry carries `by`, written by the docket job: `"agent"` when a reply run
can carry out the action as written, `"deputy"` when it sends to another person or needs
sudo (`docket.py` sets it on a "do" entry whose item has `draft:`), `"you"` when only Alejo
can (attend, read, decide, call, pay). The chip says what he does and with which key:
`approve · f`, `approve for deputy · r`, `do it yourself · d`, `skip · f`,
`snooze to <date> · f`. On a `"you"` or `"deputy"` entry `f` only shows a reminder of his
choices, and the server refuses a go on it. An entry
without `by`, from a docket published before 24 November 2026 or one where the job left it
out, keeps the earlier behaviour: the chip reads "do" and `f` starts a reply run.

**Prepared drafts.** An entry whose item has `draft:` and `send_thread:` carries `send`. On
it `o` opens the Gmail draft, or, for Slack, copies the draft text (the fenced block under
the item's `## Slack draft` heading, written by the reply run that drafted it), opens the
thread in the Slack app on the Mac (`slack://channel?team=…&id=…&message=…`; the web
permalink elsewhere) and says "Draft copied: paste and send". A Slack draft from before that
heading existed has no text to copy, and the page says so.

**The deputy.** The `agent` user, which runs the reply runs, cannot send mail or Slack to
other people. `deputy`, a second server user, can. Only its runner
(`https://agent-server.example.ts.net:8443`, [the server's docs](/Users/alejo/best/systems/server/AGENTS.md))
starts a deputy run, and only after Alejo confirms on a panel the runner serves. The page,
which `agent` writes, opens that panel in a frame over the docket and gives it the text;
Enter and Escape go to the panel. Three ways in: `r` on an entry sends the entry (title,
why, action, detail up to 600 characters, its refs) with "Carry out the recommended
action."; an instruction that starts with `sudo ` sends the entry with that instruction;
a `/` message that starts with `sudo ` sends that text alone. When the panel reports that
a run started from an entry, the page queues a `deputy` action on it, so the entry shows
"with the deputy" across reloads; `u` there explains that the run can't be undone from the
page. The runner puts the deputy's answer in the answers strip. The Recurring view lists
the runner's recurring deputy requests (text, schedule, last run) under "Deputy requests";
`x` on one, or its Revoke button, opens the runner's revoke panel. If the runner can't be
read, that section says so. The page sends no Content-Security-Policy, so nothing in
`docket_page.py` has to allow the frame or that fetch.

Every key has a touch equivalent (`tests/test_touch_equivalents.py` checks it): tapping an entry opens it, its buttons act, the queued chip undoes, and the hint keys (↵ send, Esc cancel, the date picker's arrows) can be tapped. Pulling down at the top of the docket (on the phone; `c` in the Hyper menu on the Mac) **clears** what doesn't need him now: entries done, skipped, snoozed, being applied or with an instruction sent, and the answers he has seen, except ones still waiting on him. The count line then says how many are cleared, and tapping it, or pulling again when nothing new is handled, shows them again; an entry whose action fails comes back by itself. The clearing is kept per docket in the browser's localStorage. Opened on the latest docket, it drops `?d=`, so a page
left open moves to the next morning's docket. On the Mac it is installed as a Chrome app
(Docket) and opened with ⌥D, a hotkey set in Raycast's settings.

In the / message box, the **answers strip** shows, one line each until clicked, newest first, what the page's actions did and
each reply run's answer, with what Alejo asked above it (`answers/<docket>.json`, written by
`lib.post`; the usage reviews have their own, `answers/patterns-<date>.json`). The page
renders the answers' links (Markdown or Slack's `<url|text>`), `code` and bold, and colours
the closing status line. **Follow up** on an opened answer (or ↑ in the empty box, which steps back through the answers, ↓ forward to a new request) ties the next message to that request: the page sends the answer's time and place in the strip, and the reply run is told it's a follow-up, with the earlier request and answer, so "yes, do that" continues that exchange. The latest docket's count line shows how many **alerts** there are, and clicking it shows them: current source, broker, job and docket failures, then events from the last two days such as
stopped actions and calls that could not be filed (`alerts.json`, written by `lib.alert`).

The **Done view** (`?v=done`; `4` or Tab in the Hyper menu) is laid out like the docket and lists what is
finished, newest closed first, grouped into today, yesterday, this week, this month and
earlier: desk items with `closed:` in `generated/` (its archive too) and `requested/`,
titled as the docket last showed them, with their outcome and reason; and mail, errands and
frictions Alejo skipped, marked done or took on the page, which have no desk item. Typing
filters it as he types (every word must appear in the title, why, next, reason, outcome,
path or people); Esc clears the search, then goes back to the docket. Since every printable
key types, the letter and number keys do nothing else there: ↑↓ move, → and ← show and hide
the detail, Enter opens the item.

The page only queues actions, in `page-actions/<docket>.json`. Every 2 minutes
`replies.py` applies those at least a minute old, so undo has time to work. Every action is
carried out once: one cut off by an error (desk can't be pulled, the reply run fails or
times out, a commit fails) goes back to `queued`, and so does one a dead run left `running`,
and the next run retries it at once. The action records what was already done (`done_line`
for a skip or snooze, `answer` once the reply run finished), so a retry only finishes it,
and a reply run retried after being cut off is told to check what the earlier attempt did.
When Claude rejects an expired login before running, the instructions stay queued without
using up an attempt. Local actions in the same batch still finish.
A retried action can't be undone; the page shows it as retrying. After three attempts
(`attempts`) it is stopped: its error goes in the answers strip and an alert says so.

- skip: a generated item gets `closed:` and `outcome: dropped`; a mail thread is archived and recorded in
  `page-decisions.json` with the entry's title, the sender, subject and the decision (done likewise);
- snooze: a generated item gets `show_from:`; a mail thread is archived, recorded, and
  listed in the mail data folder's `snoozed.json`, from which the sorter returns it to
  the inbox on that date;
- go (`f`) on a "do" entry, instructions and messages typed after `/` start a reply run;
- deputy: nothing is run here. The runner already started the deputy's run; the action is
  marked applied and noted in the answers strip, which also tells later reply runs to
  leave that entry alone.

What was done, and the reply run's answer, show in the docket's answers strip.

### Reply runs

A message after `/` can be anything he'd have said in reply to the docket, e.g. "send 2
after cutting the pricing section, 4 for Friday's call, drop 5 because she already chose a
provider". `replies.py` runs Claude with [`jobs/reply.md`](../desk-pipeline/jobs/reply.md)
with full access and Alejo's Chrome, giving it the docket, the same `live` checks, what he
asked earlier on that page with the answers shown, and the new actions; it commits, and the answer goes in the
answers strip, so a misreading can be corrected with another message:

1. Approved items with nothing to send are closed as done, after any edit he asked for;
   a new use updates `next:`.
2. Dropped items are closed as dropped, with his `reason:`.
3. Items to send get a Gmail draft in the account and thread the conversation used, or,
   for Slack, the text in the answer and under the item's `## Slack draft` heading, ready
   to paste, plus `drafted:`, `draft:` and `send_thread:`; they stay open until he sends.
   A reply run never sends to other people: Alejo sends the draft himself (`o` opens it),
   or hands the entry to the deputy. An item that should go as a Google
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

Docket links are `https://agent-server.example.ts.net/o?p=<path relative to ~/best>`,
served by `open.py` (`desk-open.service`, `127.0.0.1:8772`) through Tailscale Serve, so
they work only on devices on the tailnet. The page rejects absolute paths, `~`, `..`, and
paths that resolve outside a clone under `/home/agent/best`.
Links sent before the November 2026 move name `desk/...` or `areas/dotfiles/...`; the page
reads them as `systems/desk/...` and `systems/dotfiles/...` so they keep opening.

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

The page still carries the code for showing inside Umi, the retired terminal app, whose web pane hid the page's bar:
Umi's header shows the path and the Preview / Source switch, the page posts its state to
Umi and Umi switches it (Umi's SPEC E-12). Save then floats at the top right in Source.

Source shows the text with line numbers; Save or ⌘S sends the text with the sha256 of the
version loaded. The server refuses with 409 if the file changed since, and the page offers a
reload while keeping the draft. Drafts stay in the browser's localStorage until saved.
A save fast-forwards the clone, writes the file, commits only that file as
`Edit <path> from /o`, then pulls with rebase and pushes, all under the jobs' `git` lock.
If the push fails, the commit stays on the server and the page says so.

Anyone on the tailnet can read. Saving needs the `Tailscale-User-Login` header that
Tailscale Serve adds to be `you@example.com`. The page's Content-Security-Policy
allows only its own nonce-tagged script and images from the server itself.

**Item pages.** An `.html` file inside an item folder under `systems/desk/generated/` or
`systems/desk/requested/` (`systems/desk/generated/YYYY-MM/<item>/page.html`, not loose in the month
folder) runs as a page at `/o?p=<path>&run=1`; its source view has an "Open page" button.
Other HTML still shows only as source. The response's CSP is `default-src 'none';
script-src 'nonce-<per response>'; style-src 'self' 'unsafe-inline'; img-src 'self' data:;
font-src 'self'; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors
'none'`, and the server puts that nonce on every inline `<script>` in the file. So a page's
own inline scripts run, while external scripts (`src=`), inline event handlers
(`onclick=`) and requests to other hosts are blocked: pages are self-contained and use
`addEventListener`. A page records two kinds of thing, by two paths:

- *Explicit answers* (grades, picks, comments: what Alejo decided) go to `answers.json`
  and into desk's history. The page saves them with `fetch('/o' +
  location.search.replace('run=1', 'answers=1'), {method: 'POST', headers:
  {'Content-Type': 'application/json'}, body: JSON.stringify(answers)})`, a moment after
  each decision; the server checks the login as for saves, takes any JSON up to 1 MB, writes
  it pretty-printed to `answers.json` beside the page (last save wins), commits only that
  file as `Save answers from <path> on /o` and pushes, and only when it changed. The page
  loads earlier answers with `fetch('/o?p=<folder>/answers.json&raw=1')`.
- *Implicit signals* (dwell and time on screen, scrolling, views, opens, items passed over)
  never make a commit or a pull. The page posts them, as deltas since its last post, to
  `'/o' + location.search.replace('run=1', 'events=1')`: a JSON object or array of objects
  (up to 256 KB), each appended as one line, with the server's `ts` and the page's path as
  `page`, to `~/.local/share/desk-pipeline/page-events/<item folder>.jsonl` on the server
  (append-only, outside git; `lib.page_events(<item>)` reads it). Any implicit field
  (`lib.IMPLICIT_FIELDS`: `views`, `seen_ms`, `focus_ms`, `read_ms`, `opened`, `passed`,
  `scroll*`, `sessions`, `updated`, ...) that still arrives in an answers save, at any depth,
  is moved to the same log as an `answers-implicit` event and left out of `answers.json`, so
  a save where only those changed commits nothing. Pages run on
the /o origin with Alejo's login, so only agent-written pages go there, never HTML copied
from email or the web. Test: `python3 desk-pipeline/tests/test_open_pages.py`.

**AI uplift readings.** The first item page with its own data:
`generated/2026-11/2026-11-01-ai-uplift-readings/page.html` shows one card per reading
from `readings.json` beside it, with a snippet copied from the source. `y` marks a reading
interesting, `n` not, Enter adds a comment; the page also records, per reading, time on
screen and selected, opens and time away after opening, and readings passed over. Grades and comments go to
`answers.json` (a moment after each); the signals go to the page-events log (every minute
while he is on the page, and when the tab is hidden). `answers.json` files saved before
23 Nov 2026 may still hold those signals: `readings.py taste` adds the log's `signals`
deltas to them. `&dry=1` previews it without saving. [`readings.py`](../desk-pipeline/readings.py)
writes the list: `add URL`, `snippets` (tweets from the public fxtwitter API, pages by
Haiku picking a passage that is checked to be verbatim), `x-search` (Grok's X search
through the broker's `xai` route, seeded by bookmarks marked `seed` and by readings he
marked interesting; only posts that exist go in) and `taste` (what the page learned, for the
weekly run). Test: `python3 desk-pipeline/tests/test_readings.py`.

## Running it

| Unit (user `agent`) | When | Does |
|---|---|---|
| `desk-record.timer` | every 15 min | `record.py`: Gmail, Slack, Granola, Google Docs (Alejo's and shared); send detection |
| `desk-call-<note>` | per call, started by `record.py` | `calls.py` |
| `desk-generate.timer` | hourly 09:40–22:40 London | `generate.py` if there are new conversations |
| `desk-docket.timer` | every 15 min | `docket.py`: 07:30 generation, 08:00 docket |
| `desk-replies.timer` | every 2 min | `replies.py`: the page's queued actions |
| `desk-links.timer` | hourly at :50 | `links.py`: Chrome pages into `links/` |
| `desk-calendar.timer` | hourly at :20 | `calendar_sync.py`: the calendar into `calendar/` |
| `desk-post-drafts.timer` | daily 07:10 London | `post_drafts.py`: Slack post drafts into `generated/` |
| `desk-mail-roundup.timer` | Fridays 12:00 London | `mail_roundup.py`: the week's mail roundup for the docket page |
| `desk-open.service` | always | `/o` page |
| `desk-docket-page.service` | always | `/docket` page |

Each job unit passes its `TimeoutStartSec` again as `DESK_TIME_LIMIT` (seconds); keep the two
equal. Claude runs stop 15 minutes before that limit, so the job's own error handling
(committing, putting page actions back, alerting) runs before systemd kills it.

Code is in `/home/agent/work/clerk/desk-pipeline`, a checkout of this repository. State and logs are in
`/home/agent/.local/share/desk-pipeline/`: `record.json` (per-source progress),
`state.json` (pending conversations, last docket), `source-health.json`, `job-health.json`,
`dockets/<date>.json` (each docket's numbered entries; `<date>-preview.json` from `docket.py
--preview`, which the page shows with actions off), `page-actions/`, `answers/` (the answers
strips), `alerts.json`, `page-decisions.json`, `docket-runs.json`, `calls/`, `repairs/`, `repairs.json` and `broker.json` ([clone repair](#desk-and-who-writes-what)), and every Claude
run's JSON output in `logs/`. Settings are in `config.json`.

Deploy from the Mac: push, then pull on the server. Runs that edit the checkout commit and
push from it, so don't rsync over it.

```bash
git push
ssh agent-server 'sudo -iu agent git -C /home/agent/work/clerk pull --rebase -q'
ssh agent-server 'sudo -iu agent bash -c "cp ~/work/clerk/desk-pipeline/systemd/desk-*.{service,timer} ~/.config/systemd/user/ && XDG_RUNTIME_DIR=/run/user/\$(id -u) systemctl --user daemon-reload"'
```

The pages reach the tailnet through Tailscale Serve, one path each, set once as `alejo`:
`sudo tailscale serve --bg --https=443 --set-path=/o http://127.0.0.1:8772` (likewise
`/docket` 8773).

Run a step by hand as `agent` from `~/work/clerk/desk-pipeline`: `python3 record.py
[--only gmail|slack|granola|notes|shared] [--no-commit]`, `python3 calls.py <note id> [--force]
[--no-share]`, `python3 generate.py [--morning]`, `python3 docket.py --test` (publishes a test
docket as `?d=<date>-test`), `--dry-run` (prints it) or `--preview` (saves it for the page,
actions off).

To test source alerts, run `python3 record.py --only slack --test-alerts --bad-credential
slack-ai-uplift` twice (the route's service is called directly with a made-up token; one
alert labelled TEST on the page for two days), `python3 docket.py --dry-run --test-alerts`
to see the docket's line, then `python3 record.py --only slack --test-alerts` to clear it
(logged, no alert). Test runs keep
their state in `source-health-test.json`.

Secrets reach the jobs only through broker routes, which read these `server-agents`
items with `op-agent` and re-read them every 5 minutes, so rotating a key needs only a
vault update:

| Route | 1Password item (vault `server-agents`) | Fields |
|---|---|---|
| `granola` | `<item title>` | `credential` |
| `anthropic` | `<item title>` | `credential` |
| `slack-bot` | `<item title>` | `bot_token` (unused by the pipeline since 17 November 2026) |
| `slack-ai-uplift` | `<item title>` | `xoxc`, `xoxd`, `user_agent` |

The browser-session routes allow only Slack's read methods, so nothing can post as
Alejo; the bot route, which the pipeline no longer uses, can post only as the bot. When a
browser session expires (Slack signs it out), the [source alert](#recording-conversations)
says so; refresh it with `bin/refresh-slack-session <workspace>` on the Mac.

## Measures after two weeks

Computed from desk frontmatter and `sent/` on 15 November 2026:

1. Share of generated items closed as done, and share eventually sent.
2. Time from creation to `closed:`: median and 90th
   percentile, plus the number archived with no decision.
3. Discard reasons, grouped by trigger (`why:`).

## Open questions

1. WhatsApp: recording needs the bridge, still open in
   [the server setup](/Users/alejo/best/systems/server/docs/setup.md#remaining-steps).
