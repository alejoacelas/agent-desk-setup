# Clerk keeps the working copy up to date

Suppose a colleague links a document in Slack and later changes the conclusion. A transcript of the Slack thread tells you why the document mattered. A fresh copy of the document tells you what it says now. A Git commit lets you see what it said when you made a decision. I want all three.

## Follow one pass

1. [Record](desk-pipeline/record.py) polls sources and files conversations. Keeping a local copy lets agents search a large collection without making one connector request per result. New messages can arrive between polls.
2. [File a call](desk-pipeline/calls.py) with a summary and transcript. Read the [current review instructions](https://github.com/alejoacelas/dotfiles/blob/main/skills/summarize-call/references/share-prep.md) for calls intended for a wider audience. A summary is easier to circulate but can lose a qualification or misattribute a claim.
3. [Generate](desk-pipeline/jobs/generate.md) possible follow-ups with links back to the evidence. Keeping suggestions separate lets an agent work ahead without turning its guesses into commitments.
4. [Review](https://alejoacelas.github.io/agent-desk-setup/docket/) what needs a decision. The cost of running more jobs is often the attention needed to check their output.

## What changed after this snapshot?

The [implementation notes](docs/desk-pipeline.md) describe the November export, when a Slack message delivered the morning list. Today I review it on a page. The newer system also records how a document reached me, adds [purpose tags](../desk/) and refreshes tracked documents. A link in a conversation is stronger evidence of relevance than a page I happened to open.

This is source material for adapting the design. The jobs assume local accounts, command-line tools and permissions. Some can share documents automatically. Read the actions and choose your own review policy before connecting accounts.
