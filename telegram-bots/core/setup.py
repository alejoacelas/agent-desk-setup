"""The setup level, shared by every bot: Opus changes the bots' own code.

The flow is the same whichever bot asked, with one prompt (core/SETUP.md) and
one sandbox (core/sandbox.json):

1. Commit pending bot data, then check out origin/main in a separate worktree.
2. Opus makes the change there.
3. bin/test runs every test suite. If anything fails, the worktree is dropped.
4. Otherwise the change is committed, pushed, pulled into the live checkout, and
   the affected bots restart 20 s later: every bot when core/ changed, else
   only the bots whose folders changed.
5. The report on Telegram has a Revert button, which reverts that commit the
   same way (tests, push, restart).
"""
import shutil
import subprocess
import threading
import traceback

from .config import all_bots
from .gitsync import git, pull_rebase, repo_lock
from .telegram import to_html

RESTART_DELAY_S = 20

FULL_RULES = """Access: you run with full access, like Alejo's own agents: no sandbox, every tool, the browser,
credentials through op-agent, and every bot's data. Besides changing the bots, do any other work the request
needs. His global rules still apply: confirm with him before sending messages on his behalf, spending
money or deleting anything; since you can't ask mid-run, leave such steps undone and say so in your summary."""


def systemd_restart(bots, job_id):
    """Restart bots from a transient timer, so this process can report first."""
    for b in bots:
        subprocess.run(["systemd-run", "--user", f"--on-active={RESTART_DELAY_S}",
                        f"--unit=telegram-bot-restart-{b}-{job_id}",
                        "systemctl", "--user", "restart", f"telegram-bot@{b}"],
                       check=True, capture_output=True, text=True)


def affected_bots(files, repo):
    names = all_bots(repo)
    hit = set()
    for f in files:
        parts = f.split("/")
        if parts[0] == "bots" and len(parts) > 1:
            if parts[1] in names:
                hit.add(parts[1])
        elif parts[0] in ("core", "requirements.txt"):
            return names
    return sorted(hit)


