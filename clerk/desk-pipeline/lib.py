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
DESK = BEST / "systems" / "desk"
DATA = Path.home() / ".local/share/desk-pipeline"
SHARE = Path("/srv/agent-share/desk-pipeline")
BROKER = "http://127.0.0.1:8790"
CONFIG = json.loads((HERE / "config.json").read_text())
OPEN_BASE = CONFIG["open_base"]
UTC = timezone.utc
# Alejo's tailnet login, which Tailscale Serve sends as Tailscale-User-Login: the only one that may save on
# /o or act on the docket page.
EDITOR_LOGIN = "you@example.com"
SERVER_COMMITTER = "Desk pipeline (agent server)"
GIT_ENV = {**os.environ, "GIT_COMMITTER_NAME": SERVER_COMMITTER}

DATA.mkdir(parents=True, exist_ok=True)
(DATA / "logs").mkdir(exist_ok=True)

# Item pages' implicit signals (time on screen, scrolling, views, opens): an append-only log per item, outside
# git, so they never make a desk commit. Only explicit answers (grades, picks, comments) go to answers.json.
PAGE_EVENTS = DATA / "page-events"
# Fields that are implicit signals wherever they appear in a page's answers; /o moves them to the log.
IMPLICIT_FIELDS = frozenset({
    "views", "first_seen", "last_seen", "seen_ms", "focus_ms", "read_ms", "dwell_ms", "visible_ms",
    "opened", "opens", "first_opened", "passed", "expanded", "expands", "scroll", "scrolled", "scroll_pct",
    "max_scroll", "sessions", "updated"})


def split_implicit(value):
    """(explicit, implicit) parts of a page's answers: implicit holds every IMPLICIT_FIELDS key found in nested
    objects, at the same path; explicit is the rest. Lists (such as comments) are kept whole as explicit."""
    if not isinstance(value, dict):
        return value, None
    explicit, implicit = {}, {}
    for k, v in value.items():
        if k in IMPLICIT_FIELDS:
            implicit[k] = v
            continue
        e, i = split_implicit(v)
        if isinstance(v, dict) and not e and i:
            implicit[k] = i  # an object of signals only (a card he only looked at) isn't an answer
            continue
        explicit[k] = e
        if i:
            implicit[k] = i
    return explicit, implicit or None


def page_events(slug, events_dir=None):
    """Every event logged for an item (the folder name), oldest first; lines that don't parse are skipped."""
    f = (events_dir or PAGE_EVENTS) / f"{slug}.jsonl"
    out = []
    if f.is_file():
        for line in f.read_text(errors="replace").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict):
                out.append(e)
    return out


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


