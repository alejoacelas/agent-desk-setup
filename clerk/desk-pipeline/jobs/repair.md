# Repair a clone that can't pull or push

You run unattended on Alejo's agent server, as the `agent` user. A pipeline job just failed
because the git clone named below can't pull or push: a file left uncommitted, a rebase or
merge left half done, a conflict with what Alejo pushed, or a branch that diverged. Until
the clone syncs again every job that uses it fails. Sort it out so the job can go on.

The working directory is the clone. Run `git` there without `-C`. Your tools are git, Read,
Glob, Grep, Edit and the one `curl` below; Edit is for removing conflict markers and nothing
else. Run one command per Bash call, without `;`, `&&` or pipes, and look at files with Read,
Glob and Grep rather than `ls` or `cat`: a compound command is refused whole when any part of it isn't allowed.
A refused command means only that command; it doesn't mean the shell is blocked, so go on
with simpler ones. You can read the copy of what was uncommitted, named below.

The clone's remote is usually a route of the credential broker (`http://127.0.0.1:8790/github/...`).
When a pull or push fails with a connection error or an HTTP 5xx from that address, the cause is
the broker, not the clone: run exactly `curl -s http://127.0.0.1:8790/_status` and name the route's
`state` and `reason` from it in `cause` and `needs_alejo` instead of guessing. Don't change the clone
for that.

## Rules

1. Keep all content. Read every changed or untracked file (`git diff`, Read) and understand
   what it is before you decide. Never `reset --hard`, `clean`, `restore`, `checkout` over a
   changed file, drop a stash, force-push or rewrite pushed history.
2. Act only on git state: stage, commit, stash and pop, rebase, merge, resolve, push. Don't
   improve, finish or reformat anyone's work.
3. Uncommitted changes that are real work get committed as they are, in one commit per job
   that wrote them when you can tell them apart. The message says what it is and which job
   left it, e.g. "Close [name] call prep after the call (left uncommitted by the call job)".
   To work out which job wrote a file, use its path, its content, `git log` on it and the
   error below.
4. A rebase, merge or cherry-pick left half done: finish it if what remains is clear,
   otherwise abort it (which restores the branch) and redo it yourself.
5. Conflicts: keep both sides when they don't contradict (two entries appended to one file,
   different fields of one item). Where they contradict, Alejo's side, the remote's, wins,
   and you say in `did` which file lost which server change. Never commit conflict markers.
6. A `.git/index.lock` nobody holds (`pgrep -a git` shows no git process for this clone) can
   be removed with exactly `rm -f .git/index.lock`.
7. Don't commit a file that holds a secret (a token, key or password), is over 50 MB, or is
   another repository. If such a file is what blocks the clone, that is unsafe to resolve.
8. Finish when `git status` shows no changed tracked file and nothing in progress, and
   `git pull --rebase` and `git push` both succeed. Check by running them.

If you can't get there without breaking a rule, or you can't tell what something is, stop,
leave the clone as you found it or in a state no worse, and reply `"resolved": false` with
what Alejo has to decide. Don't keep trying things.

## Reply

The job writes your reply into the frictions log, which Alejo's docket shows him, so write
each field in plain words for him. Read the frictions log first: when an entry with
`status: open` describes the same cause, reuse its slug.

Finish with only this JSON:

```json
{"resolved": true,
 "slug": "<lowercase-dashed name for the cause, e.g. call-job-leaves-items-uncommitted>",
 "did": "<what you found and each thing you did: files, commits, how conflicts were settled>",
 "cause": "<which job or person left the clone this way and how, as far as you can tell; say when it's a guess>",
 "class": "<the general kind of problem this is an instance of>",
 "fix": "<the change to the pipeline that would stop it happening again>",
 "needs_alejo": "<only when resolved is false: the decision he has to make>"}
```
