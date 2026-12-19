---
title: Slack post drafts
type: check
schedule: daily
time: "07:10"
runs: server, desk-post-drafts.timer (post_drafts.py, jobs/post-drafts.md), GPT Astra through Codex, read-only
why: Alejo shares some of what he reads in #too-much-ai and #ai-enablement-champions; a predicted post makes that one click
---

Every morning GPT Astra reads what reached Alejo in the last 2 days (`links/`, and docs
and calls in `comms/`) and predicts the posts he would write about at most 2 of them in
#too-much-ai or #ai-enablement-champions of AI Uplift for EA. Each draft is an unasked
generated item, so it shows in the docket's optional section, with the predicted post
under "Slack draft". A URL is drafted once. Nothing worth sharing, no item.

## When Alejo approves

Prepare the send as the reply brief does for Slack: apply any edit he asked for to the
fenced block under "Slack draft", then add `drafted:` (now), `draft: slack` and
`send_thread:` set to the channel, `slack/T00000000/C00000001` for #too-much-ai or
`slack/T00000000/C00000002` for #ai-enablement-champions. Leave the item open; send
detection closes it when his top-level post appears in that channel. A skip closes it as
dropped.