def mail_thread(thread_id, folder):
    """Sender, subject and date of a mail thread from the sorter's week files in `folder` (the mail data
    folder), newest week first, or {} when the sorter never recorded it."""
    for f in sorted(Path(folder).glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].json"), reverse=True):
        try:
            week = json.loads(f.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        for records in week.values():
            for r in records if isinstance(records, list) else []:
                if isinstance(r, dict) and r.get("thread_id") == thread_id:
                    return {k: r.get(k) for k in ("from", "subject", "date")}
    return {}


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
TEST_UPSTREAMS = {"granola": "https://public-api.granola.ai", "slack-ai-uplift": "https://slack.com/api"}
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


# ---------- telling Alejo: the docket page; Slack only for a call doc that needs his review ----------


def slack_dm_alejo(text):
    """A direct message from the Clerk bot to Alejo, and nobody else. Used only by calls.py, for a call
    recorded to share, whose doc needs his review (he asked to be pinged on Slack)."""
    channel = slack("slack-bot", "conversations.open", users=CONFIG["alejo_slack"]["ai-uplift"])["channel"]["id"]
    slack("slack-bot", "chat.postMessage", channel=channel, text=text, unfurl_links="false")



DOCKET_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def latest_docket():
    """Name of the latest real docket in dockets/ (not a test or preview), or None."""
    names = sorted(f.stem for f in (DATA / "dockets").glob("*.json") if DOCKET_NAME.match(f.stem))
    return names[-1] if names else None


def post(text, docket=None, kind="answer", request=None):
    """Show `text` on the docket page, in the answers strip of `docket` (a docket name, or patterns-<date>
    for a usage review; default: the latest docket). kind: `answer` (a reply run's answer) or `notice`
    (what the page's skips and snoozes did). `request` is what Alejo asked, shown above the answer and
    given to later reply runs as history. Kept in answers/<docket>.json. Apart from slack_dm_alejo, the pipeline sends
    no Slack messages; this and alert() are how it tells Alejo anything."""
    name = docket or latest_docket() or now_local().date().isoformat()
    with lock("answers", wait=60):
        items = load(f"answers/{name}.json", [])
        items.append({"at": datetime.now(UTC).isoformat(timespec="seconds"), "kind": kind, "text": text.strip(),
                      **({"request": request.strip()} if request else {})})
        save(f"answers/{name}.json", items)
    return name


ALERT_DAYS = 2


def alert(text, *, tracked=False, stopped=None):
    """Something that needs Alejo now (a job or source failing twice, a call that couldn't be filed, the
    docket failing). Tracked failures are shown from current health; other events for ALERT_DAYS."""
    with lock("answers", wait=60):
        items = load("alerts.json", [])
        items.append({"at": datetime.now(UTC).isoformat(timespec="seconds"), "text": text.strip(), "tracked": tracked,
                      **({"stopped": stopped} if stopped else {})})
        save("alerts.json", items[-200:])


def stopped_actions(docket, pairs):
    return {"docket": docket, "actions": [{"entry": entry, "at": a["at"], "stopped_at": a["applied_at"]}
                                         for entry, a in pairs]}


def attach_legacy_stopped_actions():
    """On upgrade, attach action IDs only where the terminal timestamps identify the whole stopped batch."""
    message = re.compile(r"^(\d+) action\(s\) on the ((?:patterns-)?\d{4}-\d{2}-\d{2}(?:-test)?) "
                         r"docket page failed (\d+) times and were stopped;")
    since = (datetime.now(UTC) - timedelta(days=ALERT_DAYS)).isoformat()
    with lock("answers", wait=60):
        alerts = load("alerts.json", [])
        changed = False
        for a in alerts:
            if a.get("stopped") or a["at"] < since:
                continue
            match = message.match(a["text"])
            if not match:
                continue
            count, docket, attempts = match.groups()
            pairs = [(entry, action) for entry, group in load(f"page-actions/{docket}.json").items()
                     for action in group if action.get("status") in ("failed", "applied")
                     and action.get("attempts") == int(attempts) and action.get("last_error") and action.get("applied_at")
                     and datetime.fromisoformat(action["applied_at"]).isoformat(timespec="seconds") == a["at"]]
            if len(pairs) == int(count):
                a["stopped"] = stopped_actions(docket, pairs)
                changed = True
        if changed:
            save("alerts.json", alerts)


def stopped_notice_open(stopped):
    actions = load(f"page-actions/{stopped['docket']}.json")
    for ref in stopped["actions"]:
        action = next((x for x in actions.get(ref["entry"], []) if x["at"] == ref["at"]), None)
        if not action or action.get("status") not in ("applied", "failed"):
            return True
        # A later terminal timestamp means this action succeeded or a new failure superseded this one.
        finished = action.get("applied_at")
        if not finished or datetime.fromisoformat(finished) <= datetime.fromisoformat(ref["stopped_at"]):
            return True
    return False


def recent_alerts(days=ALERT_DAYS):
    since = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    # Older records have only text; job, source and publication failures already have live state.
    legacy = tuple(label + " " for label in (*JOB_LABELS.values(), *SOURCE_LABELS.values(), "shared docs"))
    return [a for a in load("alerts.json", []) if a.get("at", "") >= since
            and not a.get("tracked", a["text"].startswith((*legacy, "The 8 am docket failed:")))
            and (not a.get("stopped") or stopped_notice_open(a["stopped"]))]


# ---------- job health: alert Alejo when a whole job keeps failing ----------

JOB_LABELS = {"record": "Recording (desk-record)", "generate": "Generated work (desk-generate)",
              "replies": "Docket replies (desk-replies)",
              "links": "Links from Chrome (desk-links)",
              "calendar": "Calendar copy (desk-calendar)",
              "post-drafts": "Slack post drafts (desk-post-drafts)",
              "mail-roundup": "Weekly mail roundup (desk-mail-roundup)",
              "generate-morning": "The 07:30 morning generation (desk-docket)"}
# The morning generation runs inside desk-docket and only once a day, so its first failure alerts.
JOB_UNITS = {"generate-morning": "desk-docket"}
ALERT_AFTER = {"generate-morning": 1, "mail-roundup": 1}  # weekly: a second failure would be a week later


def job_result(name, err):
    """Record a job's outcome (None or the exception); alert once on its second failure in a row (its
    first, for the jobs in ALERT_AFTER)."""
    with lock("job-health", wait=60):
        jobs = load("job-health.json")
        j = jobs.setdefault(name, {"fails": 0})
        try:
            if err is None:
                if j.get("notified"):
                    log(f"{JOB_LABELS.get(name, name)} is working again after {j['fails']} failed runs")
                jobs[name] = {"fails": 0}
            else:
                j["fails"] += 1
                j["last_error"] = str(err)[:500] or repr(err)
                if j["fails"] >= ALERT_AFTER.get(name, 2) and not j.get("notified"):
                    alert(job_failure(name, j), tracked=True)
                    j["notified"] = True
        finally:
            save("job-health.json", jobs)


def job_failure(name, health):
    first = (health.get("last_error") or "No error message recorded").splitlines()[0][:300].rstrip(".")
    count = f" {health['fails']} times in a row" if health["fails"] > 1 else ""
    unit = JOB_UNITS.get(name, "desk-" + name)
    return (f"{JOB_LABELS.get(name, name)} failed{count}. {first}. "
            f"See `journalctl --user -u {unit}` as agent on the server.")


def docket_failure(error):
    return f"The 8 am docket failed: {error}. It retries every 15 minutes."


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

SOURCE_LABELS = {"gmail you@example.com": "Personal Gmail", "gmail you@work.example": "[org] Gmail",
                 "slack ai-uplift": "AI Uplift Slack", "granola": "Granola", "notes": "Google Docs"}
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
            return (f"{label} session expired ({code}): on the Mac, run `~/best/systems/clerk/bin/refresh-slack-session {ws}`")
    if "anthropic/" in e and re.search(r"HTTP 40[13]", e):
        return (f"{label} recording can't classify mail, the Anthropic API key was rejected: put a new key in "
                f"1Password item '<1Password item>' (vault server-agents)")
    if (source.startswith("gmail ") or source == "notes") and GOOGLE_AUTH.search(e):
        account = source.split(" ", 1)[1] if source != "notes" else "you@example.com"
        return (f"{label} sign-in expired: as alejo on the server, run `gog auth add {account}` "
                f"and finish the browser sign-in")
    if source == "granola" and re.search(r"HTTP 40[13]", e):
        return ("Granola API key rejected: put a new key in 1Password item '<1Password item>' "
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
    """Record each source's outcome ({source: None or the error}); alert once on the second failure in a
    row."""
    h = load(health_file(test))
    for source in [s for s in h if s.startswith("gmail ") and s[6:] not in CONFIG["gmail_accounts"]]:
        del h[source]  # an account no longer captured (removed from config.json) has nothing to alert about
    prefix = TEST_PREFIX if test else ""
    for source, err in results.items():
        s = h.get(source, {})
        label = SOURCE_LABELS.get(source, source)
        if err is None:
            if s.get("alerted"):  # no alert: a recovery needs nothing from Alejo; the docket line goes away
                log(f"health: {prefix}{label} recording is working again")
            h[source] = {"fails": 0}
            continue
        s["fails"] = s.get("fails", 0) + 1
        s.setdefault("since", datetime.now(UTC).isoformat(timespec="seconds"))
        s["error"], s["line"] = str(err)[:500], describe_failure(source, err)
        log(f"health: {source} failed {s['fails']} in a row: {s['error'][:200]}")
        if s["fails"] >= 2 and not s.get("alerted"):
            try:
                alert(prefix + s["line"], tracked=not test)
                s["alerted"] = True
            except Exception as e:  # tried again next pass
                log(f"health: alert failed: {e}")
        h[source] = s
    save(health_file(test), h)


def alert_lines(test=False):
    """Current source, broker, job and publication failures."""
    prefix = TEST_PREFIX if test else ""
    lines = [prefix + s["line"] for s in load(health_file(test)).values() if s.get("alerted")]
    lines.extend(prefix + line for line in broker_route_lines())
    if not test:
        lines.extend(job_failure(name, j) for name, j in load("job-health.json").items() if j.get("notified"))
        published = latest_docket() or ""
        pending = [r for day, r in sorted(load("docket-runs.json").items())
                   if day > published and r.get("error_notified") and r.get("error")]
        if pending:
            lines.append(docket_failure(pending[-1]["error"]))
    return lines


def broker_status():
    """The broker's GET /_status as a dict, or None when it doesn't answer or predates /_status."""
    try:
        with urllib.request.urlopen(BROKER + "/_status", timeout=5) as r:
            return json.loads(r.read())
    except (OSError, ValueError):
        return None


def route_fix(name, s):
    """What to do about broker route `name`, whose /_status entry `s` is unreadable or rejected."""
    if name == "_vault":
        return "check the broker's service-account token (`op-agent item list --vault server-agents` as alejo)"
    if name == "_routes.json":
        return "fix the installed `~/.local/lib/agent-broker/routes.json` (as alejo)"
    if s.get("source") == "vault":
        return (f"fix 1Password item `{name}` in vault server-agents: fields `credential`, `upstream` (https://...), "
                f"optionally `header`, `allow`, `probe`")
    if s.get("state") == "rejected":
        return "the saved credential no longer works: save a fresh one in the 1Password item its routes.json entry names"
    return "the 1Password item its routes.json entry names can't be read"


def broker_route_lines():
    """One line per broker route /_status reports as unreadable or rejected, saying what to fix. Empty
    when the broker is unreachable (recording alerts cover that) or predates /_status."""
    lines = []
    for name, s in sorted((broker_status() or {}).items()):
        if s.get("state") not in ("unreadable", "rejected"):
            continue
        lines.append(f"Broker route `{name}` is {s['state']} ({s.get('reason') or 'no reason given'}): "
                     f"{route_fix(name, s)}.")
    return lines


# ---------- Claude Code runs ----------

# A unit's TimeoutStartSec in seconds, which its unit file passes as DESK_TIME_LIMIT. Each Claude run is cut
# off FINISH_MARGIN before it, so the job's own error path (commit what was written, put page actions back,
# alert) runs before systemd kills the whole job. A run that would get under MIN_RUN isn't started.
TIME_LIMIT = int(os.environ.get("DESK_TIME_LIMIT") or 0)
STARTED = time.monotonic()
FINISH_MARGIN = 15 * 60
MIN_RUN = 5 * 60


def plan_model(prompt, system=None, model=None, timeout=300):
    """One short model call through `claude -p` on the server's Claude plans, with no tools. For judgment
    calls on many items (tagging, gists), where Sonnet does much better than Haiku and the plan costs nothing extra.
    Returns the reply text; raises on an error."""
    cmd = [CLAUDE, "-p", "--model", model or CONFIG["judge_model"], "--tools", "",
           "--output-format", "json"] + (["--system-prompt", system] if system else [])
    env = {k: v for k, v in os.environ.items() if k != "OP_SERVICE_ACCOUNT_TOKEN"}
    for attempt in (1, 2):
        out = subprocess.run(cmd, input=prompt, text=True, capture_output=True, cwd="/tmp", env=env, timeout=timeout)
        try:
            d = json.loads(out.stdout)
        except ValueError:
            raise RuntimeError(f"claude -p: {(out.stdout or out.stderr)[-300:]}")
        if not (attempt == 1 and usage_limited(d)):
            break
    if d.get("is_error"):
        raise RuntimeError(f"claude -p: {str(d.get('result'))[:300]}")
    return d.get("result", "")


# The server's account launcher (projects/2026-11-22-claude-rotate): runs start on the preferred Claude
# account, or on primary, the one paired with Alejo's Chrome, when they ask for Chrome.
CLAUDE = str(Path.home() / ".local/share/claude-rotate/bin/claude")


def usage_limited(d):
    """Whether a `claude -p` JSON reply is a refusal for a usage limit. Running again then lands on another
    account: the launcher reads the refusal from the account's transcript."""
    return d.get("api_error") == "usage_limit_reached" or d.get("api_error_status") == 429


def run_claude(prompt, access, cwd, name, timeout=3 * 3600):
    """Run `claude -p` on the server's Claude plan login. Returns (result text, is_error, log path). Raises
    subprocess.TimeoutExpired after `timeout` seconds, or sooner when the job's DESK_TIME_LIMIT is near."""
    if TIME_LIMIT:
        left = TIME_LIMIT - (time.monotonic() - STARTED) - FINISH_MARGIN
        if left < MIN_RUN:
            raise TimeoutError(f"no time left in this job's {TIME_LIMIT // 60} min for the {name} run")
        timeout = min(timeout, left)
    logf = DATA / "logs" / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{name}.json"
    errf = logf.with_suffix(".err")  # the launcher's notes and Claude's stderr, kept out of the JSON
    env = {k: v for k, v in os.environ.items() if k != "OP_SERVICE_ACCOUNT_TOKEN"}
    cmd = [CLAUDE, "-p", "--model", CONFIG["model"], "--output-format", "json", *access]
    started = time.monotonic()
    for attempt in (1, 2):
        with open(logf, "w") as out, open(errf, "a") as err:
            subprocess.run(cmd, input=prompt, text=True, cwd=cwd, env=env, stdout=out, stderr=err,
                           timeout=max(60, timeout - (time.monotonic() - started)))
        try:
            d = json.loads(logf.read_text())
        except (json.JSONDecodeError, ValueError):
            d = None
        if attempt == 2 or d is None or not usage_limited(d):
            break
        logf.rename(logf.with_name(logf.stem + "-limit.json"))
        with open(errf, "a") as err:
            err.write("usage limit; retrying\n")
    if not errf.stat().st_size:
        errf.unlink()
    if d is None:
        return (logf.read_text() + (errf.read_text() if errf.exists() else ""))[-1500:], True, logf
    return d.get("result", ""), bool(d.get("is_error")), logf


def live_state():
    """What works right now for this user (live.py), for a run's context: broker routes, the broker's commands,
    whether the Mac answers, the deputy runner, Chrome logins and the age of the copied data. Checked now,
    because a status line in a doc or an item can be days old. Never raises."""
    import live
    try:
        return live.snapshot()
    except Exception as e:
        return {"error": f"the live checks failed ({type(e).__name__}: {e}); run ~/work/clerk/desk-pipeline/live.py"}


# Jobs that read every conversation get only reading tools and writes inside desk.
def restricted_access(*extra):
    return ["--permission-mode", "dontAsk", "--allowedTools",
            " ".join(["Read", "Glob", "Grep", "Bash(date:*)", "Bash(TZ=* date:*)", *extra])]


# Read-only extras a restricted job's brief may tell it to use. dontAsk denies anything not listed, so a
# brief that names a tool must have its job grant it (tests/test_job_grants.py checks the docket's).
MSGS_READ = (f"Bash({HERE.parent / 'tools/msgs'}:*)", "Bash(~/work/clerk/tools/msgs:*)")  # Signal, WhatsApp, Telegram
# Gmail, read only: gog limited to search and reading, so it works on any Claude account.
GMAIL_READ = (f"Bash({HERE.parent / 'tools/gmail-read'}:*)", "Bash(~/work/clerk/tools/gmail-read:*)")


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


def plain(v):
    """v with YAML dates as ISO strings, so frontmatter values can go into JSON. YAML reads an
    unquoted `due: 2026-11-21` as a date, which json.dumps refuses."""
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [plain(x) for x in v]
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return v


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


# A file that copies something outside desk (a Gmail or Slack thread, a call, a Google Doc, a day's pages or
# calendar) carries `synced:`, when its copy was last brought in line with its source (desk AGENTS.md rule 9).
SYNCED_LINE = re.compile(r"^synced: [^\n]*\n", re.M)


def synced_now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def stamp_synced(new, old):
    """`new`, a mirror file's text (frontmatter first, no `synced:` in it), with `synced:` now as its last
    frontmatter line. None when `old`, the file as it is, already holds the same content: a pass that finds
    nothing new rewrites nothing, and the stamp keeps the time the copy last changed."""
    if old is not None:
        head = old[:old.find("\n---\n", 4) + 5]
        if SYNCED_LINE.search(head) and SYNCED_LINE.sub("", head, count=1) + old[len(head):] == new:
            return None
    end = new.index("\n---\n", 4)
    return new[:end] + f"\nsynced: {synced_now()}" + new[end:]


def slugify(text, words=6):
    text = unicodedata.normalize("NFKD", text or "").lower().replace("&", "and")
    text = re.sub(r"^(re|fwd?|fw)\s*:\s*", "", text.strip())
    parts = re.findall(r"[a-z0-9]+", text.encode("ascii", "ignore").decode())
    return "-".join(parts[:words])[:60].strip("-") or "untitled"


LEADING_DATE = re.compile(r"^\s*(\d{4}-\d{2}-\d{2}|\d{2}-\d{2}-\d{4})[\s_:\-–—]*")


def undated(title):
    """The title without a leading date, which item names already start with."""
    return LEADING_DATE.sub("", title or "")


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


# ---------- running: watches and timers ----------

WATCHES = Path.home() / ".local/share/gmail-review/watches"


def watch_states(root=None, now=None):
    """Every open watch (mail/jobs/watches.py) with its last run and result; `flag` says why it needs Alejo:
    an error, a missed run (overdue against its interval), a step only he can do or an unreadable interval, else None."""
    if str(CLERK / "mail/jobs") not in sys.path:
        sys.path.insert(0, str(CLERK / "mail/jobs"))
    import watches
    out = []
    for s in watches.status(root or WATCHES, now):
        s["flag"] = ("error" if s.get("error") else "missed a run" if s.get("overdue")
                     else "needs you" if s.get("needs") else "bad interval" if s.get("bad_every") else None)
        out.append(s)
    return out


def timers():
    """The agent user's systemd timers, one line each: unit, last and next run (ISO, UTC), and whether its
    service last failed. [] when systemctl can't be reached."""
    env = {**os.environ, "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"}

    def sysctl(*args):
        out = subprocess.run(["systemctl", "--user", *args, "-o", "json"], capture_output=True, text=True, timeout=10, env=env)
        return json.loads(out.stdout or "[]")

    def iso(us):
        return datetime.fromtimestamp(us / 1e6, UTC).isoformat(timespec="minutes") if us else None
    try:
        failed = {u.get("unit") for u in sysctl("list-units", "--failed")}
        return [{"unit": t["unit"].removesuffix(".timer"), "last": iso(t.get("last")), "next": iso(t.get("next")),
                 "failed": t.get("activates") in failed} for t in sysctl("list-timers", "--all") if t.get("unit")]
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def running():
    """The registry of what runs by itself, for the docket page's Running line."""
    return {"watches": watch_states(), "timers": timers()}


# ---------- people ----------

COMMON_MAIL = {"gmail", "googlemail", "outlook", "hotmail", "yahoo", "icloud", "me", "proton", "protonmail", "live"}


class People:
    """Index of systems/desk/people by identity (email or `<workspace>:<slack id>`) and by name."""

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


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=GIT_ENV)


def commit_leftovers(repo):
    """Commit whatever a job left uncommitted, so it can't block the next pull. A messy history
    is the price; a blocked clone stops every job."""
    _git(repo, "add", "-A")
    files = _git(repo, "diff", "--cached", "--name-only").stdout.split()
    if files:
        shown = ", ".join(files[:5]) + (f" and {len(files) - 5} more" if len(files) > 5 else "")
        _git(repo, "commit", "-q", "-m", f"Commit changes a job left uncommitted: {shown}")
    return files


def _desk_sync_once(push):
    """Commit leftovers, pull desk with rebase, and push when asked. Returns None, or the error as text."""
    commit_leftovers(DESK)
    pull = ["pull", "--rebase", "-X", "ours", "-q"]  # in a rebase, "ours" is the remote: Alejo's version wins
    out = _git(DESK, *pull)
    if out.returncode:
        _git(DESK, "rebase", "--abort")  # a rebase left half done would block every later pull
        return f"git {' '.join(pull)}: {out.stderr.strip()[:500]}"
    if push:
        out = _git(DESK, "push", "-q")
        if out.returncode:
            return f"git push -q: {out.stderr.strip()[:500]}"
    return None


def _desk_sync(push=False, tries=1):
    """Pull (and push) desk. When that keeps failing, the repair agent sorts the clone out and
    the job goes on; the error is raised only if the clone still can't sync after it."""
    for attempt in range(tries):
        if attempt:
            time.sleep(5)
        err = _desk_sync_once(push)
        if err is None:
            broker_back()
            return
    repaired = repair_clone(DESK, err, DESK_REPAIR_NOTES)
    subprocess.run([str(CLERK / "bin/commit-frictions"), "clone repair"], capture_output=True)  # its record
    if repaired:
        err = _desk_sync_once(push)
        if err is None:
            return
    raise RuntimeError(err)


def desk_pull():
    with lock("git"):
        _desk_sync()


def desk_commit(message, paths):
    """Commit the given desk paths (folders or files) and push. Alejo's version wins on conflict."""
    with lock("git"):
        git("add", "-A", "--", *[str(p) for p in paths])
        if not git("diff", "--cached", "--name-only").strip():
            return False
        git("commit", "-q", "-m", message)
        _desk_sync(push=True, tries=3)
        return True


# ---------- clone repair: an agent sorts out a clone that can't pull or push ----------

DESK_REPAIR_NOTES = """This is the desk clone. Its jobs commit everything left uncommitted, then pull with
`git pull --rebase -X ours -q`, so a stray file no longer blocks them: what reaches you is a rebase
left half done, a conflict, or a rejected push. Every change must end up committed. `AGENTS.md` in the clone says what each folder holds."""
CODE_REPAIR_NOTES = """This is the checkout the pipeline's code runs from (clerk is a subfolder). Reply runs edit code
here and commit it themselves, so leave uncommitted changes alone unless they are what blocks
the pull, and pull with `git pull --rebase --autostash -q`. The frictions log,
`clerk/frictions.md`, is appended to from several places: keep every entry from both sides."""
REPAIR_RETRY_HOURS = 6
REPAIR_OPERATIONS = ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "index.lock")


