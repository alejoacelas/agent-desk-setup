---
title: Low-priority entries held for Friday
type: rule
schedule: fri
runs: server, docket.py (`weekly_day` in config.json)
why: Entries with nothing pressing wait for one batch instead of showing every day
---

Entries the docket agent marks `weekly: true` or puts in `later` are held on other days;
the page says how many wait.
