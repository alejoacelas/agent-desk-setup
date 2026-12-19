---
name: summarize-call
description: >-
  Fetch a Granola call transcript from the API, clean it, and file a tidied transcript plus a structured summary in ~/best/systems/desk, following that repository's AGENTS.md. Use when the user wants to pull, clean, summarize, or archive Granola calls — "summarise my call", "save my last Granola call", "archive these calls".
---

# Granola call → tidied transcript + summary

Adapted from [HartreeWorks/skill--summarise-granola](https://github.com/HartreeWorks/skill--summarise-granola),
rewired to file into `~/best/systems/desk`. Reads transcripts over Granola's
[public API](https://docs.granola.ai) with a personal key (`scripts/granola.py`).

## Where it runs

The agent server runs this pipeline on its own for every new Granola call: within about 20
minutes of a call ending it files the call in desk, creates the doc, shares it with the
participants and emails Alejo the doc with links he could share (Step 10) (`desk-pipeline/calls.py` and
`desk-pipeline/jobs/call.md` in [clerk](https://github.com/alejoacelas/systems/tree/main/clerk), `~/best/systems/clerk`, which follow
this file). Use this skill by hand as the fallback: for a call the server missed or failed
on, or to redo one. First check that the call isn't filed already, on an up-to-date desk:
`git -C ~/best/systems/desk pull -q --no-rebase && rg -l '^thread: <note id>' ~/best/systems/desk/comms`.

Run this workflow from a session whose working directory is inside `~/best/systems/desk`.
When triggered anywhere else, hand the job to a headless Claude started there and
carry on with the current task:

```bash
cd ~/best/systems/desk && nohup claude -p "<request>" --dangerously-skip-permissions > <log> 2>&1 &
```

Write the request so it stands on its own: ask for this skill, name the call and
the person, and pass on every link, id or detail the user gave (save a pasted
transcript to a file and give its path). Say the run is headless, so it must not
guess names or emails, must share the doc only as Step 4 describes, and must end
by reporting the doc link, the files written, the participant's email, whether it
shared the doc, whether it sent Alejo the links email, and any open questions. Keep the log outside the repository, such
as in the scratchpad. When the run finishes, relay the doc link, the sharing
result and its questions; if the run couldn't confirm an email, ask Alejo for it
and share the doc yourself.

## Destination and paths

Always save calls in `~/best/systems/desk`. Before fetching or writing, read `~/best/systems/desk/AGENTS.md`
and the `people/` file of each participant. That repository defines the filing paths
and frontmatter. If it is missing, stop and report that; do not create an archive in
the current project.

Resolve this skill's directory from the `SKILL.md` you loaded and set
`CALL_SKILL` to that absolute directory. Run archive operations from `~/best/systems/desk`;
run the bundled helpers by their absolute paths as shown below. References are
relative to this skill, not the working directory. Temporary transcripts and
garble inventories go in a scratch folder outside any repository (`SCRATCH=$(mktemp -d)`,
or the one the server's job names).

## Setup (once)

`granola.py` uses `GRANOLA_API_KEY` for Granola's public API. Reuse an existing
valid key. Store new keys in 1Password, explicitly verifying the account and vault.
Retrieve the key on demand with `op` into `$CALL_SKILL/.env` after confirming the
file is Git-ignored, untracked, and owner-only (`chmod 600`). Keep values out of
terminal output and chat. Record the variable's purpose and the verified
1Password account, vault, item, and field in the repository's `AGENTS.md`.

The environment variable overrides the `.env` file. When `GRANOLA_API_BASE` is set (the
agent server sets it to its credential broker, which adds the key), no key is needed. The helper uses Python's
standard library; no additional packages are needed.

## Commands

```bash
python3 "$CALL_SKILL/scripts/granola.py" list [n]      # n most recent meetings (default 20; paginates)
python3 "$CALL_SKILL/scripts/granola.py" check         # recent-call / selection JSON
python3 "$CALL_SKILL/scripts/granola.py" get <doc_id>  # print transcript markdown for one call
python3 "$CALL_SKILL/scripts/granola.py" recent [n]    # nth most recent transcript
python3 "$CALL_SKILL/scripts/granola.py" note <doc_id> # link, time, attendees and calendar invitees as JSON
python3 "$CALL_SKILL/scripts/granola.py" search [words...] [--participant X] [--from DATE] [--to DATE]
                                                       # notes by title, summary, participant or date
python3 "$CALL_SKILL/scripts/granola.py" search-transcripts <words...> [--participant X] [--from DATE] [--to DATE]
                                                       # where something was said; each quoted argument is one alternative
```

`get <doc_id>` prints the raw transcript to stdout. Speakers are `**Me**:` (the account holder, Alejandro)
and `**Other**:` (everyone else).

A call the app shows can be missing from `list` and `check` for a while (a gap in
Granola's index). Wait and run `list` again; if it stays missing, ask Alejo to edit the
note's title in the app, which re-syncs it, or to paste the transcript.

The API orders by `created_at`, which for calendar-scheduled calls is when the
note was pre-created, not when the call happened.

## Workflow

### Step 1: Pick the call

```bash
python3 "$CALL_SKILL/scripts/granola.py" check
```

Returns JSON in one of two modes:

- **Auto** (`{"mode": "auto", "id": ..., "title": ..., "minutes_ago": ...}`) —
  a call ended within 30 minutes; proceed with it directly.
- **Select** (`{"mode": "select", "meetings": [...]}`) — no recent call;
  present the numbered list and let the user pick.

If the user already named a call or gave a doc id, skip the check.

### Step 2: Extract the transcript

```bash
python3 "$CALL_SKILL/scripts/granola.py" get <doc_id>   # or: recent <n>
```

### Step 3: Confirm participant names

The transcript only labels speakers `Me`/`Other`. Take the other participant's
name from the meeting title when it's clearly there; if the title is generic
("Weekly sync"), ask the user. **Never guess names.**

### Step 4: Create the Google Doc and hand over the link

Create the mirror doc *before* cleaning anything, so the link can be shared
while the transcript and summary are still being written. Title it
`<YYYY-MM-DD> Alejo-<Other> <Two Word Slug>` — names capitalized, dash between
(e.g. `Alejo-Jørgen`), slug in Title Case; pick a provisional slug from the
meeting title and a skim of the transcript (Step 8 may rename it).

Files you pass to `gog` go in a scratch folder, `$CALL_TMP`: any temporary folder on a
Mac; on the agent server, where `gog` runs through the credential broker, a folder under
`/srv/agent-share`.

```bash
printf 'Being written — check back shortly.\n' > "$CALL_TMP/placeholder.md"
gog -a <email> -j docs create "<title>" --file "$CALL_TMP/placeholder.md" [--parent <folder>]   # → file.id, file.webViewLink
gog -a <email> docs add-tab <id> --title Transcript
gog -a <email> docs rename-tab <id> --tab t.0 --title Summary      # first tab is born "Tab 1"
```

Post the doc URL (`.../document/d/<id>/edit`) in the reply as soon as it
exists, before continuing.

Keep the doc private while it's being written, and check that creating it
didn't share it automatically. Share with the address each other participant
uses to email Alejo, since that's where they read mail from him. Find it in this
order, stopping at the first hit:

1. Recent email with them, personal account first, then Work:
   `gog -a <account> -j gmail search "from:<address or name>"` — search each
   address in their `people/` file and their name, and take the address they most
   recently wrote from.
2. The `emails:` field of their file in `~/best/systems/desk/people/`, when it lists one
   address.
3. Granola's attendee list for the note (`granola.py note <id>` prints `attendees` and
   `invitees`), then the calendar event for the call — its attendees' emails. Check the personal
   calendar first, then the Work one:
   ```bash
   gog -a you@gmail.com -j calendar events --from <iso> --to <iso>
   gog -a you@work.example -j calendar events --from <iso> --to <iso>
   ```

Add any new address you find to their `people/` file.

When the doc is finished (after Step 9), share it with each participant's email as a
writer and send the Drive invitation email. `--notify` is what sends it; without the
flag the person gets access silently:

```bash
gog -a <email> drive share <id> --to user --email <participant-email> --role writer --notify
```

Skip sharing when Alejo asks to keep the doc private. When the call was recorded to
share with people who weren't on it, first prepare the doc for the guest's review and add
the comment that Alejo hasn't reviewed it, as
[`references/share-prep.md`](references/share-prep.md) says, then share it the same way. If none of the
sources yields an email, say so and ask for the address — never guess one. The
Drive invitation is the only email the participant gets; Alejo gets the links email
of Step 10.

Two tabs, **Summary** then **Transcript** — the Docs API supports tabs now, so
no more two-section single body. Pass `-a <email>` to every `gog` call, choosing
by the call's context: Work → `you@work.example`, personal →
`you@gmail.com`; ask if unclear.
For `you@gmail.com`, pass `--parent <folder id>`, the
Calls folder in My Drive, so the doc doesn't land loose in the Drive root.

### Step 5: Garble inventory, then tidied transcript

Before writing the transcript, write a temporary garble inventory to
`$SCRATCH/garbles-<YYYY-MM-DD>-<person>.md`: one line per span where the
transcription seems garbled — the raw text, plus the likely reading when one
is guessable from the call itself.

Then clean the raw transcript following
[`references/tidying-instructions.md`](references/tidying-instructions.md) —
remove filler and false starts, fix transcription errors (garbled proper
nouns, tool names), relabel speakers with real first names, add headings at
topic shifts, preserve exact wording for the categories listed there. Repaired
garbles are fixed silently — no bracket note; only unresolved ones stay marked
`[unclear]` / `[name unclear]`.

Save to `~/best/systems/desk/comms/<YYYY-MM>/<YYYY-MM-DD>-<slug>-trans.md`, opening with
frontmatter that lists the other participants as `people:` slugs (and `projects:` when
the call belongs to one), as `~/best/systems/desk/AGENTS.md` specifies, followed by
`source: granola`, `thread: <Granola note id>` and `link: <the note's web_url, from granola.py note>`. Create a
`people/<slug>.md` file for any participant who doesn't have one yet, with the email
you found in Step 4.

### Step 6: Summary

Write a chronological summary following
[`references/summary-format.md`](references/summary-format.md).

Save next to the transcript with the `-sum.md` suffix and the same `people:`,
`projects:`, `source:`, `thread:` and `link:` frontmatter.

### Step 7: Cross-call clarification pass

Reread the finished transcript and summary against the garble inventory and
try to resolve what the single call couldn't — by reading previous calls with
the **same person** (items in `comms/` whose `people:` lists them, plus git history). These files get shared
with the other participant, so never import content from calls with other
people; the wider archive may only confirm the spelling of a name or tool
already spoken in this call. Remove `[unclear]` markers as garbles resolve
(no resolution note — just the fixed text), then delete the inventory file.

### Step 8: Check slug distinctiveness

After writing, list every call file in the archive (`rg --files -g '*-trans.md' -g '*-sum.md'`). If
the new slug is generic ("intro-call", "uplift-consulting") or overlaps too
much with an earlier call's slug — in any folder — rename the new pair to
something more distinctive of this call's content, and consider renaming the
earlier colliding pair too (use `git mv` when the old files are committed).
The test: from the slug alone, could you tell the calls apart? If the slug
changed, retitle the doc: `gog -a <email> drive rename <id> "<new title>"`.

### Step 9: Fill the Google Doc

Push the finished files into the doc from Step 4 using the rules below. These also
apply when an existing call or summary is edited or renamed:

1. Fill both tabs. `gog` would write YAML frontmatter into the doc as text, so
   strip it first; `--tab` leaves the sibling tab alone. The tab title already
   names the section, so don't prepend a `# Summary` / `# Transcript` heading.
   The Summary tab opens with one attribution line linking this skill (update
   the URL if the repo moves):
   ```bash
   ATTR='*Summary and transcript created with the shared skill available [here](https://github.com/alejoacelas/dotfiles/blob/main/skills/summarize-call/SKILL.md).*'
   strip_fm() { awk 'NR==1&&/^---$/{f=1;next} f&&/^---$/{f=0;next} !f' "$1"; }
   { printf '%s\n\n' "$ATTR"; strip_fm <sum.md>; } > "$CALL_TMP/sum-doc.md"
   strip_fm <trans.md> > "$CALL_TMP/trans-doc.md"
   gog -a <email> docs write <id> --tab Summary    --file "$CALL_TMP/sum-doc.md"   --markdown --replace
   gog -a <email> docs write <id> --tab Transcript --file "$CALL_TMP/trans-doc.md" --markdown --replace
   ```
2. Add two fields to the summary's frontmatter: `gdoc:` with the doc link
   (`.../document/d/<id>/edit`, by ID so a rename can't break it) and `gist:` with
   a one-or-two-sentence gist in double quotes.

### Step 10: Email Alejo the links to share

Once the doc is filled and shared, send Alejo one email, to himself only, with the doc
link, the links hinted at in the call and at most 7 others he could share with the other
participants, each marked private or public. What to collect, where to look and the
email's exact shape are in [`references/call-links.md`](references/call-links.md). Send
it even when the doc stayed private. On the agent server the job sends it, from the
links the run returns.

## Batch runs

For a batch, dispatch one subagent per call so cleaning stays off the main
context. Give each: the doc id, the confirmed participant names, the full
contents of both reference files (subagents can also Read them from this
skill folder), and the exact output paths. Create every doc (Step 4) and post
all links first, then have each agent run its own Steps 5–7 (earlier
same-person calls are already committed); run Steps 8–10 once at the end, over
the whole batch — parallel agents can't see each other's slugs.