def clone_state(repo):
    """The clone's git state as text: branch against upstream, changed and untracked files,
    any operation left half done, and the two commits."""
    gitdir = Path(_git(repo, "rev-parse", "--absolute-git-dir").stdout.strip())
    doing = [n for n in REPAIR_OPERATIONS if (gitdir / n).exists()]
    return (_git(repo, "status", "--porcelain=v1", "--branch").stdout
            + (f"in progress or left behind in .git: {', '.join(doing)}\n" if doing else "")
            + "HEAD and upstream: " + " ".join(_git(repo, "rev-parse", "HEAD", "@{u}").stdout.split()) + "\n")


def snapshot_clone(repo, folder):
    """Copy what a repair could lose into `folder`: every changed or untracked file, the diff
    against HEAD, and the state. A ref, refs/repair/<folder name>, keeps HEAD's commits."""
    files = folder / "files"
    files.mkdir(parents=True)
    (folder / "state.txt").write_text(clone_state(repo))
    diff = subprocess.run(["git", "-C", str(repo), "diff", "HEAD", "--binary"], capture_output=True).stdout
    (folder / "diff.patch").write_bytes(diff)
    listed = subprocess.run(["git", "-C", str(repo), "ls-files", "-z", "--modified", "--others", "--exclude-standard"],
                            capture_output=True).stdout
    staged = subprocess.run(["git", "-C", str(repo), "diff", "--cached", "--name-only", "-z"], capture_output=True).stdout
    for name in sorted({n for n in (listed + staged).decode(errors="surrogateescape").split("\0") if n}):
        src = Path(repo) / name
        if src.is_file() and not src.is_symlink():
            dest = files / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(src.read_bytes())
    _git(repo, "update-ref", f"refs/repair/{folder.name}", "HEAD")


