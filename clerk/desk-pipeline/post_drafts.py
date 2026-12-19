#!/usr/bin/env python3
"""Draft Slack posts for things Alejo read: one unasked generated item per draft, for the docket's optional section.

post_drafts.py            run GPT Astra (Codex, read-only) in desk with jobs/post-drafts.md, write the items, commit
post_drafts.py --dry-run  run it and print the items; write and commit nothing

Codex runs with its own CODEX_HOME in the data folder, holding only a copy of ~/.codex/auth.json, so agent's
global Codex instructions and hooks don't reach it. The copy and the original are kept in step both ways.
"""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from lib import DATA, DESK, HERE, UTC, desk_commit, desk_pull, load, log, now_local, run_job, save, slugify, write_item

MODEL = "gpt-6.2-astra"
MAX_DRAFTS = 2
STATE = "post-drafts.json"  # {"drafted": {url: date drafted}}
CODEX_HOME = DATA / "codex-home"
AUTH = Path.home() / ".codex/auth.json"
CHANNELS = ("ai-enablement-champions", "too-much-ai")
TIMEOUT = 45 * 60

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["drafts"],
    "properties": {"drafts": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["url", "title", "channel", "post", "read_on"],
        "properties": {"url": {"type": "string"}, "title": {"type": "string"},
                       "channel": {"type": "string", "enum": list(CHANNELS)},
                       "post": {"type": "string"}, "read_on": {"type": "string"}}}}},
}


def auth_in():
    """Copy the real auth.json into the run's CODEX_HOME when it is newer or the copy is missing."""
    CODEX_HOME.mkdir(parents=True, exist_ok=True)
    os.chmod(CODEX_HOME, 0o700)
    copy = CODEX_HOME / "auth.json"
    if not copy.exists() or AUTH.stat().st_mtime > copy.stat().st_mtime:
        shutil.copy2(AUTH, copy)
    os.chmod(copy, 0o600)
    return copy.read_bytes()


def auth_out(before):
    """Copy a token the run refreshed back to the real auth.json."""
    copy = CODEX_HOME / "auth.json"
    if copy.exists() and copy.read_bytes() != before:
        shutil.copy2(copy, AUTH)
        os.chmod(AUTH, 0o600)
        log("post-drafts: Codex refreshed its login; copied back to ~/.codex/auth.json")


def astra(prompt):
    """Run Astra read-only in desk; returns its drafts."""
    before = auth_in()
    logf = DATA / "logs" / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-post-drafts.jsonl"
    logf.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        schema, out = Path(tmp) / "schema.json", Path(tmp) / "out.json"
        schema.write_text(json.dumps(SCHEMA))
        env = {k: v for k, v in os.environ.items() if k != "OP_SERVICE_ACCOUNT_TOKEN"}
        env["CODEX_HOME"] = str(CODEX_HOME)
        cmd = ["codex", "exec", "-m", MODEL, "-s", "read-only", "--skip-git-repo-check", "--disable", "apps",
               "-c", "project_doc_max_bytes=0", "--ephemeral", "--json", "--output-schema", str(schema),
               "-o", str(out), "-"]
        try:
            with open(logf, "w") as lf:
                r = subprocess.run(cmd, input=prompt, text=True, cwd=DESK, env=env, stdout=lf,
                                   stderr=subprocess.STDOUT, timeout=TIMEOUT)
        finally:
            auth_out(before)
        text = out.read_text() if out.exists() else ""
    if r.returncode or not text.strip():
        raise RuntimeError(f"codex exited {r.returncode} with no answer; log {logf}")
    return json.loads(text)["drafts"]


def links_file(url, read_on):
    """The links day file (relative to desk) that lists `url`, else the day file for `read_on`, else None."""
    try:
        day = date.fromisoformat(read_on)
    except ValueError:
        day = now_local().date()
    days = [day] + [now_local().date() - timedelta(days=i) for i in range(4)]
    files = [DESK / "links" / g / f"{d:%Y-%m}" / f"{d}.md" for d in days for g in ("work", "other")]
    for f in files:
        if f.exists() and url in f.read_text():
            return str(f.relative_to(DESK))
    return next((str(f.relative_to(DESK)) for f in files[:2] if f.exists()), None)


def item(d, today):
    """(path, frontmatter, body) of the generated item for one draft."""
    src = links_file(d["url"], d["read_on"])
    path = DESK / "generated" / f"{today:%Y-%m}" / f"{today}-post-{slugify(d['title'], 5)}.md"
    fm = {"people": [], "from": src, "source": "post-drafts", "unasked": True,
          "why": f"Alejo read \"{d['title']}\" on {d['read_on']}; predicted post for #{d['channel']}",
          "next": f"post it in #{d['channel']}, edit it first, or skip"}
    fm = {k: v for k, v in fm.items() if v is not None}
    head = (f"[from](../../{src}) · " if src else "") + f"[{d['title']}]({d['url']})"
    body = f"{head}\n\n## Slack draft (predicted post for #{d['channel']})\n\n```\n{d['post'].strip()}\n```"
    return path, fm, body


def run(dry_run=False):
    desk_pull()
    st = load(STATE)
    drafted = st.setdefault("drafted", {})
    now = now_local()
    prompt = (HERE / "jobs/post-drafts.md").read_text() + "\n\n## This run\n\n" + json.dumps({
        "now": now.isoformat(timespec="minutes"),
        "max_drafts": MAX_DRAFTS,
        "already_drafted": sorted(drafted),
    }, indent=1, ensure_ascii=False)
    started = time.monotonic()
    drafts = astra(prompt)
    log(f"post-drafts: {len(drafts)} drafts in {int(time.monotonic() - started)} s")
    drafts = [d for d in drafts if d["url"] not in drafted][:MAX_DRAFTS]
    made = []
    for d in drafts:
        path, fm, body = item(d, now.date())
        if dry_run:
            print(f"--- {path.relative_to(DESK)}")
            print(json.dumps(fm, ensure_ascii=False))
            print(body, "\n")
            continue
        if path.exists():
            path = path.with_name(path.stem + f"-{int(time.time())}.md")
        write_item(path, fm, body)
        made.append(path)
        drafted[d["url"]] = now.date().isoformat()
    if dry_run:
        print(f"{len(drafts)} drafts (dry run: nothing written)")
        return
    if made:
        desk_commit(f"Post drafts for {len(made)} things Alejo read", made)
    save(STATE, st)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.dry_run:
        run(dry_run=True)
    else:
        run_job("post-drafts", run)
