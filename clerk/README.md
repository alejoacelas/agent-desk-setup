# Clerk: the jobs that keep Desk current

The scheduled jobs that copy my conversations and documents into [Desk](../desk), label them, draft work I'm likely to want, and publish a page each morning listing what needs my decision. This is the code as it ran on 19 December 2026, with other people's names, organisations, addresses and IDs replaced.

## Where to start

- [docs/desk-pipeline.md](docs/desk-pipeline.md): the full description of every job and how it is run.
- [docs/capabilities.md](docs/capabilities.md): the one list of what the agents can reach, each with how to check it works now.
- [AGENTS.md](AGENTS.md): the standing instructions for anyone changing this code, including the rule that state is checked and never written down.
- [frictions.md](frictions.md): the log of problems the runs raised themselves, with the general kind of problem and the fix for each.

## The jobs

| Job | Code | Instructions the agent gets |
|---|---|---|
| Copy mail, Slack, calls and Google Docs into Desk, every 15 minutes | [record.py](desk-pipeline/record.py) | |
| Label each new file with purposes and a one-line gist | `annotate` in [record.py](desk-pipeline/record.py) | |
| File each call with a summary and shared doc | [calls.py](desk-pipeline/calls.py) | [jobs/call.md](desk-pipeline/jobs/call.md) |
| Copy the pages I read and my calendar | [links.py](desk-pipeline/links.py), [calendar_sync.py](desk-pipeline/calendar_sync.py) | |
| Draft work I'm likely to want | [generate.py](desk-pipeline/generate.py) | [jobs/generate.md](desk-pipeline/jobs/generate.md) |
| Write the morning page | [docket.py](desk-pipeline/docket.py), [docket_page.py](desk-pipeline/docket_page.py) | [jobs/docket.md](desk-pipeline/jobs/docket.md) |
| Carry out what I decide on the page | [replies.py](desk-pipeline/replies.py) | [jobs/reply.md](desk-pipeline/jobs/reply.md) |
| Check what works right now, and close entries whose condition holds | [live.py](desk-pipeline/live.py), [until.py](desk-pipeline/until.py) | |
| Repair the Desk clone when a pull or push fails | `repair_clone` in [lib.py](desk-pipeline/lib.py) | [jobs/repair.md](desk-pipeline/jobs/repair.md) |

[desk-pipeline/sources](desk-pipeline/sources) lists each recurring thing that can raise an entry on the page. [desk-pipeline/systemd](desk-pipeline/systemd) has the timers. [mail](mail) sorts the inbox and runs errands. [tools](tools) are small commands the agents call.

## To run it yourself

It assumes the server in [../server](../server): two Linux users, a credential broker, a password manager and signed-in command-line tools. The jobs can share documents and draft mail, so read [docs/desk-pipeline.md](docs/desk-pipeline.md#who-receives-anything) before connecting accounts. The tests in [desk-pipeline/tests](desk-pipeline/tests) pass on this copy except two that look for a folder outside it.
