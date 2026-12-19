# Finding what an agent was missing

A written procedure for turning finished tasks into requests for access. It is my attempt at one question: how someone learns that information they can't see would have helped. It is a document an agent follows, and no system runs it yet.


## Decisions

1. **Start from a finished task, after the fact.** The agent reads the task's record and marks where it went badly: the person pasted something that already existed, corrected a guess, did a step by hand, or a tool refused. A request is born from a real cost, so the person asked sees what it would have saved. The cost: nothing is learned until a task has already gone badly.
2. **Sort "didn't look" from "couldn't reach" first.** In the one trial, half of what looked like missing access was the agent not looking in a place it could already reach. Those become instructions, and no one is asked for anything.
3. **Ask for the least that would do.** One answer, one item or one setting before standing access to a source, which is the last resort.
4. **Few requests, and a count carries the argument.** At most three per task. A request reaches a person only after the same need has come up in three projects, or once a single task delivered a wrong result because of it. A declined request isn't raised again unless its count doubles.
5. **A request for someone's material goes to that person,** and is written so it reveals no more of the task than they need to answer.

## Limits

- Tried once, on six of my own tasks. It produced 12 requests and 13 flaws in the procedure. The document was revised for the flaws and not run again.
- Nobody has tested whether the people asked would find the requests worth answering, which is the whole question.
- Where a project's existence is confidential, the procedure half works. A request starts from what a task lacked, so nobody needs a list of restricted files. It fails at the step where the agent must name who to ask.
- Undecided: where the count across tasks is kept, and whether this runs nightly.

## How it was made

One afternoon, 7 December 2026, about two hours. I started from the question of replicating my knowledge base across an organisation: what people would hold back, and what would let agents act on someone's information "in a way that doesn't reveal it fully to others".

It began as research. An agent pulled real examples from four research datasets of hard sharing decisions, then surveyed 40 products and 15 write-ups on how existing tools ask people to decide who sees what. The nearest shipped version of what I wanted turned out to be the iPhone's contact picker: the system searches, and the owner releases one item.

In between I dictated three principles, which are the part I'd keep whatever the mechanism:

1. **Discovery.** Agents "should be able to find out if more access would help them", and that turns into a request the owner reviews.
2. **People are busy.** Requests must be few and cheap to answer.
3. **Ask in context.** Ask a person to decide where they already have the subject in mind, "in place or temporarily near".

The turn from surveying interfaces to a procedure came from an observation about my own setup: "agents rarely ever request extra access… we rely on people adding a certain dataset in". So the procedure lists every way one might draw on a person's work and asks, of each finished task, whether it would have gone better with that.

## What is here

- [find-missing-access.md](find-missing-access.md): the procedure, as revised after the trial.
- [survey.md](survey.md) and [existing-interfaces.json](existing-interfaces.json): the 40 products and 15 write-ups, grouped by the design question each answers.
