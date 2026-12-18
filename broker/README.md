# What the credential broker stops

**I use this to prevent routine mistakes. I would not rely on it to contain a determined agent with terminal access.** A job can use a credential’s authority without ever seeing the credential. A rule that blocks sending through one tool says little about what a person or agent can do through another.

Suppose a background job is asked to write a reply. I want a draft waiting for me tomorrow, with no chance that a routine choice of “send” in the usual mail tool delivers it tonight. I also want a separately authorised job to be able to send it when I ask.

| Situation | What happens on the intended path | Where that promise ends |
| --- | --- | --- |
| A job needs an API token | A process under a different Unix account adds the header for a configured upstream. The job needn't put the token in a prompt, environment or log. | An allowed API can still return sensitive data or make changes. Loopback alone does not identify a caller. |
| A job tries to send mail | The command broker checks the calling Unix user. Unless the user can send or the recipients are explicitly allowed, it adds a flag that disables sending in my mail client. | This depends on that client implementing the flag. It doesn't govern a signed-in browser or every way to invite someone to an event. |
| An agent uses a built-in connector | A separate hook checks selected mail, chat, calendar and file-sharing actions before execution. | This covers the connectors and action names the hook recognises. Other clients are outside it. |
| A job asks for a file | The broker checks paths and stages shared files before running a command. | Files the job can already read remain available to it. This doesn't establish project-level confidentiality. |

## Why split it this way?

Keeping secrets in one process makes rotation easier and reduces accidental disclosure. Running routine work and approved work under different users lets the operating system identify callers on the Unix socket. The HTTP proxy makes existing clients easier to adapt, but its optional path list only compares paths. It doesn't decide whether a particular recipient, document or request body is appropriate.

The important test is whether an unapproved message can reach another person. Checking that one tool refuses a send is a much narrower test. I haven't established the broader guarantee. For sensitive team work I'd start with narrowly scoped service identities, isolation between projects and independent review of every path that can move data out.

## Read the implementation

1. [Client](client.py) forwards command arguments and input over a Unix socket.
2. [Broker](broker.py) contains the command checks, file staging, credential cache and HTTP proxy. Look at `gated`, `check`, `Commands` and `Proxy`.
3. [Connector hook](send_gate.py) illustrates the separate check for agent tools.

These are extracts from a Linux setup. Service names are examples. They depend on local command builds, a secret reader, Unix permissions and operator-owned configuration omitted here. Don't run the proxy with production credentials on the strength of this example.
