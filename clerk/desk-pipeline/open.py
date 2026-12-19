#!/usr/bin/env python3
"""The /o page: /o?p=<path relative to ~/best> shows a file or folder from the agent server's clones and edits it.

GET  /o?p=PATH          the file, rendered in Umi's style (Markdown) or as source (other text); a folder lists
                        its entries. The clone is fast-forwarded first when it is behind and clean.
GET  /o?p=PATH&raw=1    the file's bytes, for images the page shows.
GET  /o?p=PATH&run=1    an item's HTML page (review or practice page) run as a page, under a nonce CSP. Only
                        `.html` files inside an item folder under systems/desk/generated/ or systems/desk/requested/.
GET  /o?asset=NAME      the page's fonts (Umi's Roboto), from o-assets/.
POST /o?p=PATH          {text, base}: saves the file if its sha256 is still `base` (else 409), commits only that
                        file and pushes. Only Alejo's tailnet login (the Tailscale-User-Login header that
                        Tailscale Serve adds) may save.
POST /o?p=PATH&answers=1  any JSON value: a running page (PATH) saves its explicit answers (grades, picks,
                        comments) to answers.json beside it, commits only that file and pushes, and only when they
                        changed. Implicit fields (lib.IMPLICIT_FIELDS) are moved to the page-events log instead.
                        Same login rule.
POST /o?p=PATH&events=1   a JSON object or array of objects: implicit signals (dwell, scroll, views, opens),
                        appended one per line with `ts` and `page` to
                        ~/.local/share/desk-pipeline/page-events/<item>.jsonl. Never touches git. Same login rule.

Serves on 127.0.0.1:8772; Tailscale Serve maps https://agent-server.../o to it.
"""

import hashlib
import html
import json
import mimetypes
import os
import posixpath
import re
import secrets
import subprocess
import sys
import threading
import urllib.parse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml
from markdown_it import MarkdownIt

from lib import BEST, EDITOR_LOGIN, PAGE_EVENTS, UTC, lock, split_implicit

MAX_TEXT = 2 * 1024 * 1024
MAX_ANSWERS = 1024 * 1024
MAX_EVENTS = 256 * 1024
EVENTS_LOCK = threading.Lock()
PAGE_ROOTS = ("systems/desk/generated/", "systems/desk/requested/")
GIT_ENV = {**os.environ, "GIT_COMMITTER_NAME": "Desk /o page (agent server)", "GIT_TERMINAL_PROMPT": "0"}
MD = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
BEST_PREFIXES = ("/Users/alejo/best/", "/home/agent/best/", "~/best/")
OLD_PREFIXES = (("desk", "systems/desk"), ("areas/dotfiles", "systems/dotfiles"))


# ---------- paths and git ----------

def locate(p):
    """(file, clone) for a path relative to ~/best, or None if it is not inside a clone under ~/best."""
    if not p or p.startswith(("/", "~")) or "\\" in p or ".." in Path(p).parts:
        return None
    best = BEST.resolve()
    full = (BEST / p).resolve()
    if best not in full.parents:
        return None
    # The file may exist only on GitHub so far; the caller fast-forwards the clone and looks again.
    repo = next((d for d in [full, *full.parents] if (d / ".git").exists()), None)
    if repo is None or best not in repo.parents:
        return None
    return full, repo


def git(repo, *args, timeout=30):
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=GIT_ENV,
                         timeout=timeout)
    if out.returncode:
        detail = ((out.stderr or out.stdout).strip().splitlines() or [""])[0]
        raise RuntimeError(f"git {args[0]}: {detail[:200]}")
    return out.stdout


def github_url(full, repo):
    """The file's GitHub page, from the clone's origin remote and default branch."""
    try:
        remote = git(repo, "config", "remote.origin.url").strip()
    except RuntimeError:
        return None
    m = re.match(r"(?:https://github\.com/|git@github\.com:)([^/]+/[^/]+?)(?:\.git)?$", remote)
    if not m:
        return None
    try:
        head = git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").strip()
    except RuntimeError:
        head = ""
    branch = head.split("/", 1)[1] if "/" in head else "main"
    inner = full.relative_to(repo).as_posix()
    kind = "tree" if full.is_dir() else "blob"
    return f"https://github.com/{m.group(1)}/{kind}/{branch}/{urllib.parse.quote(inner)}"


def fast_forward(repo):
    """Bring a clean clone up to its upstream. Call with the git lock held. Returns a notice, or None."""
    if git(repo, "status", "--porcelain", "--untracked-files=no").strip():
        return "The server's copy has uncommitted changes, so it wasn't updated from GitHub."
    git(repo, "fetch", "-q", timeout=20)
    if int(git(repo, "rev-list", "--count", "HEAD..@{u}").strip() or 0):
        git(repo, "merge", "--ff-only", "-q", "@{u}")
    return None


def refresh(repo):
    try:
        with lock("git", wait=6):
            return fast_forward(repo)
    except TimeoutError:
        return "Another job is using the repository; this is the server's copy and may be behind GitHub."
    except (RuntimeError, subprocess.TimeoutExpired, ValueError) as e:
        return f"Couldn't update from GitHub, so this is the server's copy ({e})."


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(full, repo, rel, text, base):
    """Write, commit and push one file. Returns (status, body)."""
    with lock("git", wait=60):
        notice = None
        try:
            notice = fast_forward(repo)
        except (RuntimeError, subprocess.TimeoutExpired, ValueError) as e:
            notice = f"Couldn't check GitHub for a newer version first ({e})."
        current = full.read_bytes()
        if digest(current) != base:
            return 409, {"error": "The file changed since you loaded it.", "hash": digest(current)}
        data = text.encode("utf-8")
        if data == current:
            return 200, {"hash": base, "committed": False, "pushed": True, "notice": "No changes to save."}
        tmp = full.with_name(f".{full.name}.o-save")
        tmp.write_bytes(data)
        os.chmod(tmp, full.stat().st_mode & 0o777)
        tmp.replace(full)
        return 200, {"hash": digest(full.read_bytes()), **commit_push(full, repo, f"Edit {rel} from /o"),
                     "notice": notice}


def commit_push(full, repo, message):
    """Commit only `full` and push. Call with the git lock held. Returns the result fields for the page."""
    inner = full.relative_to(repo).as_posix()
    git(repo, "add", "--", inner)
    git(repo, "commit", "-q", "-m", message, "--", inner)
    error = None
    for _ in range(2):
        try:
            git(repo, "pull", "--rebase", "--autostash", "-q", timeout=60)
            git(repo, "push", "-q", timeout=60)
            error = None
            break
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            error = str(e)
            subprocess.run(["git", "-C", str(repo), "rebase", "--abort"], capture_output=True)
    commit = git(repo, "rev-parse", "--short", "HEAD").strip()
    return {"committed": True, "commit": commit, "pushed": error is None, "error": error}