class Setup:
    def __init__(self, bot, runner):
        self.bot = bot
        self.cfg = bot.cfg
        self.runner = runner
        # Dry runs and tests never push or restart unless a test turns these on.
        self.push = not self.cfg.dry_run
        self.restarter = None if self.cfg.dry_run else systemd_restart
        self.test_cmd = [self.cfg.python, "bin/test"]

    def prompt(self, task, context=None):
        from .jobs import task_text
        return ((self.cfg.repo / "core" / "SETUP.md").read_text().strip() + "\n\n" + FULL_RULES
                + f"\n\nThe request came through the {self.cfg.name} bot.\n\n{task_text(task, context)}\n")

    # ---------- worktree flow ----------

    def _in_worktree(self, job, change, message):
        """Run change(worktree) on a fresh checkout of origin/main; test, commit, push, pull.
        Sets job status, result, files, commit and restart."""
        repo = self.cfg.repo
        wt = self.cfg.state_dir / "setup" / f"job-{job['id']}"
        wt.parent.mkdir(parents=True, exist_ok=True)
        self.bot.git.flush(f"Bot data before setup job {job['id']} ({self.cfg.name})")
        with repo_lock(repo):
            git(repo, "fetch", "-q", "origin")
            r = git(repo, "worktree", "add", "--detach", str(wt), "origin/main")
        if r.returncode:
            raise RuntimeError("worktree add failed: " + r.stderr.strip()[-300:])
        try:
            change(wt)
            if not git(wt, "status", "--porcelain").stdout.strip() and \
                    git(wt, "rev-parse", "HEAD").stdout == git(wt, "rev-parse", "origin/main").stdout:
                job.update(status="done", result="no change")
                return
            tests = subprocess.run(self.test_cmd, cwd=wt, capture_output=True, text=True, timeout=900)
            if tests.returncode:
                job.update(status="reverted", result="tests failed", error=(tests.stderr or tests.stdout)[-800:])
                return
            git(wt, "add", "-A")
            if git(wt, "diff", "--cached", "--quiet").returncode:
                r = git(wt, "commit", "-q", "-m", message)
                if r.returncode:
                    raise RuntimeError("commit failed: " + r.stderr.strip()[-300:])
            job["files"] = git(wt, "diff", "--name-only", "origin/main", "HEAD").stdout.split()
            job["commit"] = git(wt, "rev-parse", "--short", "HEAD").stdout.strip()
            if self.push:
                r = git(wt, "pull", "-q", "--rebase", "origin", "main")
                if r.returncode == 0:
                    r = git(wt, "push", "-q", "origin", "HEAD:main")
                if r.returncode:
                    job.update(status="reverted", result="push failed", error=r.stderr.strip()[-300:])
                    return
                job["commit"] = git(wt, "rev-parse", "--short", "HEAD").stdout.strip()
                with repo_lock(repo):
                    pull_rebase(repo, self.bot.log)
            job.update(status="done", result="pushed" if self.push else "committed (not pushed)",
                       restart=affected_bots(job["files"], repo))
        finally:
            with repo_lock(repo):
                git(repo, "worktree", "remove", "--force", str(wt))
                if wt.exists():
                    shutil.rmtree(wt, ignore_errors=True)
                git(repo, "worktree", "prune")

    def run(self, job):
        def change(wt):
            from .jobs import read_context
            job["summary"] = self.runner(self.prompt(job["task"], read_context(job)), wt)
        self._in_worktree(job, change, f"Setup via {self.cfg.name} bot (job {job['id']}): {job['task'][:60]}\n\n"
                                       "Requested on Telegram; all tests passed.")

    def revert(self, commit):
        """Revert a setup commit through the same test-push-restart flow, in the background."""
        def work():
            job = self.bot.jobs.all()
            jid = max([j["id"] for j in job], default=0) + 1
            rec = {"id": jid, "kind": "revert", "task": f"revert {commit}"}
            try:
                def change(wt):
                    r = git(wt, "revert", "--no-edit", commit)
                    if r.returncode:
                        raise RuntimeError("git revert failed: " + (r.stderr or r.stdout).strip()[-300:])
                self._in_worktree(rec, change, f"Revert {commit} (asked through the {self.cfg.name} bot)")
            except Exception as e:
                self.bot.log("revert error:", traceback.format_exc())
                self.bot.send(f"Couldn't revert {commit}: {to_html(str(e))}")
                return
            if rec["status"] != "done" or rec.get("result") == "no change":
                self.bot.send(f"Revert of {commit} not applied ({rec.get('result')}).\n\n"
                              f"<pre>{to_html(rec.get('error') or '')[-600:]}</pre>")
                return
            self.bot.send(f"Reverted {commit} ({rec['commit']}, tests passed)."
                          + self._restart_note(rec["restart"]))
            self.restart(rec["restart"], f"r{jid}")
        threading.Thread(target=work, daemon=True).start()

    # ---------- restart and report ----------

    def restart(self, bots, job_id):
        if not (bots and self.restarter):
            return
        try:
            self.restarter(bots, job_id)
        except Exception as e:
            self.bot.log("restart scheduling failed:", e)
            self.bot.send(f"Couldn't schedule the restart: {to_html(str(e))}. The change is on main; "
                          f"restart {', '.join(bots)} by hand.")

    def _restart_note(self, bots):
        if not (bots and self.restarter):
            return ""
        return f" Restarting {', '.join(bots)} in {RESTART_DELAY_S} s."

    def report(self, job, summary):
        """One line in the chat, with the full summary, files and errors attached as a file."""
        from .jobs import first_line
        raw = job.get("summary") or ""
        if job.get("result") == "no change":
            head, page = f"<b>Setup {job['id']}: no bot files changed.</b>", raw
        elif job["status"] == "reverted":
            head = f"<b>Setup {job['id']} not applied ({job['result']}).</b> Nothing was committed."
            page = f"{raw}\n\n## Error\n\n```\n{(job.get('error') or '')[-3000:]}\n```"
        else:
            head = (f"<b>Setup changed</b> ({job['commit']}, tests passed)."
                    f"{self._restart_note(job.get('restart'))}")
            page = f"{raw}\n\nCommit {job['commit']}. Files: {', '.join(job['files'])}"
        path = self.bot.jobs.publish_report(job["name"], f"# Setup: {job['name']}\n\n{page}")
        markup = None
        if job["status"] == "done" and job.get("commit"):
            markup = {"inline_keyboard": [[{"text": "Revert", "callback_data": f"rv|{job['commit']}"}]]}
        self.bot.send_file(path.name, path.read_bytes(), f"{head} {first_line(summary)}", markup)
