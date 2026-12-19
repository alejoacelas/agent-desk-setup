---
title: Idle projects that still run or bill
type: check
schedule: monthly first fri
time: "07:00"
runs: Mac (alejo-m4), launchd com.alejoacelas.clerk.tidy-checks, mac/tidy-checks
why: Something left running costs money or attention long after the work stops, and archiving needs it stopped first
---

On the first Friday of each month the Mac lists the folders in each area, its `projects/`
and each org whose AGENTS.md has a "Still running or billing" line that isn't "none" and
that have had no real work for 30 days. Commits count unless their subject appears in five
or more folders on the same day (path sweeps touch everything). One Claude call recommends keep, stop,
or fix the line (for local-only things that aren't really running), with the cost if the
AGENTS.md states one and how to stop it. Nothing found, no item.

## When Alejo approves

For each project he agrees to stop:

- Stop it yourself when the server can: GitHub Pages (`gh api -X DELETE
  repos/alejoacelas/<repo>/pages`), a unit of the `agent` user on the server
  (`systemctl --user disable --now <unit>`), or a Netlify site through the Netlify
  connector. Say what you stopped.
- Otherwise (Vercel, Fly, units that run as `alejo`, anything on the Mac) queue a
  requested item for it: `~/best/systems/desk/requested/YYYY-MM/<today>-stop-<project>.md` with
  `queued:` tomorrow, `why:` "Alejo agreed to stop <what> on <project>" and `next:` the
  exact steps (do|defer).

Either way the project's "Still running or billing" line must then change to "none"; that
file lives on the Mac, so include it in the queued item's steps. "Fix the line" goes into
a queued item the same way. Then `closed:` (today) and `outcome: done`.
