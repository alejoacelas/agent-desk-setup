"""The job level: background `claude -p --model opus` runs that never block the chat.

Every job runs under core/sandbox.json (sandboxed shell, credentials hidden,
email, Slack and messaging blocked) plus generated rules that hide every other
bot's data, state and [jobs] private paths, unless that bot lists this one in
its [jobs] share_with_jobs_of. Kinds:

- research  evidence from the web; report in data/reports/<name>.md
- analysis  numbers and charts from the bot's data; charts as <name>-1.png and so on
- task      other multi-step work on files the bot may write
- setup     a change to the bots themselves; see setup.py (shared by every bot)
- the bot's own kinds from bot.toml [jobs.kinds], such as a bot's weekly review

The job's final message is the 3-5 line summary sent to Telegram; full reports
and charts live in the Mini App.
"""
import datetime as dt
import json
import os
import re
import threading
import time
import traceback
from pathlib import Path

from .config import all_bots, expand, Config
from .store import lock
from .telegram import to_html

JOB_TIMEOUT_S = 30 * 60
CORE_KINDS = ("research", "analysis", "task", "setup")
SECRET_ENV = {"OP_SERVICE_ACCOUNT_TOKEN", "TELEGRAM_BOT_TOKEN", "SSH_AUTH_SOCK", "ANTHROPIC_API_KEY"}
SUMMARY = "Your final message must be only a 3-5 line plain-text summary for Telegram, leading with the answer."
STYLE = ("Write the full report to {report}: lead with the answer, short plain sentences, then the evidence or "
         "numbers, then what would change the conclusion. Reference charts by file name.\n\n")


def first_line(text, limit=200):
    line = next((x.strip() for x in (text or "").splitlines() if x.strip()), "")
    return line if len(line) <= limit else line[:limit - 1].rstrip() + "…"


def slugify(text):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return "-".join(s.split("-")[:6]) or "report"


def hidden_paths(cfg, root):
    """Paths this bot's jobs must not read: other bots' data, state and private paths, unless shared.
    `root` is the checkout the job runs in (the live one, or a setup worktree)."""
    out = []
    for other in all_bots(cfg.repo):
        if other == cfg.name:
            continue
        try:
            o = Config.load(other, cfg.repo)
        except Exception:
            o = Config(name=other, repo=cfg.repo)
        if cfg.name in o.share_with_jobs_of:
            continue
        out += [root / "bots" / other / "data", cfg.repo / "bots" / other / "data", o.state_dir]
        out += [expand(p) for p in o.extra.get("private_paths", [])]
    seen, uniq = set(), []
    for p in out:
        if str(p) not in seen:
            seen.add(str(p))
            uniq.append(p)
    return uniq


def settings_for(cfg, root):
    """core/sandbox.json plus the generated rules, written to the state directory.
    core/sandbox.json also blocks the server's own addresses, so a job can't reach another bot's
    panel, Mini App or local endpoints."""
    s = json.loads((cfg.repo / "core" / "sandbox.json").read_text())
    # Git history holds every bot's committed data, so no job reads .git; the bot commits for them.
    for p in hidden_paths(cfg, root) + [cfg.repo / ".git"]:
        s["permissions"]["deny"].append(f"Read(/{p}/**)")  # a leading // means an absolute path
        s["sandbox"]["filesystem"]["denyRead"].append(str(p))
    path = cfg.state_dir / f"sandbox-{os.getpid()}-{threading.get_ident()}.json"
    path.write_text(json.dumps(s, indent=1))
    return path


# Full access is what Alejo's docket agents run with: every tool, no sandbox, the browser.
FULL_ACCESS = ["--chrome", "--dangerously-skip-permissions"]


def default_runner(cfg, full=False):
    import subprocess

    def run(prompt, cwd):
        settings = None if full else settings_for(cfg, cwd)
        try:
            cmd = [cfg.claude_bin, "-p", "--model", "opus", "--output-format", "json"]
            cmd += FULL_ACCESS if full else [
                "--permission-mode", "acceptEdits", "--settings", str(settings),
                "--allowedTools", "Read,Glob,Grep,Write,Edit,Bash,WebSearch,WebFetch", "--disallowedTools", "Task"]
            env = {k: v for k, v in os.environ.items() if k not in SECRET_ENV and not k.startswith("TELEGRAM_")}
            r = subprocess.run(cmd, input=prompt, cwd=cwd, env=env, capture_output=True, text=True,
                               timeout=JOB_TIMEOUT_S)
        finally:
            if settings:
                settings.unlink(missing_ok=True)
        try:
            out = json.loads(r.stdout)
        except json.JSONDecodeError:
            raise RuntimeError((r.stderr or r.stdout).strip()[-500:])
        if out.get("is_error"):
            raise RuntimeError(str(out.get("result"))[-500:])
        return out["result"].strip()
    return run


HANDOFF = ("Task: the chat model handed you its conversation with Alejo, exactly as it saw it (earlier days, "
           "context, and today's messages). Work out from it what he wants done now, usually his latest "
           "request, and do it.\n\n<conversation>\n{}\n</conversation>")


def task_text(task, context=None):
    return HANDOFF.format(context) if context else f"Task:\n{task}"


