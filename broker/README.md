# Credential broker and send gate

On my server, agents run unattended with every permission prompt turned off. The broker lets them act with my accounts without holding my tokens. The send gate stops them from messaging other people unless I confirm.


## Decisions

1. **Agents run as a Linux user with no administrator rights that can't read my files.** The tokens sit with my own user.
2. **A process under my user does the privileged part.** It runs a few command-line tools for the agent, or forwards the agent's web requests to a service with the secret added. The agent uses the credential and never sees it.
3. **A route is defined by an entry in my password manager, which only I write.** An agent can't point one of my secrets at a server of its choosing. A route can list the only requests it forwards: the route that reads Slack with my own session allows reads and nothing else.
4. **Only one other Linux user may send to other people**, and it runs only after I confirm on a page the agent can't reach. Everyone else drafts. Two places enforce this, a check inside the agent tool and a rule in the broker, and both read one file that only the administrator writes.

## What it resists, and what it doesn't

**It resists** an agent reading or exporting a token, and an agent sending mail or a chat message through the usual tools because sending seemed like the next step.

**It does not resist** an agent that looks for another way. That is by design: I wanted friction, so that agents don't do these things by default. The known gaps are of three kinds:

- **Other paths to the same outcome.** A signed-in browser can still press Send. The gate checks named actions in named tools, so any tool it wasn't written for is outside it.
- **The power of an allowed credential.** A route grants whatever its token can do. An agent that may push code as me can change code that later runs with more rights than it has. An audit found this on 27 October and I deferred the fix.
- **A trusted user running code an untrusted user can change.** The user allowed to send runs a program the agent's user can replace. Found on 3 December, still open.

Nobody independent has reviewed any of it.

## How it was made

It started with a question on 24 October 2026. I had just given my email jobs full access and asked what the main risks were. The answer was instructions hidden in "email that anyone in the world can send you". I proposed keeping only administrator rights out of bounds and passing credentials "using an agent proxy". The agent listed six things the jobs could reach, and the first version shipped that evening.

Every restriction since came from a question I asked or an audit I asked an agent to run, and none came from an agent misusing access:

- **27 October:** a scan found that the agent could swap a file the broker had already checked for a link to my credentials. The broker now works on private copies.
- **9 November:** routes moved into the password manager after I tried three times to give agents access to one service and failed each time.
- **21 November:** an audit found three ways around the checks, including a request path written so that an allowed action led to a forbidden one.
- **23 November:** the send rule. Until then, in my words, "its restrictions are mostly prompt based". Before designing it the agent counted: in three months the AI had sent 4 emails to another person with nobody watching.

Approval by Telegram buttons was designed and replaced the same evening by drafts and a confirm page.

## What is here

The code and the server it runs on are in [../server](../server):

- [docs/setup.md](../server/docs/setup.md): how the server is built, its users, folders, permissions and services.
- [server/agent-broker](../server/server/agent-broker): the broker, its client, routes and tests.
- [server/send-gate](../server/server/send-gate): the check inside the agent tool, its settings and tests.
- [server/deputy-runner](../server/server/deputy-runner): the confirm page that starts a run allowed to send.
- [server/agent-claude.md](../server/server/agent-claude.md) and [deputy-claude.md](../server/server/deputy-claude.md): the standing instructions each user's agents get.

Names, addresses and IDs are replaced. It depends on one Linux server's users and a password manager, so read it as a worked example.
