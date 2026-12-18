# What information was missing?

A researcher spends twenty minutes reconstructing why a forecast changed. Someone pastes one sentence from a meeting. Should the agent have had access to every meeting? The sentence might have been enough. Or it might already have been in a document the agent skipped.

The [review prompt](find-missing-access.md) takes a finished task, the tools and instructions available at the time, and a record of what the agent tried. It asks for evidence of a concrete cost before proposing a change. Run it inside the same confidentiality boundary as the task.

| What the record shows | What I would change |
| --- | --- |
| The decision was in an accessible note | Improve the search instructions. |
| Only the project owner knows why | Ask for a sentence the owner is comfortable sharing. |
| Several projects repeatedly need the same figures | Ask whether a recurring extract would save the owner time. |
| A search returned nothing and the agent never checked its permissions | Investigate before requesting access. |

## Why count requests?

Agents rarely ask for sources they don't know exist. Reviewing a failed task makes the cost visible. The prompt proposes at most three requests per task and usually waits for three distinct projects before interrupting an owner. A consequential error can justify asking sooner. Batching saves attention but can hide a rare, urgent need.

**The count is a design proposal.** An early trial on six sessions produced twelve candidate requests. I revised the prompt afterward. I haven't tested the revision or measured how many requests owners would grant.

## What if even the project name is secret?

A shared list of titles, tags or denied requests can disclose the very thing access controls are meant to hide. In that setting I'd keep the tally with an authorised reviewer and let the requester describe the gap in their own work. The reviewer could provide a fact, decline or say nothing about the source. The prompt itself enforces none of those permissions.

[Compare 40 access interfaces and 15 readings](survey.md) or inspect the [research notes](existing-interfaces.json). The useful question for each is what a person learns **before** access is granted, including through notifications, previews and version history.
