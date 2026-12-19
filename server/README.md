# The agent server

How the server that runs my unattended agents is built: its Linux users, folders, permissions and services, and the code that lets agents use my accounts without holding my tokens. The decisions, what they resist and their known gaps are in [../broker](../broker). What agents can reach through it, source by source, is in [../clerk/docs/capabilities.md](../clerk/docs/capabilities.md): read that first.

- [docs/setup.md](docs/setup.md): the server's current state and how to rebuild it. Start with "Agent user" and "Who can send".
- [server/agent-broker](server/agent-broker): the credential broker, its client, routes and tests.
- [server/send-gate](server/send-gate): the check inside the agent tool that refuses sends to other people, with its settings and tests.
- [server/deputy-runner](server/deputy-runner): the confirm page that starts a run allowed to send.
- [server/agent-claude.md](server/agent-claude.md) and [server/deputy-claude.md](server/deputy-claude.md): the standing instructions each user's agents get.
- [server/bootstrap.sh](server/bootstrap.sh) and [server/cloud-init.yaml](server/cloud-init.yaml): the rebuild scripts.
- [server/checks](server/checks): checks that a boundary still holds.

Names, addresses and IDs are replaced, and one unrelated service is left out. It depends on one server's users and a password manager, so read it as a worked example.
