# Can an agent predict what I’ll post?

[Read the results](https://alejoacelas.github.io/agent-desk-setup/slack-eval/)

I wanted to know whether a draft based on my work history would be worth editing. I already had a test set. For each link I’d shared on Slack, Git could show an agent roughly what I knew before I shared it. The post I actually sent could stay out of sight until grading.

I picked 12 posts across two channels. Each of three models wrote two drafts per post. GPT Astra came closest to my usual length and scored highest among the models for voice. It still missed more than half my points on average. I use this approach to put suggestions on my morning docket. I decide what I want to say and whether to send anything.

## Three choices that shaped the result

**Tell the agent which link I shared.** That makes it possible to compare several drafts of the same post. It leaves a different problem untested. Given everything I read yesterday, which things would I want to share at all?

**Give it a snapshot of my files.** Earlier messages show how I usually write. Notes and calls can explain why a link matters to me. Each agent chose what to read. I didn’t run a comparison using only earlier messages, so this experiment can’t tell me how much the rest of the archive helped.

**Score voice separately from content.** Three model judges saw up to 12 earlier posts and graded a shuffled group of seven candidates, including my own, without author labels. In a second pass they saw my post and checked which points each draft kept or added. Opus had first extracted the list of core points. A draft can sound like me while making claims I never chose to make. An extra point can be true and still be unwelcome.

## Run a similar test

1. Pick historical posts and keep the originals in a separate grading folder. Record the channel, time and links for each case. Only use records you have permission to process.
2. Find the last commit before each post with `git rev-list -1 --before="<timestamp>" HEAD`. Inspect the history for earlier drafts. I used `git log -S` with phrases from the original, then checked the exported files for those phrases too. Step back further if you find a copy. Export with `git archive` so the agent can’t read later history through the checkout.
3. Give each writer the [drafting prompt](prompts.md) and its own isolated copy. Keep live accounts and grading files out of reach. For a stricter test, archive the linked material at the time and disable network access. In this run, public web search was allowed and some linked material was fetched after the fact. The phrase check could miss paraphrases.
4. Use the two [grading passes](prompts.md#grading) and average each draft’s scores across judges. Here the same three model families wrote and judged drafts, so the scores reflect model preferences. A human author’s edits would be a useful second measure.
5. Run `python3 aggregate.py /path/to/private-scores.json` to calculate the [published measures](scores.json) using only Python’s standard library. It prints group means and counts. The public page reports the December 2026 run.

The script expects a JSON object keyed by `case/real`, `case/astra-1`, `case/astra-2`, `case/opus-1`, `case/opus-2`, `case/neon-1` and `case/neon-2` for each case. Each value contains `voice` and `concise` (1–5), and `len` (word count divided by the original’s word count). Drafts also have `cover` (fraction of the original’s points retained) and `added` (number of additional points). Each post has equal weight even if one had many more points than another.

The public files omit the posts, drafts, source links, conversations and run logs. The aggregate scores let readers check the comparisons without exposing anyone’s messages.
