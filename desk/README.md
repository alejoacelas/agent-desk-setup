# What did we agree with Sam?

Try asking an agent that question in this folder. [The call](comms/2026-11/2026-11-03-sam-storage.md) says Sam wanted a comparison by Friday. [The agent's draft](generated/2026-11/2026-11-04-sam-storage-comparison.md) suggests sending a Google Doc. Nothing here establishes that anyone sent it, or that Sam chose that format.

That distinction is the reason I keep a desk. I want one place to look for an answer without treating every file as equally good evidence.

## How an item gets here

[Clerk](../clerk/) copies conversations and documents to Markdown, with a source link when available. I can search text across services, follow one person through several projects and recover an earlier state with Git. Colleagues can keep writing in Drive. The copy is useful for reading and replaying a task. For the current text or permissions I go back to the original.

The current system stores the search cues **in the file**. Here's a fictional example from this folder.

```yaml
people: [sam-example]
projects: [storage]
gist: A call asking for a comparison of cloud storage options for a small team.
```

A model gets a list of project purposes and proposes up to two tags for what the item is mainly about. It can return none. A short description says what the item is for. That makes scanning cheap. It also means a secondary topic may never get a tag. I search the body too. Try `git grep -in sam-example` and then `git grep -in Friday` in this directory.

## Which files should count as evidence?

- For what someone said, follow a summary back to a conversation or transcript.
- For what I wrote, prefer my messages and notes. A document I opened is background reading. It doesn't tell you I agree with it.
- For what went out, look for a frozen copy and a link to the send. A requested draft tells you I wanted work started. A suggestion an agent made on its own tells you even less about my intentions.

Filing by who initiated a piece of work keeps that history intact when its status changes. It costs an extra lookup to find out whether a draft became a delivery.

## Where this stops working

A single copy is convenient because the same person may read everything in it. Revoking a Drive permission doesn't erase a file from Git history. Even a tag can disclose that a project exists. For a team, decide who may see each copy, its history and anything inferred from it **before** bringing sources together. See [access decisions](../access/) and [the separate-account pilot](https://github.com/alejoacelas/team-agent-server).

The files here are fictional. The [original filing rules](AGENTS.md) and Clerk source are a November snapshot. The description above and the [tagging example](tagging.py) cover the later December changes.