def agents_in(repo):
    """How many Claude runs are working in the clone right now (their working directory is in it)."""
    n = 0
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            if Path(os.readlink(proc / "cwd")).is_relative_to(repo) and b"claude" in (proc / "cmdline").read_bytes():
                n += 1
        except OSError:
            continue
    return n


def note_repair(which, repo, report, resolved, snapshot):
    """Record a repair in the frictions log, which the docket raises: a new open entry, or one
    more `seen:` on the open entry with the same slug."""
    slug = re.sub(r"[^a-z0-9-]", "", str(report.get("slug") or "").lower()) or "clone-blocked"
    did = " ".join(str(report.get("did") or "the repair agent gave no report").split())
    seen = (f"{now_local():%-d %b %H:%M} {which} couldn't pull or push `{repo}`. "
            + ("Repaired: " if resolved else "NOT repaired, its jobs stay blocked: ") + did
            + ("" if resolved or not report.get("needs_alejo") else f" Needs Alejo: {' '.join(str(report['needs_alejo']).split())}")
            + f" (what was there before the repair: `{snapshot}`)")
    log_text = FRICTIONS.read_text()
    entries = [m for m in re.finditer(rf"^## \S+ {re.escape(slug)}\n(.*?)(?=^## |\Z)", log_text, re.M | re.S)
               if "- status: open" in m.group(1)]
    if entries:
        entry = entries[-1].group(0)
        log_text = log_text.replace(entry, entry.replace("\n- seen: ", f"\n- seen: {seen}; ", 1), 1)
    else:
        log_text = log_text.rstrip() + f"""

## {now_local():%Y-%m-%d} {slug}

- status: open
- seen: {seen}
- what: {report.get('cause') or 'unknown: the repair agent gave no cause'}
- class: {report.get('class') or 'a clone the jobs share that could not pull or push'}
- fix: {report.get('fix') or 'find which job left the clone in this state and make it commit what it writes'}
"""
    FRICTIONS.write_text(log_text)


