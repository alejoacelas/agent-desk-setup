# Desk

Alejo's conversations with people outside and the work done for them. Folders
record who started an item, which never changes, so items never move:

1. `comms/YYYY-MM/`: conversations, such as call transcripts and summaries. What
   people actually said and saw. Google Docs other people link in a conversation are
   copied here by the server, beside that conversation, with `source: gdoc-shared`;
   `modified:` is the doc's last edit when copied.
2. `sent/YYYY-MM/`: a frozen copy of what someone received.
3. `notes/YYYY-MM/`: Alejo's Google Docs, copied by the server and filed by
   creation date. `written_by: alejo` or `mixed` is his own thinking; `written_by: ai`
   is a draft he had an agent write. The Google Doc is the source: edit there.
   Exception: `source: diary` notes sync both ways with the Diary phone app; edit
   their Markdown here. Only add or change Diary entries when Alejo requests it.
   Preserve their `diary_id` and creation date so edits update the same phone entry.
4. `requested/YYYY-MM/`: work Alejo asked for.
5. `generated/YYYY-MM/`: work an agent started on its own.

From desk, run `./desk-search --person sam-example` or
`./desk-search --project example-project` to list tagged items in the five folders above.
Combine or repeat filters to require every tag. Use `rg` for words in the text.

`people/<slug>.md` has one file per person.

`links/<work|other>/YYYY-MM/YYYY-MM-DD.md`: the pages Alejo read in Chrome that day,
split into work and other with sub-splits, written by the server; see `links/README.md`.
`links/docs/` holds copies of Google Docs he opened that other people own.

`calendar/YYYY-MM/YYYY-MM-DD.md`: his personal Google Calendar, one file per day with
events, from two weeks back to two months ahead, written by the server.

## Rules

1. Name items `<YYYY-MM-DD>-<slug>`, lowercase with dashes, and file them under
   the month of that date. An item is a Markdown file or a folder; a folder keeps
   its frontmatter in its `README.md`.
2. Give every item in `comms/`, `notes/`, `requested/`, `sent/` and `generated/` this
   frontmatter:
   - `people:` list of `people/` slugs; `[]` for work for a whole organisation.
   - `projects:` optional list of tags: the purposes the item serves, from `tags.json`.
     The tags are the `Purpose:` lines in `AGENTS.md` files under `~/best`; the
     `desk-tags` skill writes `tags.json` from them. Don't edit `tags.json` by hand.
   - `from:` path of the item it derives from. Repeat it as a relative Markdown
     link in the body.
   - `gdoc:` link to the Google Doc version. When you share a Markdown file as a
     Google Doc, add it here.
   - `gist:` one line on what the item is for, its purpose rather than its details.
     The server adds it with Haiku to conversations, notes, sent items and copied docs
     that lack one.
   Copied Google Docs (`source: gdoc-shared` or `gdoc-opened`) also carry `shared_by:`
   (`unknown` when Drive doesn't say), `shared:` (date), `arrived_via:` (email, slack,
   call, Drive share, opened in Chrome, or no message found), `size:`, `closeness:`
   (the tier in rule 12) and, when a search found where it was shared outside desk,
   `shared_in:` (link to that message).
3. On `sent/` items, also add `via:` (link to the message that delivered it) and
   `source:` (path of the item it was copied from, when there is one).