def job_prompt(cfg, kind, task, name, context=None):
    rel = f"bots/{cfg.name}"
    brief = (cfg.bot_dir / "JOBS.md").read_text() if (cfg.bot_dir / "JOBS.md").exists() else ""
    shared = [o for o in all_bots(cfg.repo) if o != cfg.name and cfg.name in
              Config.load(o, cfg.repo).share_with_jobs_of]
    head = (f"You are running a background {kind} job for Alejo's {cfg.name} Telegram bot. You are at the root "
            f"of the telegram-bots repository; this bot's files are in {rel}/ and its data in {rel}/data/. "
            + (f"You may also read the data of: {', '.join(shared)}. " if shared else
               "Other bots' data is off limits. ")
            + "Don't read or try to reach email, Slack, messaging or call recordings.\n\n" + brief.strip() + "\n\n")
    report = f"{rel}/data/reports/{name}.md"
    if kind == "research":
        body = (f"{task_text(task, context)}\n\nSearch the web for the best evidence. Prefer systematic reviews and trials or "
                "primary sources; give links.\n\n")
    elif kind == "analysis":
        body = (f"{task_text(task, context)}\n\nCompute from the bot's data with `{cfg.python}` (matplotlib is installed). "
                "Say how many records each number rests on. Save each chart as "
                f"{rel}/data/reports/{name}-1.png, -2.png and so on, in grays with distinct markers so it reads "
                "on a grayscale screen. The charts are sent to him with the report.\n\n")
    elif kind == "task":
        body = f"{task_text(task, context)}\n\nIf the result is more than a few lines, put it in the report file.\n\n"
    elif kind in cfg.job_kinds:
        return head + task_text(task, context) + "\n\n" + cfg.job_kinds[kind].strip() + "\n\n" + SUMMARY
    else:
        raise ValueError(f"unknown job kind {kind}")
    return head + body + STYLE.format(report=report) + SUMMARY


class Jobs:
    def __init__(self, bot, runner=None):
        self.bot = bot
        self.cfg = bot.cfg
        self.store = bot.store
        self.runner = runner or default_runner(self.cfg)
        from .setup import Setup
        self.setup = Setup(bot, runner or default_runner(self.cfg, full=True))

    def all(self):
        return self.store.state_get("jobs", [])

    def _save(self, job):
        with lock:
            jobs = [j for j in self.all() if j["id"] != job["id"]] + [job]
            self.store.state_set("jobs", sorted(jobs, key=lambda j: j["id"]))

    def start(self, kind, task, slug=None, via="chat", name=None, context=None):
        """`context`, when given, is the conversation handed over instead of a written task."""
        if kind not in CORE_KINDS + tuple(self.cfg.job_kinds):
            raise ValueError(f"unknown job kind {kind}")
        with lock:
            jid = max([j["id"] for j in self.all()], default=0) + 1
            name = name or f"{dt.date.today().isoformat()}-{slugify(slug or task)}"
            job = {"id": jid, "kind": kind, "task": task, "name": name, "via": via, "status": "running",
                   "started": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "finished": None,
                   "summary": None, "duration_s": None, "error": None}
            if context:
                path = self.cfg.state_dir / "handoffs" / f"{jid}-{name}.md"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(context)
                job["context"] = str(path)
            self._save(job)
        threading.Thread(target=self._run, args=(job,), daemon=True).start()
        return job

    def _run(self, job):
        t0 = time.time()
        try:
            if job["kind"] == "setup":
                self.setup.run(job)
            else:
                job["summary"] = self.runner(job_prompt(self.cfg, job["kind"], job["task"], job["name"],
                                                        read_context(job)), self.cfg.repo)
                job["status"] = "done"
        except Exception as e:
            self.bot.log("job error:", traceback.format_exc())
            job.update(status="failed", error=str(e)[:500])
        job["finished"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        job["duration_s"] = round(time.time() - t0, 1)
        self._save(job)
        self.store.log_latency({"time": job["started"], "day": job["started"][:10], "channel": "job",
                                "model": "opus (claude -p)", "job": job["id"], "kind": job["kind"],
                                "done_s": job["duration_s"], "error": job["error"]})
        self.bot.git.mark_dirty()
        try:
            self.report_back(job)
        except Exception:
            self.bot.log("job report error:", traceback.format_exc())
        if job.get("restart"):
            self.setup.restart(job["restart"], job["id"])

    def report_back(self, job):
        kind, summary = job["kind"], to_html(job.get("summary") or "")
        if job["status"] == "failed":
            self.bot.send(f"Opus {kind} job {job['id']} failed: {to_html(job['error'] or '')}")
            return
        if kind == "setup":
            return self.setup.report(job, summary)
        if self.bot.report_job(job, summary):  # the bot's own kinds report themselves
            return
        # The chat gets one line; the full report comes as an attached file, with any charts after it.
        reports = self.cfg.data / "reports"
        path = self.publish_report(job["name"], f"# {kind.capitalize()}: {job['name']}\n\n{job.get('summary') or ''}")
        self.bot.send_file(path.name, path.read_bytes(), f"<b>{kind.capitalize()} done.</b> {first_line(summary)}")
        for chart in sorted(reports.glob(f"{job['name']}-*.png")):
            self.bot.send_photo(chart.name, chart.read_bytes())

    def publish_report(self, name, markdown):
        """Write data/reports/<name>.md unless the job already wrote it."""
        path = self.cfg.data / "reports" / f"{name}.md"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(markdown.strip() + "\n")
        return path

    def describe(self, limit=5):
        lines = []
        for j in self.all()[-limit:][::-1]:
            took = f", {j['duration_s'] / 60:.0f} min" if j.get("duration_s") else ""
            lines.append(f"#{j['id']} {j['kind']} · {j['status']}{took} · {j['task'][:60]}")
        return lines


def read_context(job):
    return Path(job["context"]).read_text() if job.get("context") else None


def dry_run_runner(cfg):
    """Writes stub files instead of calling Claude Code."""
    def run(prompt, cwd):
        target = re.search(r"(bots/\S+?/data/\S+?\.md)", prompt)
        if target:
            path = cwd / target.group(1)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"# Dry-run file\n\nWritten {dt.datetime.now():%Y-%m-%d %H:%M}.\n")
        return "Dry run: no model was called.\nAny report file is a stub."
    return run
