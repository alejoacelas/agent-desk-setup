# Docket: the morning list of decisions

One page each morning with everything that awaits my decision: work agents prepared, mail that needs me, calls filed with open questions, and fixes to the setup itself. I approve an entry with one key and an agent carries it out. It has run every morning since 1 November 2026.

Code: [docket.py](../clerk/desk-pipeline/docket.py), the [instructions for the job that writes it](../clerk/desk-pipeline/jobs/docket.md) and the [log of problems](../clerk/frictions.md). A [sample page](https://alejoacelas.github.io/agent-desk-setup/docket/) with invented entries.

## Decisions

1. **The page is the only way in.** Until 17 November the list also arrived as a Slack message. Now nothing is pushed to me, and there is one place to look.
2. **The job that writes the page can only read.** It reads files, Gmail and my messaging apps. Acting happens in a separate run, after I decide.
3. **Each entry says who acts.** Approve, and an agent does it. Approve for the deputy, and it is sent as me after I confirm the exact text. Or it is mine to do, and the page opens the draft.
4. **Failures share the list.** Every run logs what was harder than it should have been. Open log entries, a failed scheduled check and a route that is down all appear as entries. The cost is that a noisy check competes with real work for my morning.
5. **Entries are checked before they are raised.** The job gets the live state of every connection, so it can't ask me for something that already works. Before it proposes a reply it searches my messaging apps, because I often answer mail there. An entry that waits on a condition carries a check and closes by itself.
6. **My decisions are remembered.** A new email on a matter I skipped stays off the list for 30 days unless it adds a deadline or a request. An optional entry left 14 days without a decision is dropped.

## Limits

- What deserves my morning is the model's judgment. Nothing measures what it leaves out.
- A one-line entry can hide a detail that matters.
- The job's instructions grow by one rule after each miss, and several rules name the single incident behind them. Nobody has pruned them.

## How it was made

It began on 24 October 2026 as a weekly digest of my email with a review page. On 31 October it became a daily Slack message covering everything agents had prepared, and on 1 November it was named the docket and the log of problems started. Since 1 November the log has taken 59 entries: 47 are fixed and 7 are open.

The page repairs the system that writes it. Many changes to the code cite the entry that asked for them, such as "2026-11-24 docket entry 31". Recurring checks exist because of one: agents had been starting loops inside sessions, which died unseen when the session ended, and the entry turned them into scheduled checks that show on the page when they fail.

Later steps: who acts on each entry and the deputy (24 November), dropping stale entries (27 November), live state and self-closing checks (3 December).

## What to read

1. [../clerk/desk-pipeline/jobs/docket.md](../clerk/desk-pipeline/jobs/docket.md): the instructions the job follows. Most of the design is here.
2. [../clerk/desk-pipeline/docket.py](../clerk/desk-pipeline/docket.py) and [docket_page.py](../clerk/desk-pipeline/docket_page.py): gathering what the job reads, and the page.
3. [../clerk/desk-pipeline/replies.py](../clerk/desk-pipeline/replies.py): the run that carries out what I approved.
4. [../clerk/desk-pipeline/live.py](../clerk/desk-pipeline/live.py) and [until.py](../clerk/desk-pipeline/until.py): the live checks and the self-closing entries.
5. [../clerk/frictions.md](../clerk/frictions.md): the log of problems.

[index.html](index.html) in this folder is the sample page. Its entries are invented and its buttons change nothing.
