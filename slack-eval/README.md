# Predicting my Slack posts

A test of one idea: take the knowledge base as it was just before I wrote something, have a model write it, and compare with what I wrote.


## Decisions

1. **The snapshot is the last commit before the post.** A script then searches the history for six-word phrases from the real post and steps back past any commit that already holds them, in case a draft was saved early. In this run no case needed it.
2. **The model is told what I'm about to share.** It gets the link and the channel. That isolates how I write about a thing. It leaves untested the harder question of which things I'd choose to share.
3. **The model works inside the snapshot with read-only tools.** Live accounts are out of reach, because they show the present. Each model got its own home folder so it couldn't read my real settings, and a script scanned every log for reads outside the snapshot. Public web search stayed on.
4. **Voice and content are scored separately.** For voice, judges see twelve of my earlier posts and then the candidates, with my real post hidden among them. For content, they see the real post and mark which of its points each draft carries and how many it adds.

## Results

Twelve posts, three models, two drafts each.

| | Voice (1–5) | My points carried | Points added | Length vs mine |
|---|---|---|---|---|
| My real posts | 4.56 | | | 1.0 |
| GPT Astra | 3.85 | 42% | 3.0 | 1.1 |
| Claude Opus | 3.32 | 50% | 6.7 | 2.4 |
| Gemini Neon | 2.49 | 54% | 6.6 | 2.5 |

The best model sounds close to me and writes at my length. It carries under half of what I actually said. The models that carried more did it by writing two and a half times as much.

## Limits

- Twelve posts by one person, of one kind.
- The judges are the same three models that wrote the drafts.
- Messages on Signal and WhatsApp aren't in the snapshot.
- The linked pages were fetched some days after the fact.

## How it was made

It started with a failure. On 6 December I asked three models to predict how I'd post a call write-up. I posted my own the next morning, and all nine predictions were wrong in one way: takeaway lists about four times my length. Seven minutes later I asked for the real test, with a snapshot and three measures: sounds like me, core points, concision.

From that request to graded results took 33 minutes; with the side-by-side page, 43. My reaction to the page was "I'm surprised of how similar it sounds to me". The table is the fuller picture.

Two details. The best model used about 4 lookups per draft, against 16 and 33 for the others, and more reading made the others write longer. And in one draft it reworded a line from a document I had sent someone weeks earlier.

The same afternoon it became something I use: a job now puts up to two suggested posts on my morning page, and I decide whether to say anything.

## What is here

- [The results page](https://alejoacelas.github.io/agent-desk-setup/slack-eval/).
- [build_cases.py](build_cases.py), [run_agents.py](run_agents.py), [judge.py](judge.py) and [audit.py](audit.py): snapshot each case, run the three models inside it, grade, and scan the logs for reads outside the snapshot. Case names, links and message times are replaced.
- [prompts.md](prompts.md): the drafting prompt and both grading prompts.
- [scores.json](scores.json) and [aggregate.py](aggregate.py): the scores per draft and the script that averages them. The posts, drafts and logs are left out because they quote other people.
