---
title: Watches that failed or stopped
type: stream
schedule: 09:30, 12:30, 15:30, 18:30 and 21:30
runs: server, gmail-errands.timer (mail/jobs/watches.py, mail/jobs/errands.md)
why: Recurring checks he asked for run on the server, so one that stops is seen instead of dying with a session
---

A watch is a folder in `/home/agent/.local/share/gmail-review/watches/<id>/` (`task.md`, `log.md`), run by the
errands timer when its interval has passed. The docket page's count line lists every open watch under
"running", with its last run and result. A watch whose last entry starts with `ERROR` or `NEEDS ALEJO`, or that missed a run
(more than its interval plus 12 hours since the last one) becomes a fix entry, ref `watch:<id>`. Done means
the watch runs again and logs a result; go on the entry means find the cause, fix it and run it once.
