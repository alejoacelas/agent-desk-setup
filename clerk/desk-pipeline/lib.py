"""Shared helpers for the desk pipeline. Runs as the `agent` user on the agent server.

Secrets never reach this code: Slack, Granola and Anthropic calls go through the credential
broker's HTTP routes, and `gog` is the broker's client.
"""

import fcntl
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

HERE = Path(__file__).resolve().parent
CLERK = HERE.parent  # the clerk checkout
FRICTIONS = CLERK / "frictions.md"
BEST = Path.home() / "best"
DESK = BEST / "desk"
DATA = Path.home() / ".local/share/desk-pipeline"
SHARE = Path("/srv/agent-share/desk-pipeline")
BROKER = "http://127.0.0.1:8790"
CONFIG = json.loads((HERE / "config.json").read_text())
ALEJO_EMAILS = {e.lower() for e in CONFIG["alejo_emails"]}
OPEN_BASE = CONFIG["open_base"]
UTC = timezone.utc
SERVER_COMMITTER = "Desk pipeline (agent server)"
GIT_ENV = {**os.environ, "GIT_COMMITTER_NAME": SERVER_COMMITTER}

DATA.mkdir(parents=True, exist_ok=True)
(DATA / "logs").mkdir(exist_ok=True)


def log(*parts):
    print(datetime.now(UTC).strftime("%H:%M:%S"), *parts, file=sys.stderr, flush=True)


# ---------- state ----------

def load(name, default=None):
    path = DATA / name
    if path.exists():
        return json.loads(path.read_text())
    return {} if default is None else default


def save(name, value):
    path = DATA / name
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=1, ensure_ascii=False))
    tmp.replace(path)


@contextmanager
def lock(name, wait=1800):
    """An exclusive lock shared by every job on this machine."""
    with open(DATA / f".lock-{name}", "w") as fh:
        deadline = time.time() + wait
        while True:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.time() > deadline:
                    raise TimeoutError(f"lock {name} held for over {wait}s")
                time.sleep(2)
        yield


# ---------- time ----------

_tz_cache = {}


def calendar_tz():
    """The time zone of Alejo's primary Google Calendar, read once per process."""
    if "tz" not in _tz_cache:
        try:
            cals = json.loads(gog(CONFIG["calendar_account"], "-j", "calendar", "calendars"))
            primary = [c for c in cals.get("calendars", []) if c.get("primary")]
            _tz_cache["tz"] = primary[0]["timeZone"] if primary else CONFIG["default_tz"]
        except Exception as e:  # keep working on the last known zone
            log("calendar time zone unavailable:", e)
            _tz_cache["tz"] = load("state.json").get("tz", CONFIG["default_tz"])
    return ZoneInfo(_tz_cache["tz"])


def now_local():
    return datetime.now(calendar_tz())


# ---------- broker calls ----------

# Test only (record.py --bad-credential): routes sent straight to their service with a made-up token.
TEST_UPSTREAMS = {"granola": "https://public-api.granola.ai", "slack-team": "https://slack.com/api",
                  "slack-work": "https://slack.com/api"}
BAD_CREDENTIAL = set()


def http(route, path, form=None, body=None, headers=None, method=None, timeout=120):
    url = f"{BROKER}/{route}/{path}"
    data = None
    hdrs = dict(headers or {})
    if route in BAD_CREDENTIAL:
        url = f"{TEST_UPSTREAMS[route]}/{path}"
        hdrs["Authorization"] = "Bearer xoxc-0-desk-pipeline-test-bogus"
    if form is not None:
        data = urllib.parse.urlencode({k: str(v) for k, v in form.items() if v is not None}).encode()
        hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")
    elif body is not None:
        data = json.dumps(body).encode()
        hdrs.setdefault("Content-Type", "application/json")
    for attempt in range(5):
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 529) and attempt < 4:
                time.sleep(int(e.headers.get("Retry-After") or 5 * (attempt + 1)))
                continue
            raise RuntimeError(f"{route}/{path}: HTTP {e.code} {e.read()[:300]!r}") from None


class SlackError(RuntimeError):
    pass


