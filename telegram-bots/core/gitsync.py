"""Commit and push the bots' data in batches instead of after every message.

Every bot runs from the same checkout, so all git work in it happens under
repo_lock(), the store's lock shared by the bot processes (core/store.py).
"""
import contextlib
import os
import subprocess
import threading
import time

from .config import now
from .store import lock

GIT_TIMEOUT_S = 120


@contextlib.contextmanager
def repo_lock(repo):
    with lock:
        yield


def git(cwd, *args):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": "ssh -o ConnectTimeout=20 -o BatchMode=yes"}
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=env,
                              timeout=GIT_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", f"git {args[0]} timed out after {GIT_TIMEOUT_S} s")


def pull_rebase(repo, log):
    """Rebase on the remote; on failure, abort so the checkout never stays mid-rebase."""
    r = git(repo, "pull", "--rebase", "--autostash", "-q")
    if r.returncode:
        log("git pull failed, rebase aborted:", r.stderr.strip())
        git(repo, "rebase", "--abort")
    return r.returncode == 0


class GitSync:
    def __init__(self, cfg, log):
        self.cfg = cfg
        self.log = log
        self.dirty = threading.Event()

    def mark_dirty(self):
        self.dirty.set()

    def flush(self, message=None):
        """Commit the bots' data folders, rebase on the remote and push."""
        if self.cfg.dry_run:
            self.dirty.clear()
            return "dry run: no commit"
        repo = self.cfg.repo
        with repo_lock(repo):
            # Every bot's data, so no bot leaves uncommitted files for the rebase to stash.
            git(repo, "add", "-A", "--", *[str(p.relative_to(repo)) for p in (repo / "bots").glob("*/data")])
            if git(repo, "diff", "--cached", "--quiet").returncode == 0:
                self.dirty.clear()
                return "nothing to commit"
            r = git(repo, "commit", "-q", "-m", message or f"Bot data {now():%Y-%m-%d %H:%M} ({self.cfg.name})")
            if r.returncode:
                self.log("git commit failed:", r.stderr.strip())
                return "commit failed"
            pull_rebase(repo, self.log)
            r = git(repo, "push", "-q")
            if r.returncode:
                self.log("git push failed:", r.stderr.strip())
                return "push failed"
            self.dirty.clear()
            return "pushed"

    def pull(self):
        with repo_lock(self.cfg.repo):
            return pull_rebase(self.cfg.repo, self.log)

    def loop(self):
        while True:
            time.sleep(self.cfg.git_interval_min * 60)
            if self.dirty.is_set():
                self.flush()
            elif not self.cfg.dry_run:
                self.pull()  # pick up edits pushed from elsewhere