# The clones' remotes are broker routes (BROKER/github/...), so a broker restart or crash fails every pull
# and push, and so does a route the broker answers 503 for (its credential can't be read, or the routes are
# still loading after a start). The repair agent can only fix git state, so it isn't run for either: the job
# waits for the broker or the route.
BROKER_WAITS = (15, 30, 45, 60)  # seconds between checks of /_status, 2.5 min in all
BROKER_CONNECT = re.compile(r"failed to connect|could(?:n't| not) connect|connection refused|connection reset"
                            r"|empty reply from server|connection timed out|recv failure", re.I)
BROKER_ROUTE_DOWN = re.compile(r"returned error: 503\b|\b503 Service Unavailable", re.I)
ROUTE_UP = ("live", "readable")


def broker_answers():
    """Whether the broker answers HTTP at all: any reply, even an error status, means it is up."""
    try:
        with urllib.request.urlopen(BROKER + "/_status", timeout=5):
            return True
    except urllib.error.HTTPError:
        return True
    except (OSError, ValueError):
        return False


def route_down(route):
    """Why broker route `route` can't be used, from /_status, as (state, reason); None when it is usable."""
    status = broker_status()
    if status is None:
        return "unreachable", f"the broker doesn't answer {BROKER}/_status"
    if status.get("_broker", {}).get("state") == "loading":
        return "loading", status["_broker"].get("reason") or "routes are loading after a start"
    s = status.get(route)
    if s is None:
        return "missing", f"/_status doesn't list a `{route}` route"
    if s.get("state") not in ROUTE_UP:
        return s.get("state") or "unknown", s.get("reason") or "no reason given"
    return None


