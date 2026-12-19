---
title: Uncommitted work left alone
type: check
schedule: daily
time: "12:30"
runs: Mac (alejo-m4), launchd com.alejoacelas.commit-leftovers, dotfiles bin/commit-leftovers
why: Work left uncommitted is lost or blocks moves; most of it is committed without asking, the rest needs Alejo
---

Every day `commit-leftovers` commits and pushes any repository under `~/best` whose
uncommitted changes have stayed the same for three days. It leaves a repository alone, and
lists it in one item, when the changes hold a secret-looking string or file, a nested
repository or a file too big for GitHub, when it is mid-merge or on a detached HEAD, has
no remote, or the push fails. Nothing left alone, no item.

## When Alejo approves

The fixes are on the Mac. Queue a requested item for tomorrow with the repositories and
what each needs, unless Alejo said what to do; the next run commits what has been fixed.
Then `closed:` (today) and `outcome: done`.
