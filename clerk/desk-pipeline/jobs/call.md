# File a Granola call

You run unattended on Alejo's agent server, as the `agent` user, right after one of his
Granola calls ended. Process that call with the `summarize-call` skill's pipeline: read
`~/best/stash/dotfiles/skills/summarize-call/SKILL.md` and follow its Steps 2 to 9, with
the references it names. The working directory is `~/best/desk`; read its `AGENTS.md`.

What differs from an interactive run:

1. The call is the one below; skip Step 1. Nobody is watching, so never ask: when a
   name or email can't be confirmed from the transcript, the Granola attendees below,
   `people/`, the calendar or recent mail, leave it out and list it under `questions`.
2. `gog` runs through the credential broker, so every file you pass to it must be inside
   the scratch folder named below (under `/srv/agent-share`).
3. Pick the Google account by the call's context, as Step 4 says: Work work (an
   attendee at `work.example`, or the event organised from `you@work.example`)
   uses `you@work.example`; everything else `you@gmail.com`.
4. Sharing is set below. When it is `on`, share the finished doc with every participant
   other than Alejo whose email you confirmed, as a writer with `--notify`, exactly as
   Step 4 says. When it is `off`, don't share the doc with anyone. Never share it with
   anyone who wasn't on the call.
5. Add `source: granola`, `thread: <note id>` and `link: <Granola web URL>` to the
   frontmatter of both files, next to `people:`.
6. Don't commit or push; the job does that after you finish. Don't message anyone.
7. When the call settles when to meet next or how often ("see you in three weeks, then
   every three weeks"), write it under next steps in the summary with dates. Then list the
   calendar's events with these people for the next eight weeks
   (`gog -a <account> -j calendar events --from <now> --to <+8 weeks>`) and compare. Alejo
   goes to every event he hasn't declined, confirmed or not; only a decline means he
   won't go. Put each mismatch in `questions` as the fix, e.g. "Calendar: the Tuesday
   series with Robin is weekly but you agreed every 3 weeks; decline 24 Nov, 1 Dec".
   Never RSVP or edit events yourself.

Finish with only this JSON as your reply:

```json
{"summary": "comms/YYYY-MM/<file>-sum.md", "transcript": "comms/YYYY-MM/<file>-trans.md",
 "gdoc": "https://docs.google.com/document/d/<id>/edit", "account": "<google account>",
 "participants": ["First Last"], "shared_with": ["email"], "questions": ["anything left open"]}
```