def broker_back():
    """A sync worked: forget an outage, so the next one alerts again."""
    if load("broker.json"):
        save("broker.json", {})


def wait_out_broker(repo, error):
    """None when `repo`'s failure isn't the broker's. Otherwise the broker isn't answering, the error is a
    connection failure to it, or the broker answered 503 for the remote's route: wait up to BROKER_WAITS for
    the broker (or the route, by /_status), then True when it is back (the caller retries the sync) or False
    when it is still down, after alerting Alejo once per outage."""
    remote = _git(repo, "remote", "get-url", "--push", "origin").stdout.strip()
    if not remote.startswith(BROKER + "/"):
        return None
    route = remote[len(BROKER) + 1:].split("/", 1)[0]
    if BROKER_ROUTE_DOWN.search(error) and not BROKER_CONNECT.search(error):
        def check():
            return route_down(route)
        what = f"the broker's `{route}` route"
    else:
        def check():
            return None if broker_answers() else ("unreachable", "nothing answers")
        what = f"the broker at {BROKER}"
    down = check()
    if not down and what.startswith("the broker at") and not BROKER_CONNECT.search(error):
        return None
    for wait in BROKER_WAITS:
        if not down:
            break
        if TIME_LIMIT and TIME_LIMIT - (time.monotonic() - STARTED) - FINISH_MARGIN < wait:
            break
        log(f"{repo} can't sync: {what} is down ({down[0]}: {down[1]}); checking again in {wait} s")
        time.sleep(wait)
        down = check()
    if not down:
        log(f"{what} is back; {repo} retries its sync without a repair")
        broker_back()
        return True
    log(f"repair of {repo} skipped: {what} is down ({down[0]}: {down[1]}), not the clone")
    if not load("broker.json").get("alerted"):
        if what.startswith("the broker at"):
            text = (f"The credential broker isn't answering at {BROKER}, so the jobs can't pull or push desk or "
                    f"clerk (`{error.strip()[:200]}`). Check `systemctl --user status agent-broker` as alejo and "
                    f"start it if it is stopped; the jobs sync again once it answers `/_status`.")
        else:
            state, reason = down
            fix = (route_fix(route, {**((broker_status() or {}).get(route) or {}), "state": state})
                   if state in ("unreadable", "rejected") else
                   f"check `curl -s {BROKER}/_status` and `svc status agent-broker` as alejo")
            text = (f"The credential broker answers 503 for its `{route}` route, so the jobs can't pull or push "
                    f"desk or clerk. /_status says `{route}` is {state}: {reason}. To fix: {fix}. The jobs sync "
                    f"again once /_status shows `{route}` live; no clone repair was run.")
        try:
            alert(text)
            save("broker.json", {"since": datetime.now(UTC).isoformat(timespec="seconds"), "alerted": True})
        except Exception as e:
            log(f"broker alert failed: {e}")
    return False


