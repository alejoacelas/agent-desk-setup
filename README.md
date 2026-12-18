# What changes when an agent can read your work history?

I wanted to be able to ask “What did we agree last time?” without remembering whether the answer was in a call, a document or a Slack thread. For one person, I can put copies of all three in the same place. For a team, even the title of a document can reveal a project someone shouldn't know exists. That changes which parts of this setup I'd reuse.

[Slack experiment results](https://alejoacelas.github.io/agent-desk-setup/slack-eval/) · [Try Canon](https://alejoacelas.github.io/agent-desk-setup/canon/) · [Try Docket](https://alejoacelas.github.io/agent-desk-setup/docket/) · [Browse Feed](https://alejoacelas.com/feed)

Canon and Docket use fictional records. The Slack scores are real.

## Five projects I'd start with

### 1. [Desk and Clerk](desk/) · How to find a decision again

[Clerk](clerk/) copies conversations and documents into Desk as Markdown. People, project tags and a one-line description go in the files themselves. An agent can search across sources with ordinary file tools, then follow a link back to the original. There's no separate tagging database to keep in sync.

I keep what I wrote, what I asked an agent to draft and what it volunteered separate. Otherwise an agent can find an earlier guess and cite it as evidence of what I decided. Those distinctions guide the agent. Anyone who can read the repository can still read all three kinds of files.

### 2. [Who needs access to what?](access/) · How to spot missing context

Look back at completed tasks for places where someone had to paste a fact, correct a guess or redo work. Check whether the agent could already have found the answer. If it couldn't, ask the owner for the smallest thing that would have helped, with a concrete example of why.

One trial on six tasks produced twelve candidate requests. I haven't tested whether owners would find them worth answering. Where a project's existence is confidential, I'd let staff ask a question without showing them a catalogue of restricted files.

### 3. [Team Agent Server](https://github.com/alejoacelas/team-agent-server) · How to keep working in Drive

Each person authorises a read-only import of their own Google data into a separate account on one server. People can keep editing in Drive while agents work across thousands of files without asking everyone to learn Git.

The copy can lag behind a permission change until the next successful monthly refresh. Server administrators can read it. The pilot covered one user and a shared folder. Shared drives and a team with several confidentiality levels remain untested.

### 4. [Predicting Slack posts](slack-eval/) · How to test work that has no answer key

For twelve posts, I went back to the version of Desk from just before I posted. Three models got the link, the channel and the earlier files. Could they work out what I'd say about the link?

[See the results](https://alejoacelas.github.io/agent-desk-setup/slack-eval/). The model that sounded most like me covered only **42% of the points** in my actual posts, on average, according to the model judges. I'd check those things separately for research briefs too. A draft can sound exactly right and miss the reason the source mattered.

### 5. [Server and credential broker](broker/) · What an unattended agent can do

**I rely on this to reduce accidental actions. I wouldn't trust it to contain a determined agent with terminal access.** The broker adds credentials to approved requests so routine jobs can run without handling raw tokens. Some routes restrict which API paths a job can call. Ordinary jobs can draft email while sending to other people through the mail tool is restricted.

A job can still use whatever authority a route grants. A browser signed into the same account can offer another way to send. For a team, I'd check every route to the outcome that matters, such as whether a document can leave a project.

## Five ways to use or contribute to the collection

6. **[Call notes](https://github.com/alejoacelas/dotfiles/tree/main/skills/summarize-call).** Keep the summary beside the transcript so a reader can check a claim. When a call is intended for wider circulation, hold the document for review and suggest cuts. Someone still has to decide what can be attributed.
7. **[Chat sharing](chat-sharing/).** Let contributors review groups of chats, inspect individual exceptions and preview the text before downloading. Grouping saves time, but a sensitive detail can survive automatic redaction.
8. **[Readings and Feed](https://github.com/alejoacelas/feed).** Turn a stream of links into short, rated reading suggestions. [Browse an edition](https://alejoacelas.com/feed). Ratings help tune what gets surfaced. A personal feed can miss developments outside the reader's existing interests.
9. **[Canon](canon/).** [Try a question](https://alejoacelas.github.io/agent-desk-setup/canon/). Keep who recommended a work and why, then let an agent return passages or timestamped clips. This makes it possible to check the evidence behind an answer and see whose recommendations shaped the collection.
10. **[Docket](docket/).** [Review a sample morning](https://alejoacelas.github.io/agent-desk-setup/docket/). Turn a conversation into a draft or proposed action with a link back to what prompted it. I can act, defer or drop it. The cost is review time, so repeated dismissals are useful evidence about what the agent should stop preparing.


## What's in this repository?

The [Desk examples](desk/) use invented records. The [Clerk source](clerk/), [skills](skills/) and [Telegram bots](telegram-bots/) come from the November 2026 export. The December notes explain what changed since then. The other folders contain the access study, broker extracts, evaluation materials and demos. Each has its own guide.

These are worked examples from a personal setup. If you're considering a team version, start by deciding who can see copies, summaries and old revisions when access to the original changes.