4. On `generated/` items, also add `why:` (the trigger, in one line) and `next:`
   (the proposed action). A `generated/` item, or a `requested/` item with `queued:`,
   stays on the docket until it has `closed:` (the date) and `outcome:` (`done`, or
   `dropped` with `reason:`). An item whose draft waits to be sent has `drafted:`
   (date and time), `draft:` (the draft's link) and `send_thread:` (`gmail/<thread
   id>` or `slack/<team>/<channel>/<ts>`); the server closes it when Alejo sends.
   A `generated/` item with `todo: true` tracks something Alejo said he would do
   himself, in a conversation or his plans, with `said:` (where and when) and optional
   `due:`; it shows in the docket's To do section and isn't archived after 30 days.
5. Register work kept outside desk, such as a repository in `~/best/orgs/` or `~/best/work/`, a
   GitHub repository or a Drive folder, with an ordinary item whose body gives the
   path or URL and says what it is.
6. Name people files `firstname-lastname`, or the first name alone if that is all
   that's known; add a disambiguator when two clash. Frontmatter: `name`, `org`,
   `role`, and known identities such as `emails` and `slack`. The body holds short
   notes found nowhere else, including rules for agents working with that person.
   Create the file when someone new appears in an item.
7. File calls in `comms/` with the summarize-call skill.
8. When unsure, follow the conventions visible in existing files.
9. Desk holds two kinds of file, trusted differently: what was checked and what was
   only written down.
   - **Mirrors** copy the outside world: `comms/`, `sent/`, `notes/`, `links/` and
     `calendar/`. Only a sync job writes them, and each carries `synced:`, when its copy
     was last brought in line with its source. Never edit one by hand; change the source.
     (Diary notes, in 3 above, are the exception.)
   - **Items** are written by hand, by Alejo or an agent: `requested/` and `generated/`.
     They record asks, decisions and proposals. When an item says something about the
     outside world (a message was sent, a key is saved, a call is booked), it does one
     of three things: links the mirror that shows it; carries `until:`, a check the
     docket job runs and closes the item on (`route <name> live`, `file <path> exists`,
     `gmail sent <thread id>`, `unit <name> ok`); or marks the claim as written down
     and not checked, with its date: `as_of: 2026-12-03` in the frontmatter for the
     item as a whole, or "(as of 3 Dec)" beside the sentence.
   - To learn the state of something, read its mirror or run its check (the index
     below), never an item's prose. Take facts, figures and quotes only from `comms/`,
     `sent/` or notes with `written_by: alejo` or `mixed`, never from `generated/` or
     `requested/` items or notes with `written_by: ai`.
10. When you act on a `generated/` or `requested/` item outside the docket, record it
    in the item: add `drafted:`, `draft:` and `send_thread:` when you draft a message
    from it, or `closed:` and `outcome:` when it's finished or dropped.
11. Keep videos in Drive, not here. Upload a recording to `Calls/Recordings` in
    Alejo's personal Drive and add `recording:` (the Drive link) to the item's
    frontmatter.
12. Weigh documents by how close Alejo is to them, closest first:
    1. What he wrote: his messages, and notes with `written_by: alejo` or `mixed`.
    2. Conversations in `comms/`, and docs someone linked in one of them
       (`source: gdoc-shared` with a `from:`).
    3. Docs someone in `people/` shared with him with no recorded message about them
       (`source: gdoc-shared` without `from:`).
    4. Docs he only opened (`links/docs/`, `source: gdoc-opened`). These are background:
       read them when a task concerns that document or a search for something specific
       turns them up, and leave them out of broad context-gathering. They don't show what
       Alejo thinks or what anyone told him.
    When sources disagree or compete for space, prefer the closer one.

## Where the state of things lives

What isn't copied here is read where it lives. On the server the tools are on `agent`'s
PATH and clerk is `~/work/clerk`; on a Mac clerk is `~/best/systems/clerk`.

| What | Mirror here | Newer than the mirror, or not copied |
|---|---|---|
| Mail | `comms/` (`source: gmail <account>`): his conversations, every 15 minutes | Gmail itself: `gog`, the Gmail connector |
| Slack | `comms/` (`source: slack ai-uplift`): his conversations in AI Uplift for EA only | Slack itself: the `use-slack` skill |
| Signal, WhatsApp, Telegram | none | `msgs QUERY` (on the server and the Mac); the `messages` skill for older history and Telegram actions |
| Calls | `comms/` (`source: granola`): transcript and summary | Granola; Fathom and Wispr Flow hold calls from before 31 Oct 2026 |
| Google Docs | `notes/` (his), `comms/` (linked in a conversation), `links/docs/` (only opened) | the Doc: `gdoc:` in the frontmatter |
| Pages read in Chrome | `links/`, hourly, last 3 days rebuilt | `/srv/agent-share/chrome-history/visits.json` on the server |
| Calendar | `calendar/`, hourly: his personal account's primary calendar only | `gog calendar events` |
| BB threads | none: one copy is kept, outside desk, because it changes hourly and is mostly agents' text | on the server `/srv/agent-share/bb/` (`threads.json`, whose `generated` is when it was copied, and `threads/<id>.md`); on the Mac, BB itself |
| Whether a system works (a route, the Mac, a login, a sync job) | none, by design | `clerk/desk-pipeline/live.py` on the server checks them all now; `clerk/docs/capabilities.md` has each one's check |
| Whether an item's condition holds | the item's `until:` | `clerk/desk-pipeline/until.py` lists every waiting item and what its check finds |