def slack(route, method, **params):
    for attempt in range(5):
        d = http(route, method, form=params)
        if d.get("ok"):
            return d
        if d.get("error") == "ratelimited" and attempt < 4:
            time.sleep(10 * (attempt + 1))
            continue
        raise SlackError(f"{route} {method}: {d.get('error')}")


def slack_all(route, method, key, **params):
    items, cursor = [], None
    while True:
        d = slack(route, method, cursor=cursor, limit=params.pop("limit", 200), **params)
        items.extend(d.get(key, []))
        cursor = (d.get("response_metadata") or {}).get("next_cursor")
        if not cursor:
            return items


def granola(path, **params):
    q = urllib.parse.urlencode(params)
    return http("granola", f"v1/{path}" + (f"?{q}" if q else ""))


def haiku(prompt, system=None, max_tokens=300):
    # Thinking off: callers ask for one-word answers with a few tokens, and adaptive thinking on a long
    # prompt would spend them all and return no text.
    body = {"model": CONFIG["fast_model"], "max_tokens": max_tokens, "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": prompt}]}
    if system:
        body["system"] = system
    d = http("anthropic", "v1/messages", body=body, headers={"anthropic-version": "2023-06-01"})
    return "".join(b.get("text", "") for b in d.get("content", []))


def gog(account, *args, timeout=300):
    """Run gog through the broker. File paths it reads or writes must be inside /srv/agent-share."""
    out = subprocess.run([str(Path.home() / ".local/bin/gog"), "-a", account, *args],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
    if out.returncode:
        raise RuntimeError(f"gog {' '.join(args[:4])}: {out.stderr.strip()[:400]}")
    return out.stdout


# ---------- Slack DMs to Alejo (Clerk) ----------

def dm_channel():
    st = load("state.json")
    if not st.get("dm_channel"):
        d = slack("slack-bot", "conversations.open", users=CONFIG["alejo_slack"]["team"])
        st = load("state.json")
        st["dm_channel"] = d["channel"]["id"]
        save("state.json", st)
    return st["dm_channel"]


def dm(text, thread_ts=None, broadcast=False):
    """Post to Alejo's DM from Clerk, the pipeline's bot. The only Slack message the pipeline sends.
    `broadcast` also shows a thread reply in the DM itself."""
    d = slack("slack-bot", "chat.postMessage", channel=dm_channel(), text=text, thread_ts=thread_ts,
              reply_broadcast="true" if broadcast and thread_ts else None,
              unfurl_links="false", unfurl_media="false")
    return d["ts"]


# ---------- job health: alert Alejo when a whole job keeps failing ----------

JOB_LABELS = {"record": "Recording (desk-record)", "generate": "Generated work (desk-generate)",
              "replies": "Docket replies (desk-replies)"}


def job_result(name, err):
    """Record a job's outcome (None or the exception); DM once on its second failure in a row, once on recovery."""
    jobs = load("job-health.json")
    j = jobs.setdefault(name, {"fails": 0})
    label = JOB_LABELS.get(name, name)
    try:
        if err is None:
            if j.get("notified"):
                dm(f"{label} is working again after {j['fails']} failed runs.")
            jobs[name] = {"fails": 0}
        else:
            j["fails"] += 1
            j["last_error"] = str(err)[:500]
            if j["fails"] >= 2 and not j.get("notified"):
                dm(f"{label} failed twice in a row and keeps retrying: {str(err).splitlines()[0][:300]}. "
                   f"See `journalctl --user -u desk-{name}` as agent on the server.")
                j["notified"] = True
    finally:
        save("job-health.json", jobs)


def run_job(name, fn):
    """Run a job's main function, recording its outcome for job_result."""
    try:
        out = fn()
    except Exception as e:
        try:
            job_result(name, e)
        except Exception as alert_error:
            log(f"job alert for {name} failed: {alert_error}")
        raise
    job_result(name, None)
    return out


# ---------- source health: alert Alejo when recording from a source keeps failing ----------

SOURCE_LABELS = {"gmail you@gmail.com": "Personal Gmail", "gmail you@work.example": "Work Gmail",
                 "slack team": "Team Slack", "slack work": "Work Slack", "granola": "Granola", "notes": "Google Docs"}
SLACK_AUTH = ("invalid_auth", "not_authed", "token_revoked", "token_expired", "account_inactive")
GOOGLE_AUTH = re.compile(r"No auth for|invalid_grant|expired or revoked|Error 401|UNAUTHENTICATED|"
                         r"unauthorized_client|invalid_token", re.I)
TRANSIENT = [(re.compile(r"timed? ?out|deadline exceeded", re.I), "timed out"),
             (re.compile(r"HTTP 429|ratelimited|rateLimitExceeded|Error 429", re.I), "rate limited"),
             (re.compile(r"HTTP (5\d\d)|Error (5\d\d)|backendError", re.I), "server error"),
             (re.compile(r"Connection reset|Temporary failure in name resolution|Network is unreachable|"
                         r"RemoteDisconnected", re.I), "network error")]


def describe_failure(source, err):
    """One line for Alejo: which source, the error in plain words, and the fix."""
    label = SOURCE_LABELS.get(source, source)
    e = str(err)
    if "Connection refused" in e or "broker.sock" in e:  # every source goes through the broker
        return (f"{label} recording can't reach the credential broker: as alejo on the server, "
                f"`systemctl --user restart agent-broker` and check its journal")
    if source.startswith("slack "):
        code = next((c for c in SLACK_AUTH if c in e), None)
        if code:
            ws = source.split(" ", 1)[1]
            return (f"{label} session expired ({code}): refresh the browser session into 1Password item "
                    f"'Slack browser session {ws}' (vault server-agents)")
    if "anthropic/" in e and re.search(r"HTTP 40[13]", e):
        return (f"{label} recording can't classify mail, the Anthropic API key was rejected: put a new key in "
                f"1Password item 'ANTHROPIC_API_KEY — personal-apps' (vault server-agents)")
    if (source.startswith("gmail ") or source == "notes") and GOOGLE_AUTH.search(e):
        account = source.split(" ", 1)[1] if source != "notes" else "you@gmail.com"
        return (f"{label} sign-in expired: as alejo on the server, run `gog auth add {account}` "
                f"and finish the browser sign-in")
    if source == "granola" and re.search(r"HTTP 40[13]", e):
        return ("Granola API key rejected: put a new key in 1Password item 'GRANOLA_API_KEY — desk-pipeline' "
                "(vault server-agents)")
    for pattern, words in TRANSIENT:
        m = pattern.search(e)
        if m:
            code = next((g for g in m.groups() if g), None) if m.groups() else None
            return (f"{label} recording failed twice in a row, {words}{f' (HTTP {code})' if code else ''}: "
                    f"likely temporary, it retries every 15 minutes; nothing to do unless this stays")
    return (f"{label} recording failed twice in a row: {e[:200]}. See `journalctl --user -u desk-record` "
            f"as agent on the server")


def health_file(test=False):
    return "source-health-test.json" if test else "source-health.json"


TEST_PREFIX = "TEST, simulated failure, ignore: "


def update_health(results, test=False):
    """Record each source's outcome ({source: None or the error}); DM once on the second failure in a
    row and once on recovery."""
    h = load(health_file(test))
    prefix = TEST_PREFIX if test else ""
    for source, err in results.items():
        s = h.get(source, {})
        label = SOURCE_LABELS.get(source, source)
        if err is None:
            if s.get("alerted"):
                try:
                    dm(f"{prefix}{label} recording is working again")
                except Exception as e:
                    log(f"health: recovery DM failed: {e}")
            h[source] = {"fails": 0}
            continue
        s["fails"] = s.get("fails", 0) + 1
        s.setdefault("since", datetime.now(UTC).isoformat(timespec="seconds"))
        s["error"], s["line"] = str(err)[:500], describe_failure(source, err)
        log(f"health: {source} failed {s['fails']} in a row: {s['error'][:200]}")
        if s["fails"] >= 2 and not s.get("alerted"):
            try:
                dm(prefix + s["line"])
                s["alerted"] = True
            except Exception as e:  # tried again next pass
                log(f"health: alert DM failed: {e}")
        h[source] = s
    save(health_file(test), h)


def alert_lines(test=False):
    """The line for each source Alejo has been alerted about and that is still failing."""
    prefix = TEST_PREFIX if test else ""
    return [prefix + s["line"] for s in load(health_file(test)).values() if s.get("alerted")]


# ---------- Claude Code runs ----------

def run_claude(prompt, access, cwd, name):
    """Run `claude -p` on the server's Claude plan login. Returns (result text, is_error, log path)."""
    logf = DATA / "logs" / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{name}.json"
    env = {k: v for k, v in os.environ.items() if k != "OP_SERVICE_ACCOUNT_TOKEN"}
    cmd = [str(Path.home() / ".local/bin/claude"), "-p", "--model", CONFIG["model"],
           "--output-format", "json", *access]
    with open(logf, "w") as out:
        subprocess.run(cmd, input=prompt, text=True, cwd=cwd, env=env, stdout=out,
                       stderr=subprocess.STDOUT, timeout=3 * 3600)
    try:
        d = json.loads(logf.read_text())
        return d.get("result", ""), bool(d.get("is_error")), logf
    except (json.JSONDecodeError, ValueError):
        return logf.read_text()[-1500:], True, logf


# Jobs that read every conversation get only reading tools and writes inside desk.
def restricted_access(*extra):
    return ["--permission-mode", "dontAsk", "--allowedTools",
            " ".join(["Read", "Glob", "Grep", "Bash(date:*)", "Bash(TZ=* date:*)", *extra])]


FULL_ACCESS = ["--dangerously-skip-permissions"]


# ---------- desk files ----------

def read_fm(path):
    """(frontmatter dict, body) of a Markdown file."""
    text = Path(path).read_text()
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            try:
                return yaml.safe_load(text[4:end]) or {}, text[end + 5:]
            except yaml.YAMLError:
                return {}, text
    return {}, text


def _scalar(v, in_list=False):
    """v as YAML, quoted only when a plain scalar would be misread."""
    if isinstance(v, bool) or isinstance(v, (int, float)) or v is None:
        return json.dumps(v)
    if hasattr(v, "isoformat"):  # dates read back from YAML
        return v.isoformat()
    s = str(v)
    risky = (s == "" or s != s.strip() or s[0] in "-?:,[]{}#&*!|>'\"%@`" or ": " in s or " #" in s
             or s.lower() in ("yes", "no", "true", "false", "null", "on", "off", "~")
             or re.fullmatch(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?", s) or (in_list and re.search(r"[,\[\]{}:]", s)))
    if risky:
        return json.dumps(s, ensure_ascii=False)
    return s


def dump_fm(fm):
    lines = ["---"]
    for k, v in fm.items():
        if isinstance(v, list):
            lines.append(f"{k}: [{', '.join(_scalar(x, True) for x in v)}]")
        else:
            lines.append(f"{k}: {_scalar(v)}")
    lines.append("---")
    return "\n".join(lines) + "\n"


def write_item(path, fm, body):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_fm(fm) + "\n" + body.strip() + "\n")


def slugify(text, words=6):
    text = unicodedata.normalize("NFKD", text or "").lower().replace("&", "and")
    text = re.sub(r"^(re|fwd?|fw)\s*:\s*", "", text.strip())
    parts = re.findall(r"[a-z0-9]+", text.encode("ascii", "ignore").decode())
    return "-".join(parts[:words])[:60].strip("-") or "untitled"


def unique_path(folder, stem):
    folder = Path(folder)
    p = folder / f"{stem}.md"
    n = 2
    while p.exists():
        p = folder / f"{stem}-{n}.md"
        n += 1
    return p


def thread_index():
    """Map each comms item's `thread:` to its path."""
    idx = {}
    for f in (DESK / "comms").glob("*/*.md"):
        with open(f) as fh:
            head = fh.read(2000)
        m = re.search(r"^thread: *\"?([^\"\n]+)\"?$", head, re.M)
        if m:
            idx[m.group(1).strip()] = f
    return idx


def rel(path):
    """Path relative to ~/best, as used in /o links."""
    return str(Path(path).resolve().relative_to(BEST.resolve()))


def open_link(path):
    return OPEN_BASE + urllib.parse.quote(rel(path), safe="/")


# ---------- people ----------

COMMON_MAIL = {"gmail", "googlemail", "outlook", "hotmail", "yahoo", "icloud", "me", "proton", "protonmail", "live"}


class People:
    """Index of desk/people by identity (email or `<workspace>:<slack id>`) and by name."""

    def __init__(self):
        self.by_id, self.by_name, self.changed = {}, {}, set()
        for f in (DESK / "people").glob("*.md"):
            fm, _ = read_fm(f)
            for e in fm.get("emails") or []:
                self.by_id[str(e).lower()] = f.stem
            for s in fm.get("slack") or []:
                self.by_id[str(s)] = f.stem
            if fm.get("name"):
                self.by_name.setdefault(str(fm["name"]).lower(), f.stem)

    def _add_identity(self, slug, field, value):
        path = DESK / "people" / f"{slug}.md"
        fm, body = read_fm(path)
        vals = list(fm.get(field) or [])
        if value not in vals:
            fm[field] = vals + [value]
            write_item(path, fm, body)
            self.changed.add(path)

    def match(self, name=None, email=None, slack_id=None, org=None):
        """The slug for this identity, creating a people file when it is new."""
        email = (email or "").lower() or None
        for ident in (email, slack_id):
            if ident and ident in self.by_id:
                slug = self.by_id[ident]
                if email and email not in self.by_id:
                    self._add_identity(slug, "emails", email)
                if slack_id and slack_id not in self.by_id:
                    self._add_identity(slug, "slack", slack_id)
                self.by_id.update({i: slug for i in (email, slack_id) if i})
                return slug
        clean = re.sub(r"\s*\(.*?\)\s*", " ", name or "").strip().strip('"')
        if "@" in clean:
            clean = ""
        slug = self.by_name.get(clean.lower()) if clean else None
        if slug:  # same name, new identity: the person's other address or workspace
            if email:
                self._add_identity(slug, "emails", email)
            if slack_id:
                self._add_identity(slug, "slack", slack_id)
        else:
            base = slugify(clean, 4) if clean else slugify((email or slack_id or "unknown").split("@")[0], 3)
            slug = base
            if (DESK / "people" / f"{slug}.md").exists():
                domain = (email or "").split("@")[-1].split(".")[0] if email else ""
                slug = f"{base}-{domain}" if domain and domain not in COMMON_MAIL else base
                n = 2
                while (DESK / "people" / f"{slug}.md").exists():
                    slug, n = f"{base}-{n}", n + 1
            fm = {"name": clean or (email or slack_id)}
            if org:
                fm["org"] = org
            if email:
                fm["emails"] = [email]
            if slack_id:
                fm["slack"] = [slack_id]
            path = DESK / "people" / f"{slug}.md"
            write_item(path, fm, f"# {fm['name']}\n\nAdded by the desk pipeline when they first appeared in a conversation.")
            self.changed.add(path)
            if clean:
                self.by_name[clean.lower()] = slug
        self.by_id.update({i: slug for i in (email, slack_id) if i})
        return slug


# ---------- git ----------

def git(*args, check=True):
    out = subprocess.run(["git", "-C", str(DESK), *args], capture_output=True, text=True, env=GIT_ENV)
    if check and out.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {out.stderr.strip()[:500]}")
    return out.stdout


def desk_pull():
    with lock("git"):
        git("pull", "--rebase", "-X", "ours", "-q")  # in a rebase, "ours" is the remote: Alejo's version wins


def desk_commit(message, paths):
    """Commit the given desk paths (folders or files) and push. Alejo's version wins on conflict."""
    with lock("git"):
        git("add", "-A", "--", *[str(p) for p in paths])
        if not git("diff", "--cached", "--name-only").strip():
            return False
        git("commit", "-q", "-m", message)
        for attempt in range(3):
            pulled = subprocess.run(["git", "-C", str(DESK), "pull", "--rebase", "-X", "ours", "-q"],
                                    capture_output=True, text=True, env=GIT_ENV)
            if pulled.returncode:
                git("rebase", "--abort", check=False)
                time.sleep(5)
                continue
            if subprocess.run(["git", "-C", str(DESK), "push", "-q"], capture_output=True).returncode == 0:
                return True
            time.sleep(5)
        raise RuntimeError("desk push failed after 3 attempts")


def commit_frictions(which):
    """Commit and push the frictions log if this run changed it."""
    out = subprocess.run([str(CLERK / "bin/commit-frictions"), which], capture_output=True, text=True)
    if out.returncode:
        log(f"frictions log not pushed: {out.stderr.strip()[:300]}")


BAD_FM_SLUG = "unparsable-frontmatter"


def check_frontmatter(which):
    """Agents write item frontmatter by hand; read_fm treats YAML it can't parse as no
    frontmatter at all, so such an item loses its status and fields silently. List every
    file in generated/, requested/ and people/ whose frontmatter doesn't parse in an open
    frictions entry, which the docket raises. Returns the bad paths."""
    bad = []
    for folder in ("generated", "requested", "people"):
        for p in sorted((DESK / folder).rglob("*.md")):
            text = p.read_text()
            end = text.find("\n---\n", 4)
            if not text.startswith("---\n") or end == -1:
                continue
            try:
                yaml.safe_load(text[4:end])
            except yaml.YAMLError as e:
                bad.append((str(p.relative_to(DESK)), str(e).splitlines()[0]))
    if not bad:
        return []
    log_text = FRICTIONS.read_text()
    m = re.search(rf"^## \S+ {BAD_FM_SLUG}\n(.*?)(?=^## |\Z)", log_text, re.M | re.S)
    if m and "- status: open" in m.group(1):
        new = [(p, e) for p, e in bad if f"`desk/{p}`" not in m.group(1)]
        if not new:
            return [p for p, _ in bad]
        seen = f"{now_local():%-d %b} {which}: " + "; ".join(f"`desk/{p}` ({e})" for p, e in new)
        entry = m.group(0).replace("\n- seen: ", f"\n- seen: {seen}; ", 1)
        log_text = log_text.replace(m.group(0), entry, 1)
    else:
        files = "; ".join(f"`desk/{p}` ({e})" for p, e in bad)
        log_text = log_text.rstrip() + f"""

## {now_local():%Y-%m-%d} {BAD_FM_SLUG}

- status: open
- seen: {now_local():%-d %b} {which}: {files}
- what: these desk files have frontmatter that isn't valid YAML, usually an unquoted
  value containing `: `. The pipeline reads such a file as having no frontmatter, so
  the item loses `closed:`, `why:`, `next:` and the rest without any error.
- class: agents writing YAML by hand with nothing checking it.
- fix: quote the broken values in each file listed; if this recurs, have agents write
  frontmatter through `write_item` (or a small CLI around it) instead of by hand.
"""
    FRICTIONS.write_text(log_text)
    log(f"unparsable frontmatter: {', '.join(p for p, _ in bad)}")
    return [p for p, _ in bad]


# ---------- generated items ----------

def pending_items():
    """Items awaiting a decision: generated items, plus requested items queued for the docket
    (`queued:`, the date of the first docket that should show them, reached). Either kind
    is left out once it has `closed:`, is archived, or has a `show_from:` (a snooze date)
    still ahead."""
    today = now_local().date().isoformat()
    items = []
    for folder in ("generated", "requested"):
        for f in sorted((DESK / folder).glob("20*/*")):
            p = f / "README.md" if f.is_dir() else f
            if p.suffix != ".md" or not p.exists():
                continue
            fm, body = read_fm(p)
            if fm.get("closed"):
                continue
            if folder == "requested" and not (fm.get("queued") and str(fm["queued"]) <= today):
                continue
            if str(fm.get("show_from") or "") > today:
                continue
            items.append({"path": rel(f), "fm": fm, "start": body.strip()[:600]})
    return items


def needs_alejo(slug, why, next_step, body):
    """A generated item for something only Alejo can do. Idempotent per slug."""
    existing = list((DESK / "generated").glob(f"20*/*-{slug}.md"))
    if existing:
        return existing[0]
    today = now_local().date()
    path = DESK / "generated" / f"{today:%Y-%m}" / f"{today}-{slug}.md"
    write_item(path, {"people": [], "why": why, "next": next_step}, body)
    return path