def runnable(rel):
    """Whether /o runs this file as a page: an .html file inside an item folder under systems/desk/generated/ or
    systems/desk/requested/ (systems/desk/<generated|requested>/YYYY-MM/<item>/...), so its answers.json belongs to one item."""
    return rel.endswith(".html") and rel.startswith(PAGE_ROOTS) and rel.count("/") >= 5


SCRIPT_TAG = re.compile(r"<script\b(?![^>]*\bsrc\s*=)([^>]*)>", re.I)
NONCE_ATTR = re.compile(r"\s+nonce\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)


def run_page(text, nonce):
    """The page with the response's nonce on each of its inline <script> tags. External scripts (src=) get no
    nonce, so the CSP blocks them; so do inline event handlers (onclick=...): pages use addEventListener."""
    def tag(m):
        attrs = NONCE_ATTR.sub("", m.group(1))
        return f'<script nonce="{nonce}"{attrs}>'
    return SCRIPT_TAG.sub(tag, text)


def item_slug(rel):
    """The item folder's name for a runnable page (systems/desk/<generated|requested>/YYYY-MM/<item>/...)."""
    return rel.split("/")[4]


def append_events(rel, events):
    """Append each event (a dict) as one JSON line, with the server's `ts` and the page's path, to the item's
    page-events log. Outside git: no lock on the clone, no commit. Returns how many were written."""
    ts = datetime.now(UTC).isoformat(timespec="milliseconds")
    lines = "".join(json.dumps({**e, "ts": ts, "page": rel}, ensure_ascii=False) + "\n" for e in events)
    with EVENTS_LOCK:
        PAGE_EVENTS.mkdir(parents=True, exist_ok=True)
        with open(PAGE_EVENTS / f"{item_slug(rel)}.jsonl", "a", encoding="utf-8") as f:
            f.write(lines)
    return len(events)


def save_answers(page_full, repo, rel, value):
    """Write the explicit part of `value` as answers.json beside the page, commit only that file and push, if it
    changed; its implicit fields go to the page-events log. Returns (status, body)."""
    answers = page_full.with_name("answers.json")
    value, implicit = split_implicit(value)
    if implicit:
        append_events(rel, [{"type": "answers-implicit", "signals": implicit}])
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if answers.is_file() and answers.read_bytes() == data:
        # Nothing he decided changed (only time on page, say): no pull, no commit.
        return 200, {"hash": digest(data), "committed": False, "pushed": True, "notice": "No changes to save."}
    with lock("git", wait=60):
        notice = None
        try:
            notice = fast_forward(repo)
        except (RuntimeError, subprocess.TimeoutExpired, ValueError) as e:
            notice = f"Couldn't check GitHub for a newer version first ({e})."
        if answers.is_file() and answers.read_bytes() == data:
            return 200, {"hash": digest(data), "committed": False, "pushed": True, "notice": "No changes to save."}
        tmp = answers.with_name(".answers.json.o-save")
        tmp.write_bytes(data)
        tmp.replace(answers)
        out = commit_push(answers, repo, f"Save answers from {rel} on /o")
        return 200, {"hash": digest(data), **out, "notice": notice}


# ---------- rendering ----------

def link_target(href, rel_dir, raw=False):
    """Relative links (and absolute ones into ~/best) become /o links; everything else is kept."""
    if not href or href.startswith("#") or SCHEME.match(href) or href.startswith("//"):
        return href
    path, _, frag = href.partition("#")
    path = urllib.parse.unquote(path.split("?", 1)[0])
    for prefix in BEST_PREFIXES:
        if path.startswith(prefix):
            path = path[len(prefix):]
            break
    else:
        if path.startswith("/"):
            return href
        path = posixpath.normpath(posixpath.join(rel_dir, path))
    if path.startswith("..") or path in (".", ""):
        return href
    out = "/o?p=" + urllib.parse.quote(path, safe="/") + ("&raw=1" if raw else "")
    return out + ("#" + frag if frag else "")


def slug(text, emitted):
    """A GitHub-style heading id, unique among `emitted`."""
    s = re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-") or "section"
    candidate, n = s, 0
    while candidate in emitted:
        n += 1
        candidate = f"{s}-{n}"
    emitted.add(candidate)
    return candidate


def front_value(value):
    """(one line of text or None, a preformatted block or None) for a front matter value."""
    if isinstance(value, dict):
        return None, yaml.safe_dump(value, allow_unicode=True, sort_keys=False, default_flow_style=False).rstrip()
    if isinstance(value, list):
        if any(isinstance(v, (dict, list)) for v in value):
            return None, yaml.safe_dump(value, allow_unicode=True, sort_keys=False, default_flow_style=False).rstrip()
        return ", ".join(front_value(v)[0] for v in value), None
    if isinstance(value, bool):
        return ("true" if value else "false"), None
    if value is None:
        return "", None
    # Block strings (`|`, `>`) read as one line of prose.
    return " ".join(line.strip() for line in str(value).splitlines() if line.strip()), None


def front_matter(yaml_text):
    """Front matter collapsed to one line: a closed <details> whose summary shows one or two short values
    (title and date first) and how many keys are left, opening to a table of the top-level keys. YAML whose
    top level isn't a map opens to its text as code."""
    def collapsed(summary, body):
        return (f'<details class="front-matter"><summary><span class="arr">\u25b6</span>{summary}</summary>'
                f'<div class="body">{body}</div></details>\n')
    try:
        data = yaml.safe_load(yaml_text)
    except yaml.YAMLError:
        data = None
    if not isinstance(data, dict):
        return collapsed("<span>Front matter</span>", f"<pre><code>{html.escape(yaml_text.rstrip())}</code></pre>")
    if not data:
        return ""
    rows, short = [], []
    for key, value in data.items():
        text, pre = front_value(value)
        cell = f"<pre>{html.escape(pre)}</pre>" if pre is not None else html.escape(text)
        rows.append(f"<tr><th>{html.escape(str(key))}</th><td>{cell}</td></tr>")
        if not isinstance(value, (dict, list)) and text and len(text) <= 60:
            short.append((str(key), text))
    preferred = [kv for name in ("title", "date") for kv in short if kv[0] == name]
    shown = (preferred + [kv for kv in short if kv not in preferred])[:2]
    summary = "".join(f"<span>{html.escape(text)}</span>" for _, text in shown) or "<span>Front matter</span>"
    if shown and len(data) > len(shown):
        summary += f'<span class="k">\u00b7 {len(data) - len(shown)} more</span>'
    return collapsed(summary, f'<table class="dense">{"".join(rows)}</table>')


def code_label(lang):
    """The footer's name for a code block's language, as Umi's preview names it (UmiMarkdown.swift, CodeLanguage.label)."""
    if lang in ("sh", "shell", "bash", "fish", "zsh", "warp-runnable-command"):
        return "Shell"
    return {"": "Code", "text": "Code", "mermaid": "Mermaid", "go": "Go", "golang": "Go", "c++": "C++", "cpp": "C++",
            "c#": "C#", "csharp": "C#", "cs": "C#", "java": "Java", "groovy": "Java", "javascript": "JavaScript",
            "jsx": "JavaScript", "js": "JavaScript", "python": "Python", "py": "Python", "ruby": "Ruby on Rails",
            "rust": "Rust", "sql": "SQL", "yaml": "YAML", "json": "JSON", "php": "PHP", "toml": "TOML", "swift": "Swift",
            "kotlin": "Kotlin", "powershell": "PowerShell"}.get(lang, lang)


def code_block(content, info):
    """A bordered code block with a footer naming the language (the page's script adds Copy), as Umi's."""
    lang = info.split()[0].lower() if info and info.strip() else ""
    cls = f' class="language-{html.escape(lang)}"' if lang else ""
    return (f'<div class="umi-code" data-lang="{html.escape(lang)}"><pre><code{cls}>{html.escape(content)}</code></pre>'
            f'<div class="umi-code-footer" data-label="{html.escape(code_label(lang))}"></div></div>\n')


MD.renderer.rules["fence"] = lambda tokens, idx, options, env: code_block(tokens[idx].content, tokens[idx].info)
MD.renderer.rules["code_block"] = lambda tokens, idx, options, env: code_block(tokens[idx].content, "")
MD.renderer.rules["table_open"] = lambda tokens, idx, options, env: '<div class="umi-table"><table>\n'
MD.renderer.rules["table_close"] = lambda tokens, idx, options, env: '</table></div>\n'


def markdown(text, rel_dir):
    front = ""
    m = re.match(r"---\n(.*?\n)---\n", text, re.S)
    if m:
        front = front_matter(m.group(1))
        text = text[m.end():]
    tokens = MD.parse(text)
    used = set()
    for i, tok in enumerate(tokens):
        if tok.type == "heading_open" and i + 1 < len(tokens):
            plain = "".join(c.content for c in tokens[i + 1].children or [] if c.type in ("text", "code_inline"))
            tok.attrSet("id", slug(plain, used))
        for child in tok.children or []:
            if child.type == "link_open":
                child.attrSet("href", link_target(child.attrGet("href"), rel_dir))
            elif child.type == "image":
                child.attrSet("src", link_target(child.attrGet("src"), rel_dir, raw=True))
    body = MD.renderer.render(tokens, MD.options, {})
    body = re.sub(r"<li>(\s*<p>)?\[([ xX])\] ",
                  lambda m: f'<li class="task">{m.group(1) or ""}<input type="checkbox" disabled'
                            f'{"" if m.group(2) == " " else " checked"}> ', body)
    return front + body


def listing(full, rel):
    entries = sorted((e for e in full.iterdir() if e.name != ".git"), key=lambda e: (not e.is_dir(), e.name.lower()))
    items = []
    for e in entries:
        name = e.name + ("/" if e.is_dir() else "")
        href = "/o?p=" + urllib.parse.quote(f"{rel}/{e.name}", safe="/")
        items.append(f'<li>{icon_for(e)}<a href="{html.escape(href)}">{html.escape(name)}</a></li>')
    body = f'<ul class="dir">{"".join(items) or "<li>(empty)</li>"}</ul>'
    readme = full / "README.md"
    if readme.is_file():
        body += '<hr>' + markdown(readme.read_text(errors="replace"), rel)
    return body


# File-type icons as Umi's header and chips draw them: Material Icon Theme's SVGs (MIT), from Umi's
# app/macos/Assets.xcassets/FileIcons and UmiFileIcons.swift's mapping, for the types the desk holds.
ICONS = {
    "markdown": '<svg viewBox="0 0 32 32"><path fill="#42a5f5" d="m14 10-4 3.5L6 10H4v12h4v-6l2 2 2-2v6h4V10zm12 6v-6h-4v6h-4l6 8 6-8z"/></svg>',
    "python": '<svg viewBox="0 0 24 24"><path fill="#0288d1" d="M9.86 2A2.86 2.86 0 0 0 7 4.86v1.68h4.29c.39 0 .71.57.71.96H4.86A2.86 2.86 0 0 0 2 10.36v3.781a2.86 2.86 0 0 0 2.86 2.86h1.18v-2.68a2.85 2.85 0 0 1 2.85-2.86h5.25c1.58 0 2.86-1.271 2.86-2.851V4.86A2.86 2.86 0 0 0 14.14 2zm-.72 1.61c.4 0 .72.12.72.71s-.32.891-.72.891c-.39 0-.71-.3-.71-.89s.32-.711.71-.711"/><path fill="#fdd835" d="M17.959 7v2.68a2.85 2.85 0 0 1-2.85 2.859H9.86A2.85 2.85 0 0 0 7 15.389v3.75a2.86 2.86 0 0 0 2.86 2.86h4.28A2.86 2.86 0 0 0 17 19.14v-1.68h-4.291c-.39 0-.709-.57-.709-.96h7.14A2.86 2.86 0 0 0 22 13.64V9.86A2.86 2.86 0 0 0 19.14 7zM8.32 11.513l-.004.004.038-.004zm6.54 7.276c.39 0 .71.3.71.89a.71.71 0 0 1-.71.71c-.4 0-.72-.12-.72-.71s.32-.89.72-.89"/></svg>',
    "json": '<svg viewBox="0 -960 960 960"><path fill="#f9a825" d="M560-160v-80h120q17 0 28.5-11.5T720-280v-80q0-38 22-69t58-44v-14q-36-13-58-44t-22-69v-80q0-17-11.5-28.5T680-720H560v-80h120q50 0 85 35t35 85v80q0 17 11.5 28.5T840-560h40v160h-40q-17 0-28.5 11.5T800-360v80q0 50-35 85t-85 35zm-280 0q-50 0-85-35t-35-85v-80q0-17-11.5-28.5T120-400H80v-160h40q17 0 28.5-11.5T160-600v-80q0-50 35-85t85-35h120v80H280q-17 0-28.5 11.5T240-680v80q0 38-22 69t-58 44v14q36 13 58 44t22 69v80q0 17 11.5 28.5T280-240h120v80z"/></svg>',
    "yaml": '<svg viewBox="0 0 24 24"><path fill="#ff5252" d="M13 9h5.5L13 3.5zM6 2h8l6 6v12c0 1.1-.9 2-2 2H6c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2m12 16v-2H9v2zm-4-4v-2H6v2z"/></svg>',
    "console": '<svg viewBox="0 0 16 16"><path fill="#ff7043" d="M2 2a1 1 0 0 0-1 1v10c0 .554.446 1 1 1h12c.554 0 1-.446 1-1V3a1 1 0 0 0-1-1zm0 3h12v8H2zm1 2 2 2-2 2 1 1 3-3-3-3zm5 3.5V12h5v-1.5z"/></svg>',
    "document": '<svg viewBox="0 0 24 24"><path fill="#42a5f5" d="M8 16h8v2H8zm0-4h8v2H8zm6-10H6c-1.1 0-2 .9-2 2v16c0 1.1.89 2 1.99 2H18c1.1 0 2-.9 2-2V8zm4 18H6V4h7v5h5z"/></svg>',
    # Umi's file tree shows a folder with SF Symbols' "folder", in the secondary text color.
    "folder": '<svg viewBox="0 0 16 16"><path fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round" d="M1.8 4.2c0-.6.5-1.1 1.1-1.1h3.3l1.4 1.5h5.5c.6 0 1.1.5 1.1 1.1v6.2c0 .6-.5 1.1-1.1 1.1H2.9c-.6 0-1.1-.5-1.1-1.1z"/></svg>',
}
EXT_ICONS = {"md": "markdown", "markdown": "markdown", "mdx": "markdown", "py": "python", "json": "json",
             "jsonl": "json", "yml": "yaml", "yaml": "yaml", "sh": "console", "zsh": "console", "bash": "console"}
# Umi's header buttons are SF Symbols; this draws "arrow.triangle.branch", Umi's GitHub button.
GITHUB_ICON = ('<svg viewBox="0 0 16 16"><g fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">'
               '<circle cx="4.5" cy="3.5" r="1.6"/><circle cx="4.5" cy="12.5" r="1.6"/><circle cx="11.5" cy="5" r="1.6"/>'
               '<path d="M4.5 5.1v5.8M11.5 6.6c0 3-7 2.2-7 4.3"/></g></svg>')


def icon_for(full):
    if full.is_dir():
        return ICONS["folder"]
    return ICONS[EXT_ICONS.get(full.suffix.lower().lstrip("."), "document")]


def title(rel):
    """"folder / name" as Umi's header shows a file: the parent folder muted (a link to it), the name in the main color."""
    parent, _, name = rel.rpartition("/")
    out = ""
    if parent:
        href = "/o?p=" + urllib.parse.quote(parent, safe="/")
        out = (f'<a class="dir" href="{html.escape(href)}" title="{html.escape(parent)}">'
               f'{html.escape(parent.rsplit("/", 1)[-1])} / </a>')
    return out + f'<span class="nm"><i id="dirty" hidden></i><b>{html.escape(name)}</b></span>'


def as_text(data):
    if len(data) > MAX_TEXT or b"\0" in data[:8192]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


# ---------- page ----------

# The page looks like a Umi Markdown pane (Alejo, 2026-11-07: "mimic to the greatest extent possible the umi
# design"). Its values are copied from Umi (github.com/alejoacelas/umi), and Umi's
# app/macos/Sources/Features/Umi/UmiMarkdownStyle.swift points back here; change both together:
# - the bar: UmiPaneHeader.swift (30 pt row, "folder / name", the Preview / Source switch) with UmiTheme.swift's
#   ink (text at 92/60/42% on dark, 86/64/50% on light; the switch's selected fill 8.5% / 7%);
# - the rendered Markdown: UmiMarkdownStyle.css(), with `body` there as `#view` here;
# - the notice line: UmiDocumentView's banner (UmiEditor.swift); the save toast: UmiToast.swift ("File saved.");
# - the source view: UmiCodeEditor.swift (the terminal's font at 13, a 94-point gutter of line numbers, the
#   current line's at 90% and the others at 60%, no soft wrap).
# Umi's own, left out here: the drag grip, close, Open in Browser and the pane menu (the browser has its own),
# syntax highlighting, Mermaid diagrams and find.
# Inside Umi (window.umiHosted, set by Umi before this page's scripts run; the page then marks <html data-umi="1">)
# the bar is hidden: Umi's header
# shows the path and drives Preview / Source through window.umiPage.setMode, and the page posts its state to
# Umi's `umi` message handler (SPEC E-12 in the umi repository).

FONTS = "\n".join(
    f"@font-face {{ font-family: 'Umi Roboto'; font-style: {style}; font-weight: 100 900; "
    f"src: url('/o?asset=umi-roboto-{subset}-wght-{style}.woff2') format('woff2'); unicode-range: {ranges}; }}"
    for subset, ranges in (
        ("latin", "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,"
                  "U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD"),
        ("latin-ext", "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,"
                      "U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF"))
    for style in ("normal", "italic"))
ASSETS = Path(__file__).resolve().parent / "o-assets"

CSS = """
:root { color-scheme: dark;
  /* Umi's chrome (UmiTheme): white ink on the dark background. */
  --ink: 255,255,255; --c-pri: rgba(var(--ink),0.92); --c-sec: rgba(var(--ink),0.60); --c-ter: rgba(var(--ink),0.42);
  --sel: rgba(var(--ink),0.085); --hover: rgba(var(--ink),0.06);
  /* Umi's Markdown preview (UmiMarkdownStyle.Palette.dark). */
  --md: 255,255,255; --fg: rgba(var(--md),0.9); --fg-sub: rgba(var(--md),0.6); --fg-hint: rgba(var(--md),0.4);
  --surface-3: rgba(var(--md),0.15); --neutral-4: rgba(var(--md),0.2); --outline: rgba(var(--md),0.1);
  --bg: #000000; --accent: #19aad8; --red: #ff8272; --check: #ffffff; --green: #b4fa72; --green-edge: #90c85b;
  --mono: "SF Mono", Menlo, monospace; --code: Hack, "SF Mono", Menlo, monospace;
  --ui: 'Umi Roboto', Roboto, -apple-system, BlinkMacSystemFont, sans-serif;
  --sys: -apple-system, BlinkMacSystemFont, "SF Pro Text", system-ui, sans-serif; }
@media (prefers-color-scheme: light) {
  :root { color-scheme: light;
    --ink: 0,0,0; --c-pri: rgba(var(--ink),0.86); --c-sec: rgba(var(--ink),0.64); --c-ter: rgba(var(--ink),0.50);
    --sel: rgba(var(--ink),0.07);
    --md: 17,17,17; --bg: #ffffff; --accent: #00c2ff; --red: #c30771; --check: #111111; --green: #10a778;
    --green-edge: #0d8660; } }
html, body { margin: 0; background: var(--bg); }
body { color: var(--fg); font: 13px/1.5 var(--ui); -webkit-font-smoothing: antialiased; overflow-wrap: anywhere; }

/* The bar: Umi's pane header. */
header.bar { position: sticky; top: 0; z-index: 3; height: 30px; box-sizing: border-box; display: flex; align-items: center;
  gap: 6px; padding: 0 8px 0 12px; background: var(--bg); font: 12px/1 var(--sys); white-space: nowrap; }
header .ico { width: 14px; height: 14px; flex: none; color: var(--c-sec); }
header .ico svg { display: block; width: 100%; height: 100%; }
header .title { display: flex; align-items: center; min-width: 0; }
header .dir { flex: 0 1000 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; color: var(--c-sec);
  text-decoration: none; white-space: pre; }
header .dir:hover { color: var(--c-pri); }
header .nm { flex: 0 1 auto; min-width: 0; display: flex; align-items: center; gap: 4px; }
header .nm b { font-weight: 500; color: var(--c-pri); overflow: hidden; text-overflow: ellipsis; }
#dirty { display: block; flex: none; width: 8px; height: 8px; border-radius: 4px; background: var(--c-sec); }
#dirty[hidden] { display: none; }
header .sp { flex: 1; min-width: 8px; }
header .tools { flex: none; display: flex; align-items: center; gap: 4px; }
.seg { display: flex; gap: 1px; }
.seg button, #save { font: 11px/1 var(--sys); height: 20px; padding: 0 7px; border: 0; border-radius: 5px; background: none;
  cursor: pointer; }
.seg button { color: var(--c-ter); }
.seg button[aria-pressed=true] { background: var(--sel); color: var(--c-pri); }
#save { color: var(--accent); } #save:hover { background: var(--hover); } #save:disabled { opacity: 0.4; cursor: default; }
header .btn { width: 16px; height: 16px; display: flex; align-items: center; justify-content: center; color: var(--c-ter); }
header .btn:hover { color: var(--c-sec); }
header .btn svg { width: 12px; height: 12px; }
/* Inside Umi: Umi's header replaces the bar; Save floats at the top right of the source. */
html[data-umi] header.bar { display: none; }
html[data-umi] #save { position: fixed; top: 8px; right: 16px; z-index: 5; background: var(--bg);
  box-shadow: 0 0 0 1px var(--outline); }

/* The notice line: Umi's banner over a document. The save toast: Umi's "File saved." */
#msg { display: flex; align-items: center; gap: 12px; padding: 6px 14px; background: var(--hover); color: var(--c-sec);
  font: 11px/1.4 var(--sys); }
#msg:empty { display: none; }
#msg button { font: inherit; color: var(--accent); background: none; border: 0; padding: 0; cursor: pointer; }
#toast { position: fixed; top: 16px; left: 50%; transform: translateX(-50%); z-index: 10; display: flex; align-items: center;
  gap: 8px; padding: 8px 12px; border-radius: 4px; background: var(--green); border: 1px solid var(--green-edge);
  color: var(--bg); font: 13px/1.2 var(--sys); max-width: calc(100vw - 32px); box-sizing: border-box; }
#toast[hidden] { display: none; }
#toast svg { width: 12px; height: 12px; }

body[data-mode=source] #view, body[data-mode=preview] #source { display: none; }

/* The source: Umi's code editor, within a text area's limits. */
body[data-mode=source] { height: 100vh; display: flex; flex-direction: column; overflow: hidden; }
body[data-mode=source] main { flex: 1; min-height: 0; display: flex; }
#source { flex: 1; min-width: 0; display: flex; }
#gutter { width: 94px; flex: none; box-sizing: border-box; overflow: hidden; padding: 8px 0 40px; text-align: center;
  font: 13px/20px var(--code); color: var(--fg-sub); user-select: none; -webkit-user-select: none; }
#gutter div.cur { color: var(--fg); }
#editor { flex: 1; min-width: 0; margin: 0; padding: 8px 8px 40px 0; border: 0; outline: none; resize: none;
  background: transparent; color: var(--fg); font: 13px/20px var(--code); white-space: pre; overflow: auto; tab-size: 4; }

/* The rendered Markdown: UmiMarkdownStyle.css(), `body` there being #view here. */
#view { padding: 16px 20px 60px; }
#view h1, #view h2, #view h3, #view h4, #view h5, #view h6 { color: var(--fg); font-weight: 600; line-height: 1.5; margin: 0.9em 0 0.3em; }
#view h1 { font-size: 2.25em; } #view h2 { font-size: 1.8em; } #view h3 { font-size: 1.5em; } #view h4 { font-size: 1em; }
#view h5 { font-size: 0.83em; font-weight: 400; } #view h6 { font-size: 0.67em; font-weight: 400; }
#view > :first-child, #view > details.front-matter + * { margin-top: 0; }
#view p, #view ul, #view ol, #view blockquote, #view .umi-table { margin: 0 0 1em; }
a { color: var(--accent); text-decoration: none; } a:hover { text-decoration: underline; }
#view code { font: 13px/1.5 var(--mono); }
#view :not(pre) > code { color: var(--red); background: var(--surface-3); padding: 0.05em 0.3em; border-radius: 3px; }
#view blockquote { margin-left: 0; padding: 0 0 0 14px; border-left: 3px solid var(--surface-3); color: var(--fg-sub); }
#view hr { border: none; height: 3px; background: var(--surface-3); margin: 1em 0; }
#view ul, #view ol { padding-left: 20px; } #view li > p { margin: 0.1em 0; }
#view li.task { list-style: none; margin-left: -20px; }
#view li.task input[type=checkbox] { -webkit-appearance: none; appearance: none; width: 14px; height: 14px; margin: 0 8px 0 0;
  vertical-align: -2px; border: 2px solid var(--check); border-radius: 3px; box-sizing: border-box; position: relative; opacity: 1; }
#view li.task input[type=checkbox]:checked { background: var(--accent); border-color: var(--accent); }
#view li.task input[type=checkbox]:checked::after { content: ""; position: absolute; left: 3px; top: 0px; width: 4px; height: 7px;
  border: solid #fff; border-width: 0 2px 2px 0; transform: rotate(45deg); }
#view .umi-table { overflow-x: auto; }
#view .umi-table table { border-collapse: collapse; }
#view .umi-table th, #view .umi-table td { padding: 12px; border-bottom: 1px solid var(--neutral-4); color: var(--fg-sub);
  white-space: nowrap; text-align: left; }
#view .umi-table th { color: var(--fg); font-weight: 600; }
#view .umi-table tr:last-child td { border-bottom: none; }
#view img { max-width: 100%; }
#view .umi-code { border: 1px solid var(--surface-3); border-radius: 8px; background: var(--bg); margin: 8px 16px 1em 4px; position: relative; }
#view .umi-code pre { margin: 0; padding: 16px 8px 0 16px; overflow-x: auto; background: none; }
#view .umi-code pre code { color: var(--fg); background: none; padding: 0; tab-size: 4; }
#view .umi-code-footer { height: 42px; display: flex; align-items: center; gap: 4px; padding: 0 8px 0 16px; font: 12px var(--ui); }
#view .umi-code-footer::before { content: attr(data-label); color: var(--fg-sub); font-weight: 300; }
#view .umi-code-footer .umi-copy { margin-left: auto; }
#view .umi-code-footer button { font: 12px var(--ui); color: var(--fg-sub); background: none; border: none; border-radius: 4px;
  height: 24px; padding: 0 8px; cursor: pointer; }
#view .umi-code-footer button:hover { background: var(--surface-3); color: var(--fg); }
#view .umi-code-footer button.umi-copy::before { content: "Copy"; }
#view .umi-code-footer button.umi-copy.umi-done::before { content: "Copied"; }
#view details.front-matter { margin: 0 0 14px; font-size: 12px; color: var(--fg-sub); }
#view details.front-matter summary { cursor: pointer; list-style: none; display: flex; gap: 10px; align-items: baseline; }
#view details.front-matter summary::-webkit-details-marker { display: none; }
#view details.front-matter summary .arr { color: var(--fg-hint); font-size: 10px; width: 8px; display: inline-block; transition: transform .1s; }
#view details.front-matter[open] summary .arr { transform: rotate(90deg); }
#view details.front-matter summary .k { color: var(--fg-hint); }
#view details.front-matter .body { margin: 6px 0 0 18px; }
#view details.front-matter table.dense { border-collapse: collapse; font-size: 12px; line-height: 1.45; margin: 0; }
#view details.front-matter table.dense th, #view details.front-matter table.dense td { padding: 1px 14px 1px 0; border: none;
  text-align: left; vertical-align: top; font-weight: 400; color: var(--fg-sub); }
#view details.front-matter table.dense th { color: var(--fg-hint); white-space: nowrap; }
#view details.front-matter pre { margin: 0; padding: 0; border: none; background: none; font: 12px/1.45 var(--mono); white-space: pre-wrap; }

/* A folder: its entries as Umi's file tree lists them, then its README. */
#view ul.dir { list-style: none; padding: 0; margin: 0 0 1em; font: 13px/1.5 var(--sys); }
ul.dir li { display: flex; align-items: center; gap: 6px; padding: 2px 0; }
ul.dir li svg { width: 14px; height: 14px; flex: none; color: var(--c-sec); }
ul.dir a { color: var(--fg); } ul.dir a:hover { color: var(--accent); text-decoration: none; }

@media (max-width: 600px) {
  #view { padding: 16px 16px 48px; }
  #gutter { width: 44px; }
  #editor { font-size: 16px; line-height: 24px; } #gutter { font-size: 12px; line-height: 24px; } }
"""

# Every page: tells Umi its state when it is hosted there, and adds Copy to code blocks.
HOST = r"""
const U = JSON.parse(document.getElementById('umi').textContent);
const umiHost = document.documentElement.dataset.umi === '1' && window.webkit && window.webkit.messageHandlers
  && window.webkit.messageHandlers.umi;
function umiTell(mode, dirty) {
  if (!umiHost) return;
  try { umiHost.postMessage({path: U.path, mode: mode, hasModes: U.hasModes, github: U.github, dirty: !!dirty}); } catch (e) {}
}
let toastTimer;
function toast(text) {
  const t = document.getElementById('toast');
  t.querySelector('span').textContent = text; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, 4000);
}
for (const footer of document.querySelectorAll('.umi-code-footer')) {
  const b = document.createElement('button');
  b.type = 'button'; b.className = 'umi-copy'; b.title = 'Copy';
  b.onclick = () => navigator.clipboard.writeText(footer.parentElement.querySelector('code').textContent).then(() => {
    b.classList.add('umi-done'); setTimeout(() => b.classList.remove('umi-done'), 1500); });
  footer.append(b);
}
if (!document.getElementById('doc')) umiTell(document.body.dataset.mode, false);
"""

SCRIPT = r"""
const D = JSON.parse(document.getElementById('doc').textContent);
const KEY = 'o-draft:' + D.path, MODE = 'o-mode:' + D.path;
const ed = document.getElementById('editor'), msg = document.getElementById('msg');
const saveBtn = document.getElementById('save'), gutter = document.getElementById('gutter');
const dot = document.getElementById('dirty');
let base = D.hash, saved = D.text, stale = false, told = null;
const get = (s, k) => { try { return JSON.parse(s.getItem(k)); } catch (e) { return null; } };
const put = (s, k, v) => { try { v === null ? s.removeItem(k) : s.setItem(k, JSON.stringify(v)); } catch (e) {} };

function say(text, actions) {
  msg.textContent = '';
  if (text) { const span = document.createElement('span'); span.textContent = text; msg.append(span); }
  for (const [label, fn] of actions || []) {
    const b = document.createElement('button'); b.textContent = label; b.onclick = fn; msg.append(b);
  }
}
function tell() {
  const now = document.body.dataset.mode + (ed.value !== saved);
  if (now !== told) { told = now; umiTell(document.body.dataset.mode, ed.value !== saved); }
}
function current() {
  const line = ed.value.slice(0, ed.selectionStart).split('\n').length;
  const on = gutter.querySelector('.cur'); if (on) on.classList.remove('cur');
  if (gutter.children[line - 1]) gutter.children[line - 1].classList.add('cur');
}
function lines() {
  const n = ed.value.split('\n').length;
  if (n !== gutter.childElementCount) {
    const frag = document.createDocumentFragment();
    for (let i = 1; i <= n; i++) { const d = document.createElement('div'); d.textContent = i; frag.append(d); }
    gutter.replaceChildren(frag);
  }
  current(); gutter.scrollTop = ed.scrollTop;
}
function mode(m) {
  if (!D.hasPreview) m = 'source';
  if (m === 'preview' && stale && ed.value === saved) { put(sessionStorage, MODE, 'preview'); location.reload(); return; }
  document.body.dataset.mode = m;
  if (D.hasPreview) {
    document.getElementById('m-preview').setAttribute('aria-pressed', m === 'preview');
    document.getElementById('m-source').setAttribute('aria-pressed', m === 'source');
  }
  saveBtn.hidden = m !== 'source';
  put(sessionStorage, MODE, m);
  if (m === 'preview' && ed.value !== saved && !msg.textContent) say('The preview shows the saved version; your edits are in Source.');
  if (m === 'source') { lines(); ed.focus(); }
  tell();
}
function keep() {
  put(localStorage, KEY, ed.value === saved ? null : {text: ed.value, base: base});
  saveBtn.disabled = !D.canSave || ed.value === saved;
  dot.hidden = ed.value === saved;
  tell();
}
async function save() {
  if (!D.canSave || ed.value === saved) return;
  saveBtn.disabled = true; say('Saving…');
  let r, j = {};
  try {
    r = await fetch(location.pathname + location.search, {method: 'POST',
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify({text: ed.value, base: base})});
    j = await r.json().catch(() => ({}));
  } catch (e) { say('Couldn\'t reach the server; your draft is kept in this browser.'); keep(); return; }
  if (r.status === 409) {
    keep();
    say('The file changed since you loaded it. Reload to see the new version; your draft stays.',
        [['Reload', () => { put(sessionStorage, MODE, 'preview'); location.reload(); }]]);
    return;
  }
  if (!r.ok) { keep(); say((j.error || ('Save failed (' + r.status + ')')) + ' Your draft is kept in this browser.'); return; }
  const text = ed.value;
  base = j.hash; saved = text; stale = true; keep();
  say(j.notice && j.committed ? j.notice : '');
  if (!j.committed) toast(j.notice || 'File saved.');
  else if (j.pushed) toast('File saved, committed (' + j.commit + ') and pushed.');
  else say('Saved and committed (' + j.commit + ') on the server, but not pushed: ' + j.error);
}

ed.value = D.text; ed.setSelectionRange(0, 0);
const draft = get(localStorage, KEY);
let start = get(sessionStorage, MODE) || 'preview';
if (draft && draft.text !== D.text) {
  ed.value = draft.text; ed.setSelectionRange(0, 0); start = 'source';
  const discard = ['Discard draft', () => { ed.value = saved; keep(); lines(); say(''); }];
  if (draft.base === D.hash) say('Unsaved draft restored.', [discard]);
  else say('Unsaved draft restored. The file changed since you started it; saving replaces the current version.',
           [['Show current version', () => mode('preview')], discard]);
} else if (draft) { put(localStorage, KEY, null); }
if (!D.canSave) say('Saving needs ' + D.editor + "'s tailnet login; this browser is signed in as " + (D.login || 'nobody') + '.');
ed.addEventListener('input', () => { keep(); lines(); });
ed.addEventListener('scroll', () => { gutter.scrollTop = ed.scrollTop; });
document.addEventListener('selectionchange', () => { if (document.activeElement === ed) current(); });
if (D.hasPreview) {
  document.getElementById('m-preview').onclick = () => mode('preview');
  document.getElementById('m-source').onclick = () => mode('source');
}
saveBtn.onclick = save;
if (umiHost) document.body.append(saveBtn);
document.addEventListener('keydown', e => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') { e.preventDefault(); if (document.body.dataset.mode === 'source') save(); }
});
window.umiPage = {setMode: m => { if (m === 'preview' || m === 'source') mode(m); }};
keep(); mode(start);
"""

CHECK = ('<svg viewBox="0 0 12 12"><path d="M2 6.5 4.8 9.2 10 3" fill="none" stroke="currentColor" stroke-width="1.8" '
         'stroke-linecap="round" stroke-linejoin="round"/></svg>')


def page(rel, icon, body, github, notice, doc, nonce, run=None):
    has_preview = doc is not None and doc["hasPreview"]
    start = "source" if doc is not None and not has_preview else "preview"
    tools = ""
    if doc is not None:
        tools += '<button id="save" hidden title="Save (⌘S)">Save</button>'
        if has_preview:
            tools += ('<span class="seg"><button id="m-preview" aria-pressed="true">Preview</button>'
                      '<button id="m-source" aria-pressed="false">Source</button></span>')
    if run:
        tools += f'<a class="btn" href="{html.escape(run)}" title="Open as a page">Open page</a>'
    if github:
        tools += (f'<a class="btn" href="{html.escape(github)}" rel="noreferrer" title="Open on GitHub" '
                  f'aria-label="GitHub">{GITHUB_ICON}</a>')
    main = f'<div id="view">{body}</div>'
    umi = json.dumps({"path": rel, "github": github, "hasModes": has_preview}).replace("<", "\\u003c")
    script = f'<script type="application/json" id="umi">{umi}</script>'
    code = HOST
    if doc is not None:
        main += ('<div id="source"><div id="gutter" aria-hidden="true"></div><textarea id="editor" wrap="off" '
                 'spellcheck="false" autocapitalize="off" autocomplete="off"></textarea></div>')
        data = json.dumps(doc).replace("<", "\\u003c")
        script += f'<script type="application/json" id="doc">{data}</script>'
        code += SCRIPT
    script += f'<script nonce="{nonce}">{code}</script>'
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(rel.rsplit("/", 1)[-1])}</title><style>{FONTS}{CSS}</style>
<script nonce="{nonce}">if (window.umiHosted === true) document.documentElement.dataset.umi = '1';</script></head>
<body data-mode="{start}"><header class="bar"><span class="ico">{icon}</span><span class="title">{title(rel)}</span>
<span class="sp"></span><span class="tools">{tools}</span></header>
<div id="msg">{html.escape(notice or "")}</div><div id="toast" role="status" hidden>{CHECK}<span></span></div>
<main>{main}</main>{script}</body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, status, body, ctype, csp=None, extra=(), cache="no-store"):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if csp:
            self.send_header("Content-Security-Policy", csp)
        for k, v in extra:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def target(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        p = (q.get("p") or [""])[0].rstrip("/")
        # Compatibility: links sent before the November 2026 move name desk/... and areas/dotfiles/...; keep them opening.
        for old, new in OLD_PREFIXES:
            if p == old or p.startswith(old + "/"):
                p = new + p[len(old):]
                break
        return p, locate(p), q

    def do_GET(self):
        p, found, q = self.target()
        asset = (q.get("asset") or [""])[0]
        if asset:
            # The page's fonts (Umi's Roboto), from o-assets/.
            if not re.fullmatch(r"[a-z0-9-]+\.woff2", asset) or not (ASSETS / asset).is_file():
                return self.send(404, "No such asset.\n", "text/plain; charset=utf-8")
            return self.send(200, (ASSETS / asset).read_bytes(), "font/woff2", cache="public, max-age=604800")
        if found is None:
            return self.send(404, "Not a file in a clone under ~/best on the agent server.\n", "text/plain; charset=utf-8")
        full, repo = found
        if q.get("raw"):
            if not full.is_file():
                return self.send(404, "No such file.\n", "text/plain; charset=utf-8")
            ctype = mimetypes.guess_type(full.name)[0] or "application/octet-stream"
            if not ctype.startswith("image/"):
                ctype = "text/plain; charset=utf-8"
            return self.send(200, full.read_bytes(), ctype, csp="default-src 'none'; style-src 'unsafe-inline'; sandbox")
        notice = refresh(repo)
        if not full.exists():
            return self.send(404, "No such file on the server or on GitHub.\n", "text/plain; charset=utf-8")
        rel = full.relative_to(BEST.resolve()).as_posix()
        if q.get("run"):
            # An item's review or practice page, run as a page. Its inline scripts carry this response's nonce;
            # it may fetch only from this server (its answers, other /o files) and save answers through POST.
            text = as_text(full.read_bytes()) if full.is_file() else None
            if not runnable(rel) or text is None:
                return self.send(404, "Only .html files inside an item folder under systems/desk/generated/ or "
                                      "systems/desk/requested/ run as pages.\n", "text/plain; charset=utf-8")
            nonce = secrets.token_urlsafe(16)
            csp = (f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'self' 'unsafe-inline'; "
                   "img-src 'self' data:; font-src 'self'; connect-src 'self'; form-action 'none'; base-uri 'none'; "
                   "frame-ancestors 'none'")
            return self.send(200, run_page(text, nonce), "text/html; charset=utf-8", csp=csp)
        rel_dir = posixpath.dirname(rel)
        doc = None
        if full.is_dir():
            body = listing(full, rel)
        else:
            data = full.read_bytes()
            text = as_text(data)
            if text is None:
                body = f"<p>{'Too large' if len(data) > MAX_TEXT else 'Not a text file'} ({len(data):,} bytes).</p>"
                if (mimetypes.guess_type(full.name)[0] or "").startswith("image/"):
                    body = f'<img src="/o?p={html.escape(urllib.parse.quote(rel, safe="/"))}&amp;raw=1" alt="">'
            else:
                # As in Umi, Markdown has a preview and a source; other text has only its source.
                rendered = full.suffix.lower() in (".md", ".markdown", ".mdx")
                body = markdown(text, rel_dir) if rendered else ""
                login = self.headers.get("Tailscale-User-Login", "")
                doc = {"path": rel, "hash": digest(data), "text": text, "canSave": login == EDITOR_LOGIN,
                       "login": login, "editor": EDITOR_LOGIN, "hasPreview": rendered}
        nonce = secrets.token_urlsafe(16)
        csp = (f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self' data:; "
               "font-src 'self'; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
        run = f"/o?p={urllib.parse.quote(rel, safe='/')}&run=1" if doc is not None and runnable(rel) else None
        self.send(200, page(rel, icon_for(full), body, github_url(full, repo), notice, doc, nonce, run),
                  "text/html; charset=utf-8", csp=csp)

    def do_POST(self):
        def fail(status, error):
            self.send(status, json.dumps({"error": error}), "application/json")

        if self.headers.get("Tailscale-User-Login", "") != EDITOR_LOGIN:
            return fail(403, "Only Alejo's tailnet login can save.")
        if self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            return fail(403, "Cross-site request refused.")
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return fail(415, "Expected JSON.")
        p, found, q = self.target()
        if found is None or not found[0].is_file():
            return fail(404, "Not a file in a clone under ~/best on the agent server.")
        full, repo = found
        if q.get("events"):
            rel = full.relative_to(BEST.resolve()).as_posix()
            if not runnable(rel):
                return fail(404, "Only pages inside an item folder under systems/desk/generated/ or systems/desk/requested/ log events.")
            length = int(self.headers.get("Content-Length", 0))
            if length > MAX_EVENTS:
                return fail(413, "Events are limited to 256 KB per post.")
            try:
                value = json.loads(self.rfile.read(length))
            except (ValueError, UnicodeDecodeError):
                return fail(400, "Expected a JSON body.")
            events = value if isinstance(value, list) else [value]
            if not events or not all(isinstance(e, dict) for e in events):
                return fail(400, "Expected a JSON object or an array of objects.")
            try:
                n = append_events(rel, events)
            except OSError as e:
                return fail(500, f"Logging failed: {e}")
            return self.send(200, json.dumps({"logged": n, "committed": False}), "application/json")
        if q.get("answers"):
            rel = full.relative_to(BEST.resolve()).as_posix()
            if not runnable(rel):
                return fail(404, "Only pages inside an item folder under systems/desk/generated/ or systems/desk/requested/ save answers.")
            length = int(self.headers.get("Content-Length", 0))
            if length > MAX_ANSWERS:
                return fail(413, "Answers are limited to 1 MB.")
            try:
                value = json.loads(self.rfile.read(length))
            except (ValueError, UnicodeDecodeError):
                return fail(400, "Expected a JSON body.")
            try:
                status, out = save_answers(full, repo, rel, value)
            except TimeoutError:
                return fail(503, "Another job is using the repository; try again in a minute.")
            except (RuntimeError, subprocess.TimeoutExpired, OSError) as e:
                return fail(500, f"Save failed: {e}")
            return self.send(status, json.dumps(out), "application/json")
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
            text, base = body["text"], body["base"]
            assert isinstance(text, str) and isinstance(base, str)
        except Exception:
            return fail(400, "Expected {text, base}.")
        if as_text(full.read_bytes()) is None or len(text.encode()) > MAX_TEXT:
            return fail(400, "Only text files under 2 MB can be edited here.")
        rel = full.relative_to(BEST.resolve()).as_posix()
        try:
            status, out = save(full, repo, rel, text, base)
        except TimeoutError:
            return fail(503, "Another job is using the repository; try again in a minute.")
        except (RuntimeError, subprocess.TimeoutExpired, OSError) as e:
            return fail(500, f"Save failed: {e}")
        self.send(status, json.dumps(out), "application/json")


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8772
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