def repair_clone(repo, error, notes):
    """A job couldn't pull or push `repo`: run the repair agent (jobs/repair.md) on it and record
    what it did in the frictions log, which the caller commits. The caller holds the clone's
    git lock and retries after a True. The agent gets git, Read, Edit and the broker's /_status only (repair-settings.json), and everything
    uncommitted is copied to repairs/<time>-<clone>/ first, so nothing can be lost. While the
    clone stays in the state a repair left it in, the agent isn't run again for
    REPAIR_RETRY_HOURS: the job fails and the job alert tells Alejo. Nor is it run while another
    agent run is working in the clone: the job fails as it always did and its next run retries.
    When the failure is the broker's, not the clone's, it waits for the broker instead (wait_out_broker)."""
    repo = Path(repo)
    broker = wait_out_broker(repo, error)
    if broker is not None:
        return broker
    which = Path(sys.argv[0]).stem or "a job"
    if agents_in(repo):  # a generation, reply or call run is mid-edit: its changes aren't leftovers, and it commits them
        log(f"repair of {repo} skipped: an agent run is working in it")
        return False
    tried = load("repairs.json")
    last = tried.get(str(repo), {})
    state = clone_state(repo)
    if last.get("state") == state and last.get("at", "") > (datetime.now(UTC) - timedelta(hours=REPAIR_RETRY_HOURS)).isoformat():
        log(f"repair of {repo} skipped: unchanged since the repair at {last['at']}")
        return False
    snapshot = DATA / "repairs" / f"{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}-{repo.name}"
    report, resolved = {}, False
    try:
        snapshot_clone(repo, snapshot)
        prompt = (HERE / "jobs/repair.md").read_text() + f"""

## This clone

- Clone: {repo}
- Job that was blocked: {which}
- Its error: {error}
- Copy of everything uncommitted, taken just now: {snapshot}
- Frictions log: {FRICTIONS}

{notes}

`git status --porcelain --branch` and what is in progress:

```
{state}```
"""
        os.environ["GIT_COMMITTER_NAME"] = SERVER_COMMITTER  # the agent's commits are server commits
        # --add-dir: a Bash command naming a path outside the working directory is denied in dontAsk mode, and
        # so is the whole compound command it is part of (the 21 Nov repair lost its only git command that way).
        result, is_error, logf = run_claude(prompt, ["--permission-mode", "dontAsk", "--settings", str(HERE / "repair-settings.json"),
                                                     "--add-dir", str(snapshot)],
                                            repo, f"repair-{repo.name}", timeout=20 * 60)
        m = re.search(r"\{.*\}", result or "", re.S)
        try:
            report = json.loads(m.group(0)) if m else {}
        except json.JSONDecodeError:
            report = {}
        if is_error or not report:
            report.setdefault("did", f"the repair agent failed; log {logf}")
        resolved = bool(report.get("resolved")) and not is_error
    except Exception as e:  # the job then fails with its own error, as it did before repairs existed
        report = {"did": f"the repair could not run: {type(e).__name__}: {e}"[:300]}
    log(f"repair of {repo}: {'resolved' if resolved else 'NOT resolved'}: {report.get('did')}")
    tried[str(repo)] = {"state": clone_state(repo), "at": datetime.now(UTC).isoformat(), "resolved": resolved}
    save("repairs.json", tried)
    try:
        note_repair(which, repo, report, resolved, snapshot)
    except Exception as e:
        log(f"repair of {repo} not recorded in the frictions log: {e}")
    return resolved


