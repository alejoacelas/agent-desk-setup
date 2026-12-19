# Agent desk setup

A sanitized copy of the system I use to let AI agents work across my conversations, documents and accounts, mostly unattended. It is built for one person who trusts every agent with everything. Each folder's README states the decisions that shaped that part, what each allows and costs, its limits, and how it was made.

## The main parts

| Part | What it is | The main limit |
|---|---|---|
| [Desk](desk/) | The knowledge base: Markdown copies of my conversations, documents and reading, with rules for what agents may trust. | No access levels: whoever reads the repository reads all of it. |
| [Team agent server](https://github.com/alejoacelas/team-agent-server) | One server, a Linux account per team member, each holding a read-only copy of that member's own work data. | Administrators can read every member's copy. Piloted with one member. |
| [Credential broker and send gate](broker/) | Lets unattended agents use my accounts without holding my tokens, and stops them messaging other people by default. | It adds friction. It does not contain an agent that looks for another way. |
| [Finding what an agent was missing](access/) | A procedure that turns finished tasks into requests for access, addressed to whoever can grant it. | A document tried once on six tasks. No system runs it. |
| [Predicting my Slack posts](slack-eval/) | A test that snapshots Desk before each real post and has models write the post. [Results](https://alejoacelas.github.io/agent-desk-setup/slack-eval/). | The best model sounds like me and carries 42% of my points. Twelve posts. |
| [Call summaries](skills/summarize-call/) | Turns each recorded call into a tidied transcript and summary shared with the people on it. | What the other person agreed to is recorded nowhere. |
| [How the server reaches my data](clerk/docs/capabilities.md) | One list of every connection agents have (Google, Slack, calls, Signal, WhatsApp, my browser, my Mac), each with a command that checks it works now. | In my signed-in browser an agent can do anything I can. |
| [Docket](docket/) | One page each morning with everything that awaits my decision, including fixes to the setup itself. | What deserves my morning is the model's judgment. |

## To rebuild it, read in this order

1. [clerk/docs/capabilities.md](clerk/docs/capabilities.md): what agents can reach and how.
2. [server/docs/setup.md](server/docs/setup.md): the server's users, secrets and services, and the rebuild steps.
3. [broker](broker/): why the credential broker and send gate are shaped as they are, then the code in [server/server](server/server/).
4. [desk/AGENTS.md](desk/AGENTS.md): the knowledge base's rules.
5. [clerk/docs/desk-pipeline.md](clerk/docs/desk-pipeline.md): the jobs that fill it.

## Also here

- [clerk](clerk/): the scheduled jobs that fill Desk and write the morning list of decisions, with their tests, docs and the log of problems the runs raised, as of 19 December 2026.
- [server](server/): how the server is built, and the broker, send gate and confirm page in full.
- [chat-sharing](chat-sharing/): a prototype review page for choosing which AI chats to share.
- [canon](canon/): a library of recommended works with [a sample page](https://alejoacelas.github.io/agent-desk-setup/canon/).
- [telegram-bots](telegram-bots/): Telegram bots, from a November 2026 export.
- [skills](skills/): the agent skills the parts above rely on.

Examples use invented records. Other people's names, organisations, addresses and IDs are replaced with placeholders such as `[name]` and `<id>`, so some examples and a few tests read oddly.
