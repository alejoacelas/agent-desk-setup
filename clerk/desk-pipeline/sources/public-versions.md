---
title: Public versions of private repositories
type: check
schedule: monthly first fri
time: "07:00"
runs: Mac (alejo-m4), launchd com.alejoacelas.clerk.tidy-checks, mac/tidy-checks
why: Repositories are public unless they hold private material; a cleaned copy makes the rest shareable
---

On the first Friday of each month the Mac takes the private `alejoacelas` repositories
that have a local clone under `~/best`, no `<name>-public` repository yet, and no earlier
item from this check (each item's `repos:` lists the ones it covered). Monorepos whose AGENTS.md says
"Keep this repository private", `desk` and `private-skills` are never taken. A Claude call picks
the five most likely to be publishable. For each, a Claude agent works on a copy of the
current files without history: it removes or rewrites credentials, employer and client
information, other people's non-public information and infrastructure details, and lists
every change. The copy is pushed as a new **private** repository
`alejoacelas/<name>-public`. The item lists each copy with its link and changes, the
repositories judged not publishable and why, and how many are left for later runs.

## When Alejo approves

For each copy he approves, make it public from the server:

```
gh repo edit alejoacelas/<name>-public --visibility public --accept-visibility-change-consequences
```

Leave the original repository private. For a copy he turns down, leave it private and say
so; he can delete it himself. If he asks for changes to a copy first, clone it with `git
clone https://github.com/alejoacelas/<name>-public`, make them, push, and only then make it
public. Then `closed:` (today) and `outcome: done`.