def commit_frictions(which):
    """Commit and push the frictions log if this run changed it."""
    def run():
        return subprocess.run([str(CLERK / "bin/commit-frictions"), which], capture_output=True, text=True)
    out = run()
    if out.returncode:
        with lock("clerk-git"):  # the lock commit-frictions takes
            top = _git(CLERK, "rev-parse", "--show-toplevel").stdout.strip()
            repair_clone(top, f"bin/commit-frictions: {out.stderr.strip()[:300]}", CODE_REPAIR_NOTES)
        out = run()  # also commits the repair's own record
    if out.returncode:
        log(f"frictions log not pushed: {out.stderr.strip()[:300]}")


BAD_FM_SLUG = "unparsable-frontmatter"


FM_FIELD = re.compile(r"^([A-Za-z_][\w-]*): (.+)$")


def quote_hash_values(text):
    """text with every top-level frontmatter value that holds " #" double-quoted. Unquoted,
    YAML reads " #" as the start of a comment, so "why: asked in #too-much-ai" parses as
    "asked in" with no error. Agents never mean a comment there."""
    end = text.find("\n---\n", 4)
    if not text.startswith("---\n") or end == -1:
        return text
    lines = text[4:end].split("\n")
    for i, line in enumerate(lines):
        m = FM_FIELD.match(line)
        if m and " #" in m.group(2) and m.group(2)[0] not in "\"'[{|>&*!":
            lines[i] = f"{m.group(1)}: {json.dumps(m.group(2).rstrip(), ensure_ascii=False)}"
    return "---\n" + "\n".join(lines) + text[end:]


def check_frontmatter(which):
    """Agents write item frontmatter by hand; read_fm treats YAML it can't parse as no
    frontmatter at all, so such an item loses its status and fields silently. First quote
    values that " #" would cut short (quote_hash_values) and commit that. Then list every
    file in generated/, requested/ and people/ whose frontmatter doesn't parse in an open
    frictions entry, which the docket raises. Returns the bad paths."""
    quoted = []
    for folder in ("generated", "requested", "people"):
        for p in sorted((DESK / folder).rglob("*.md")):
            text = p.read_text()
            fixed = quote_hash_values(text)
            if fixed != text:
                p.write_text(fixed)
                quoted.append(p)
    if quoted:
        log(f"quoted frontmatter values cut at ' #': {', '.join(str(p.relative_to(DESK)) for p in quoted)}")
        desk_commit("Quote frontmatter values YAML would cut at ' #'", quoted)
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
    m = next((m for m in re.finditer(rf"^## \S+ {BAD_FM_SLUG}\n(.*?)(?=^## |\Z)", log_text, re.M | re.S)
              if "- status: open" in m.group(1)), None)
    if m:
        new = [(p, e) for p, e in bad if f"`systems/desk/{p}`" not in m.group(1)]
        if not new:
            return [p for p, _ in bad]
        seen = f"{now_local():%-d %b} {which}: " + "; ".join(f"`systems/desk/{p}` ({e})" for p, e in new)
        entry = m.group(0).replace("\n- seen: ", f"\n- seen: {seen}; ", 1)
        log_text = log_text.replace(m.group(0), entry, 1)
    else:
        files = "; ".join(f"`systems/desk/{p}` ({e})" for p, e in bad)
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

def stale_items(days=90):
    """Items the docket dropped as stale (`stale: true`, closed in the last `days` days), with `why:` and `next:`, so the
    generate and docket jobs can bring one back beside a new item on the same matter."""
    since = (now_local().date() - timedelta(days=days)).isoformat()
    out = []
    for folder in ("generated", "generated/archive", "requested"):
        for f in sorted((DESK / folder).glob("20*/*")):
            p = f / "README.md" if f.is_dir() else f
            if p.suffix != ".md" or not p.exists():
                continue
            fm, _ = read_fm(p)
            if fm.get("stale") and str(fm.get("closed") or "") >= since:
                out.append({"ref": rel(f), "title": fm.get("title"), "why": fm.get("why"), "next": fm.get("next"),
                            "closed": str(fm.get("closed"))})
    return out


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
