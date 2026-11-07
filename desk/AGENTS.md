# Desk

Alejo's conversations with people outside and the work done for them. Folders
record who started an item, which never changes, so items never move:

1. `comms/YYYY-MM/`: conversations, such as call transcripts and summaries. What
   people actually said and saw.
2. `sent/YYYY-MM/`: a frozen copy of what someone received.
3. `notes/YYYY-MM/`: Alejo's Google Docs, copied by the server and filed by
   creation date. `written_by: alejo` or `mixed` is his own thinking; `written_by: ai`
   is a draft he had an agent write. The Google Doc is the source: edit there.
4. `requested/YYYY-MM/`: work Alejo asked for.
5. `generated/YYYY-MM/`: work an agent started on its own.

`people/<slug>.md` has one file per person.

## Rules

1. Name items `<YYYY-MM-DD>-<slug>`, lowercase with dashes, and file them under
   the month of that date. An item is a Markdown file or a folder; a folder keeps
   its frontmatter in its `README.md`.
2. Give every item in `comms/`, `notes/`, `requested/`, `sent/` and `generated/` this
   frontmatter:
   - `people:` list of `people/` slugs; `[]` for work for a whole organisation.
   - `projects:` optional list of slugs, such as `example-project`, `work`
     or a repository name in `~/best/orgs/<company>/` or `~/best/services/`.
   - `from:` path of the item it derives from. Repeat it as a relative Markdown
     link in the body.
   - `gdoc:` link to the Google Doc version. When you share a Markdown file as a
     Google Doc, add it here.
3. On `sent/` items, also add `via:` (link to the message that delivered it) and
   `source:` (path of the item it was copied from, when there is one).
4. On `generated/` items, also add `why:` (the trigger, in one line) and `next:`
   (the proposed action). A `generated/` item, or a `requested/` item with `queued:`,
   stays on the docket until it has `closed:` (the date) and `outcome:` (`done`, or
   `dropped` with `reason:`). An item whose draft waits to be sent has `drafted:`
   (date and time), `draft:` (the draft's link) and `send_thread:` (`gmail/<thread
   id>` or `slack/<team>/<channel>/<ts>`); the server closes it when Alejo sends.
5. Register work kept outside desk, such as a repository in `~/best/orgs/` or `~/best/services/`, a
   GitHub repository or a Drive folder, with an ordinary item whose body gives the
   path or URL and says what it is.
6. Name people files `firstname-lastname`, or the first name alone if that is all
   that's known; add a disambiguator when two clash. Frontmatter: `name`, `org`,
   `role`, and known identities such as `emails` and `slack`. The body holds short
   notes found nowhere else, including rules for agents working with that person.
   Create the file when someone new appears in an item.
7. File calls in `comms/` with the summarize-call skill.
8. When unsure, follow the conventions visible in existing files.
9. Don't rely on facts, figures or quotes from `generated/` or `requested/` items,
   or from notes with `written_by: ai`. Use only those you find in `comms/`, `sent/`
   or notes with `written_by: alejo` or `mixed`.
10. When you act on a `generated/` or `requested/` item outside the docket, record it
    in the item: add `drafted:`, `draft:` and `send_thread:` when you draft a message
    from it, or `closed:` and `outcome:` when it's finished or dropped.
