# Find what an agent was missing

Give an agent this document, the record of a finished task, and the list of tools and
instructions the task's agent had. It returns requests for access or information that
would have made the task go better, each addressed to the person who can grant it.
A record that includes tool calls is better: without them, refusals and failed
searches show only in the agent's summaries.

The purpose is to make missing access visible. People add sources when they think of
it. This turns each slow, corrected or blocked task into a specific request, so the
person granting sees what it is for and what it would have saved.

## 1. Find the moments where the task went badly

Read the record from start to finish and mark each moment of these kinds. Quote the
line that shows it.

1. The agent asked the person a question.
2. The person corrected the agent with a fact the agent had no way to know.
3. The person pasted or retyped something that already existed somewhere.
4. The person did a step by hand, or the agent told them to.
5. A tool refused: no login, no permission, a blocked page, a missing key.
6. The agent searched and found nothing, or found an old copy.
7. The agent guessed, assumed, or wrote a caveat about something it could not check.
8. The agent asked for approval of something routine.
9. Work was redone because an earlier step rested on wrong information.
10. A long detour to get something a direct source would have given at once.

Keep a moment only if it changed a result or a decision, or took the person's
attention. A caveat that changed nothing is not a moment. Leave out:

- questions that are the purpose of the task, such as gathering someone's preferences;
- questions the agent's instructions require it to ask;
- feedback on taste or design given while iterating on a draft.

If every kept moment ends up as "not looked", "agent's error" or "does not exist" in
step 2, the task needs no requests.

## 2. Name what would have removed each moment

For each moment, state the one piece of information or the one capability that would
have removed it. Then find it in the list of sources in section 5 and place the moment
in one of these kinds:

| Kind | Meaning | What follows |
|---|---|---|
| Not looked | The agent could already reach it and did not look. | No request. Note the instruction that would have sent the agent there. |
| No access | It is recorded somewhere this agent cannot reach. | A request to whoever controls that source. |
| Someone else's | It is in another person's files, messages or accounts. | A request to that person. |
| Not recorded | It exists only in a person's head, or was said and never captured. | A question to that person, plus a note on where the answer should be kept. |
| Needs the person | Only the person can do it: a sign-in, a fingerprint, a device setting, a decision that is theirs. | A request for that one action, with everything around it prepared. |
| Agent's error | The agent had what it needed and ignored an instruction, misread the input or broke something. | No request. Note it. |
| Does not exist | Nobody has it. | No request. List it, so nobody asks again. |
| Unclear | The record does not show whether the agent could reach it. | No request. Say what would settle it. |

To tell "not looked" from "no access", check the list of tools and instructions the
task's agent had, and what it did reach elsewhere in the record. Do not assume a
source is unreachable because the agent never tried it. Without that list, use
"unclear".

Go through section 5 once per request, to check that no nearer source exists.

## 3. Write the requests

Write one request per missing thing. If several moments point to the same thing, write
one request and list every moment.

```
Request: <what is wanted, in one line a busy person can answer>
To: <the person who can grant it; if unknown, the person who set the task, and say so>
Source: <the row from section 5>
Kind: <no access | someone else's | not recorded | needs the person>
Least that would do: <one answer | one item | one action or setting change |
                      a summary | a pointer to who knows | a rule for cases like this |
                      standing access to the source>
Evidence: <the quoted moments, with where they are in the record>
What it cost: <what happened without it: a wrong result, a result resting on a guess,
               a step done by hand, work redone, a question the person was asked
               again and again. Only what the record shows.>
Would recur: <yes or no, and why>
```

Rules for writing them:

1. Ask for the least that would do. Standing access to a source is the last resort,
   for a need that recurred or clearly will.
2. No evidence, no request. "More context would have helped" is not evidence. The
   record must show a moment that this would have removed.
3. At most three requests per task, the costliest first. List any others in one line
   each under "Not filed".
4. Write the request so it does not expose the task to the person receiving it beyond
   what they need to answer.
5. A request to see another person's material goes to that person, never around them.
   For a person outside the organisation, write it as a draft for the person who set
   the task to send.

## 4. Keep a tally across tasks

Add each request to a shared list, one line per request, with the date and the task.
Before adding, look for the same request already there, and add to its count. Two
requests are the same when they ask the same person for the same thing from the same
source. Items under "Not filed" count too. Several sessions of one project count once.

A request reaches a person when either holds:

- it has come up in three projects, or
- a single task shows a wrong result delivered, a result that rests on a guess about
  this, or the person asked about it three times or more.

Everything else waits in the list. This keeps the number of requests a person sees
small, and lets the count carry the argument.

When a person answers, record the answer beside the request: granted, granted in a
lesser form, or declined. A declined request is not raised again unless its count
doubles.

## 5. Every way to draw on a person's work

Use this list in step 2 to ask "did it exist here?". Go through every group, including
the ones that seem unrelated to the task.

**What they said and heard**
- Email: threads, recipients, attachments, drafts.
- Work chat (Slack, Teams): channels, direct messages, threads, shared files.
- Personal messaging (Signal, WhatsApp, Telegram, SMS).
- Calls and meetings: recordings, transcripts, summaries, the chat beside the call.
- Voice notes and dictation.
- Comments left on documents, tickets and pull requests.

**What they wrote and keep**
- Documents, spreadsheets and slides in shared drives.
- Wikis and notebooks (Notion, Confluence, Obsidian, Apple Notes).
- Files on their computer: desktop, downloads, project folders.
- Scans, photos of whiteboards and paper.
- A diary or private notes.
- Drafts never sent.

**Their time and commitments**
- Calendars, work and personal: events, guests, free and busy times.
- Task and project trackers (Asana, Linear, Jira): what is assigned, due, blocked.
- Their own plans and to-do lists.
- What they told someone they would do.

**What they did on the computer**
- Browser history, open tabs, bookmarks, saved logins.
- Which application and document had their attention, and when.
- Screenshots and screen recordings.
- The clipboard.
- Search queries.
- Shell history and local logs.
- Listening, watching and reading history in other applications.

**What they and their agents made**
- Code repositories: commits, branches, pull requests, issues, build logs.
- Past agent sessions: what was asked, what was tried, what was corrected.
- Prompts, instructions and skills they wrote for agents.
- Data files, notebooks and analysis outputs.
- Published pages and deployed services.
- Other agents working at the same time, and what they have found.

**The organisation's systems**
- Customer and contact records.
- Finance: invoices, payments, budgets, bank and card records.
- Contracts and legal documents.
- People records: roles, reporting lines, pay, leave.
- Forms and survey responses.
- Usage and analytics dashboards.
- Support tickets.
- Admin logs of who opened, shared or changed what.

**Accounts and the ability to act**
- A signed-in browser session on a given site.
- API keys and tokens.
- The password manager.
- Permission to send, post, buy, publish, deploy or delete on their behalf.
- Admin rights on a shared system.
- Permissions on their devices: screen recording, accessibility, phone debugging.
- Settings of the tools and bots they run.
- What has been spent and what is left: subscriptions, usage limits, vendor bills.

**People**
- Who a person knows, and how well.
- Notes kept about individuals.
- Who in the organisation knows about a subject.
- Another person's own files and messages, through that person.

**Only in their head**
- Preferences and taste.
- Decisions made and never written down.
- The reason behind an instruction.
- What they would count as done.
- What they already tried.

**Outside the organisation**
- The public web.
- Paid databases and reports.
- The other party in a deal or conversation.

## 6. What to return

1. The requests, costliest first.
2. "Not looked": each source the agent could have used and did not, with the
   instruction that would fix it.
3. "Agent's error": one line each.
4. "Not filed", "Does not exist" and "Unclear": one line each.
5. The kept moments from step 1, one line each with where they are in the record, so
   a reader can check what was dropped.
6. One line on how sure you are that the record was complete.
