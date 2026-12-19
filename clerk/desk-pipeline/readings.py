#!/usr/bin/env python3
"""The AI uplift readings list: the data behind its review page, and the searches that fill it.

The list lives in the desk item `generated/2026-11/2026-11-01-ai-uplift-readings/`:
  readings.json  every reading, one card each on the page (this script writes it)
  answers.json   what Alejo decided on the page: grades and comments (the page saves it; committed to desk)
  ~/.local/share/desk-pipeline/page-events/2026-11-01-ai-uplift-readings.jsonl
                 implicit signals (time on screen and selected, opens, time away reading, cards passed over),
                 appended by the page through /o's events=1, outside git. Older answers.json files may still
                 hold these fields; `taste` reads both.
  page.html      the review page, at /o?p=systems/desk/generated/.../page.html&run=1

  python3 readings.py import-md               add the links in readings.md (batch 1)
  python3 readings.py add URL [--group G] [--note N] [--seed]
                                              add one reading (a tweet URL gets its text from X)
  python3 readings.py snippets [--force]      fetch a short verbatim snippet for every reading without one
  python3 readings.py x-search [--days 7]     ask Grok (xAI, x_search tool) for tweets like the seeds, through
                                              the broker's `xai` route; verified candidates go in as "Found on X"
  python3 readings.py taste                   what the page has learned so far, as text for the weekly run

Add --commit to commit the item's files to desk (jobs only; by hand, the desk job commits them).

Snippets are copied from the source, never written: tweets come from the public fxtwitter API (the same text
x.com shows, no login), pages from their HTML, where Haiku picks the passage and the script checks it is
verbatim. A reading whose source can't be read keeps no snippet and the page says so.
"""

import argparse
import hashlib
import html
import html.parser
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

import lib
from lib import BROKER, DESK, UTC, desk_commit, haiku, http, log

ITEM = DESK / "generated/2026-11/2026-11-01-ai-uplift-readings"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
TWEET = re.compile(r"https?://(?:www\.)?(?:x|twitter)\.com/([A-Za-z0-9_]+)/status/(\d+)")
XAI_MODEL = "grok-4.7"  # docs.x.ai, X Search tool, checked 20 Nov 2026
SNIPPET_MAX = 360


# ---------- the list ----------

def load_list(item=ITEM):
    f = item / "readings.json"
    return json.loads(f.read_text()) if f.is_file() else {"readings": []}


def save_list(data, item=ITEM):
    data["updated"] = datetime.now(UTC).isoformat(timespec="seconds")
    (item / "readings.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")


def reading_id(url):
    m = TWEET.match(url)
    return f"x-{m.group(2)}" if m else "u-" + hashlib.sha1(norm_url(url).encode()).hexdigest()[:10]


def norm_url(url):
    url = url.split("#")[0].rstrip("/")
    m = TWEET.match(url)
    return f"https://x.com/{m.group(1)}/status/{m.group(2)}" if m else url


def kind_of(url):
    if TWEET.match(url):
        return "tweet"
    if re.search(r"arxiv\.org|ssrn\.com|nber\.org|nature\.com|journals\.|\.pdf$", url):
        return "paper"
    if re.match(r"https://github\.com/[^/]+/[^/]+$", url):
        return "repo"
    return "post"


def add(data, url, **fields):
    """Add a reading unless its link is already there. Returns the reading, or None if it was a repeat."""
    url = norm_url(url)
    rid = reading_id(url)
    if any(r["id"] == rid for r in data["readings"]):
        return None
    r = {"id": rid, "url": url, "kind": kind_of(url), "added": date.today().isoformat(), **fields}
    data["readings"].append(r)
    return r


# ---------- batch 1 from readings.md ----------

LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def import_md(data, item=ITEM):
    """Every reading in readings.md: one per bullet (its first link), and each repo named in the topic bullets."""
    group, n = None, 0
    batch = "2026-11-01"
    for line in (item / "readings.md").read_text().splitlines():
        if line.startswith("### "):
            group = line[4:].strip()
            continue
        if line.startswith("## ") and not line.startswith("## Batch"):
            group = None  # Taste, Sources: not readings
            continue
        m = re.match(r"\s*(?:-|\d+\.)\s+(.*)", line)
        if not m or not group:
            continue
        text = m.group(1)
        links = LINK.findall(text)
        if not links:
            continue
        if group.startswith("GitHub topics"):
            topic = links[0][0].strip("*")
            for title, url in links[1:]:
                if add(data, url, title=title, who=url.split("/")[3], group="GitHub", batch=batch,
                       note=f"From the GitHub topic {topic}."):
                    n += 1
            continue
        title, url = links[0]
        parts = [p.strip() for p in LINK.sub(r"\1", text).split(" · ")]
        who = parts[1] if len(parts) > 2 else ""
        when = parts[2] if len(parts) > 3 else ""
        note = parts[-1] if len(parts) > 1 else ""
        if add(data, url, title=title.strip("*"), who=who, date=when, group=group, batch=batch, note=note):
            n += 1
    return n


# ---------- fetching sources ----------

def get(url, timeout=25, accept="text/html,application/xhtml+xml"):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        ctype = r.headers.get("Content-Type", "")
        return r.read(3_000_000), ctype


def tweet(url):
    """The tweet as x.com shows it, from the public fxtwitter API (no login). None if it doesn't exist."""
    m = TWEET.match(url)
    try:
        raw, _ = get(f"https://api.fxtwitter.com/{m.group(1)}/status/{m.group(2)}", accept="application/json")
    except (urllib.error.URLError, TimeoutError):
        return None
    d = json.loads(raw).get("tweet")
    if not d:
        return None
    text = re.sub(r"\s*https://(?:t\.co|x\.com/i/article)/\S+$", "", d.get("text") or "").strip()
    quote = (d.get("quote") or {})
    art = d.get("article") or {}
    article_text = "\n".join(b.get("text", "") for b in ((art.get("content") or {}).get("blocks") or []))
    created = d.get("created_timestamp")
    return {"handle": d["author"]["screen_name"], "name": d["author"].get("name"), "text": text,
            "date": datetime.fromtimestamp(created, UTC).date().isoformat() if created else None,
            "likes": d.get("likes"), "bookmarks": d.get("bookmarks"),
            "quote": {"handle": quote["author"]["screen_name"], "text": quote.get("text", "")} if quote.get("author") else None,
            "article": {"title": art.get("title"), "preview": art.get("preview_text"), "text": article_text} if art else None}


class Text(html.parser.HTMLParser):
    """The readable text of a page (paragraphs, list items, headings), and its meta description."""
    SKIP = {"script", "style", "nav", "footer", "header", "noscript", "svg", "form", "aside"}
    BLOCK = {"p", "li", "h1", "h2", "h3", "blockquote", "td", "pre"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip, self.blocks, self.cur, self.meta, self.title = 0, [], None, {}, ""
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and a.get("content"):
            self.meta[(a.get("name") or a.get("property") or "").lower()] = a["content"]
        if tag in self.SKIP:
            self.skip += 1
        if tag in self.BLOCK and not self.skip:
            self.cur = []
        self.in_title = tag == "title"

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag in self.BLOCK and self.cur is not None:
            t = re.sub(r"\s+", " ", "".join(self.cur)).strip()
            if len(t) > 40:
                self.blocks.append(t)
            self.cur = None
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.cur is not None and not self.skip:
            self.cur.append(data)


def page_text(url):
    raw, ctype = get(url)
    if "pdf" in ctype or raw[:5] == b"%PDF-":
        return None, {}  # no PDF reader on the server; the page links the source instead
    p = Text()
    p.feed(raw.decode("utf-8", "replace"))
    return "\n".join(p.blocks), p.meta


def squash(s):
    return re.sub(r"\s+", " ", html.unescape(s or "")).strip().lower()


def pick_passage(title, text):
    """A verbatim passage of `text` that says what the piece finds or argues, chosen by Haiku and checked."""
    text = text[:12000]
    out = haiku(f"Title: {title}\n\nText:\n{text}\n\nCopy, word for word, the one passage of one to three consecutive "
                f"sentences (at most {SNIPPET_MAX} characters) from the text above that best tells a busy reader what "
                "this piece finds, shows or argues. Prefer concrete claims and numbers over introductions. Output only "
                "the passage, with no quotation marks.", max_tokens=200).strip().strip('"“”')
    return out if out and squash(out) in squash(text) else None


def snippet_for(r):
    """(snippet, where it came from) for one reading, or (None, reason)."""
    if r["kind"] == "tweet":
        t = tweet(r["url"])
        if not t:
            return None, "tweet unavailable"
        r.setdefault("who", "@" + t["handle"])
        r.setdefault("date", t["date"])
        r["tweet"] = {k: t[k] for k in ("name", "likes", "bookmarks", "quote") if t.get(k)}
        if t.get("article"):
            r["tweet"]["article"] = {k: t["article"][k] for k in ("title", "preview")}
            if not r.get("title"):
                r["title"] = t["article"]["title"]
            if len(t["article"]["text"]) > 400:
                p = pick_passage(t["article"]["title"], t["article"]["text"])
                if p:
                    r["tweet"]["article"]["passage"] = p
        art = r["tweet"].get("article") or {}
        return t["text"] or art.get("passage") or art.get("preview"), "tweet"
    try:
        text, meta = page_text(r["url"])
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        return None, f"source unreadable ({str(e)[:60]})"
    abstract = meta.get("citation_abstract")
    if abstract:
        text = abstract + "\n" + (text or "")
    if text and len(text) > 300:
        p = pick_passage(r.get("title", ""), text)
        if p:
            return p, "source"
    desc = meta.get("og:description") or meta.get("description") or meta.get("twitter:description")
    if desc and len(desc) > 40:
        return html.unescape(desc)[:SNIPPET_MAX * 2], "source description"
    return None, "no readable text (PDF or script-only page)"


def fill_snippets(data, force=False):
    n = 0
    for r in data["readings"]:
        if (r.get("snippet") or r.get("snippet_fixed")) and not force:  # snippet_fixed: set by hand, keep
            continue
        try:
            s, where = snippet_for(r)
        except Exception as e:  # one bad source shouldn't stop the rest
            s, where = None, f"error: {str(e)[:80]}"
        r["snippet"], r["snippet_from"] = s, where
        n += bool(s)
        log(r["id"], where, (s or "")[:60].replace("\n", " "))
    return n


# ---------- what the page learned ----------

def answers(item=ITEM):
    f = item / "answers.json"
    return json.loads(f.read_text()) if f.is_file() else {}


SIGNALS = ("seen_ms", "focus_ms", "read_ms", "opened", "passed", "views")


def signals(item=ITEM, events_dir=None):
    """Per reading, the implicit signals from both sources: totals of the page's `signals` events (deltas since
    its last post) in the page-events log, plus the cumulative counters older pages saved, in answers.json or as
    /o's `answers-implicit` snapshots of them (the largest of those, so a counter isn't counted twice)."""
    num = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0  # noqa: E731
    base, delta = {}, {}

    def keep(into, items, add):
        for rid, x in (items or {}).items():
            if not isinstance(x, dict):
                continue
            d = into.setdefault(rid, {})
            for k in SIGNALS:
                if k in x:
                    d[k] = d.get(k, 0) + num(x[k]) if add else max(d.get(k, 0), num(x[k]))

    keep(base, answers(item).get("items"), add=False)
    for e in lib.page_events(item.name, events_dir):
        if e.get("type") == "signals":
            keep(delta, e.get("items"), add=True)
        elif e.get("type") == "answers-implicit":
            keep(base, (e.get("signals") or {}).get("items"), add=False)
    out = {}
    for rid in set(base) | set(delta):
        b, d = base.get(rid, {}), delta.get(rid, {})
        out[rid] = {k: b.get(k, 0) + d.get(k, 0) for k in SIGNALS}
    return out


def taste(data, item=ITEM, events_dir=None):
    """Plain text for the weekly run: hits, misses, comments, and what he lingered on or skipped past."""
    a = (answers(item).get("items") or {})
    sig = signals(item, events_dir)
    by = {r["id"]: r for r in data["readings"]}
    lines = []

    def label(rid):
        r = by.get(rid, {})
        return f"{r.get('title') or (r.get('snippet') or '')[:80]} ({r.get('who', '')}, {r.get('url', rid)})"

    for grade, head in (("hit", "Interesting"), ("miss", "Not interesting")):
        ids = [i for i, x in a.items() if x.get("grade") == grade]
        lines += [f"{head} ({len(ids)}):"] + [f"- {label(i)}" for i in ids] + [""]
    com = [(i, c) for i, x in a.items() for c in x.get("comments") or []]
    lines += ["Comments:"] + [f"- {label(i)}: {c['text']}" for i, c in com] + [""]
    implicit = sorted(((x["read_ms"] + x["focus_ms"], i) for i, x in sig.items()
                       if not (a.get(i) or {}).get("grade") and (x["opened"] or x["focus_ms"] > 8000)), reverse=True)
    lines += ["Ungraded but opened or lingered on (seconds):"] + [f"- {label(i)}: {int(ms) // 1000}s"
                                                                  for ms, i in implicit[:15]] + [""]
    passed = [i for i, x in sig.items() if not (a.get(i) or {}).get("grade") and x["passed"] and not x["opened"]
              and x["focus_ms"] < 2500]
    lines += [f"Passed over quickly without grading ({len(passed)}):"] + [f"- {label(i)}" for i in passed[:30]]
    return "\n".join(lines)


# ---------- xAI: tweets like the seeds ----------

SEARCH_PROMPT = """Alejo coaches organisations on using AI (an "AI uplift" practice). He bookmarked this post on X:

{seed}

Use X search to find up to {k} other posts from {since} onwards that he would bookmark for the same reason: \
first-hand practice, evidence or sharp argument about how people and organisations get real work done with AI \
agents. Prefer posts with substance (numbers, a method, a write-up, a demo) from people who do the work. Skip \
launches, hype, engagement bait, and the post above itself.

Answer with only a JSON array: [{{"url": "https://x.com/<handle>/status/<id>", "why": "<one line: what it shares \
and why it is like the bookmark>"}}]"""


def xai_search(seed, since, k=5, model=XAI_MODEL):
    seed_text = f"{seed.get('who', '')} ({seed['url']}): {seed.get('snippet') or seed.get('title', '')}"
    body = {"model": model, "input": [{"role": "user", "content": SEARCH_PROMPT.format(seed=seed_text, k=k, since=since)}],
            "tools": [{"type": "x_search", "from_date": since}], "max_turns": 4}
    d = http("xai", "v1/responses", body=body, timeout=300)
    text, cited = "", []
    for o in d.get("output") or []:
        for c in o.get("content") or []:
            text += c.get("text") or ""
            cited += [a.get("url") for a in c.get("annotations") or [] if a.get("url")]
    cited += [c if isinstance(c, str) else c.get("url", "") for c in d.get("citations") or []]
    found = {}
    m = re.search(r"\[.*\]", text, re.S)
    for x in (json.loads(m.group(0)) if m else []):
        if isinstance(x, dict) and TWEET.match(str(x.get("url", ""))):
            found[norm_url(x["url"])] = (x.get("why") or "").strip()
    for u in cited:  # posts Grok cited but left out of its list still count, without a reason
        if u and TWEET.match(u):
            found.setdefault(norm_url(u), "")
    usage = (d.get("usage") or {}).get("server_side_tool_usage_details") or {}
    return found, usage


def xai_route_state():
    try:
        with urllib.request.urlopen(f"{BROKER}/_status", timeout=10) as r:
            return (json.load(r).get("xai") or {}).get("state") or "missing"
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        return f"unknown ({e})"


def run_x_search(data, days, per_seed, seeds=None, item=ITEM):
    since = (date.today() - timedelta(days=days)).isoformat()
    hits = {i for i, x in (answers(item).get("items") or {}).items() if x.get("grade") == "hit"}
    pool = [r for r in data["readings"] if r["kind"] == "tweet" and (r.get("seed") or r["id"] in hits)]
    if seeds:
        pool = [r for r in pool if r["id"] in seeds]
    added = 0
    for s in pool:
        try:
            found, usage = xai_search(s, since, per_seed)
        except RuntimeError as e:
            log("x-search failed:", e)
            if "HTTP 404" in str(e) or "HTTP 503" in str(e):
                sys.exit("The broker has no working `xai` route yet: see docs/capabilities.md (the `xai` route's row).")
            continue
        log(s["id"], f"{len(found)} found", usage)
        for url, why in found.items():
            t = tweet(url)  # only posts that exist go in, with the text x.com shows
            if not t or reading_id(url) == s["id"]:
                continue
            r = add(data, url, who="@" + t["handle"], date=t["date"], group="Found on X", batch=date.today().isoformat(),
                    note=why, found_by={"seed": s["id"], "via": "xai x_search", "on": date.today().isoformat()},
                    snippet=t["text"], snippet_from="tweet",
                    tweet={k: t[k] for k in ("name", "likes", "bookmarks", "quote") if t.get(k)})
            added += bool(r)
    return added


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--item", type=Path, default=ITEM)
    ap.add_argument("--commit", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("import-md")
    a = sub.add_parser("add")
    a.add_argument("url")
    a.add_argument("--group", default="Added")
    a.add_argument("--note", default="")
    a.add_argument("--title")
    a.add_argument("--seed", action="store_true", help="a tweet to search X for more like it")
    s = sub.add_parser("snippets")
    s.add_argument("--force", action="store_true")
    x = sub.add_parser("x-search")
    x.add_argument("--days", type=int, default=7)
    x.add_argument("--per-seed", type=int, default=5)
    x.add_argument("--seed", action="append", help="only these seed ids (x-<tweet id>)")
    sub.add_parser("taste")
    args = ap.parse_args()

    data = load_list(args.item)
    if args.cmd == "taste":
        return print(taste(data, args.item))
    if args.cmd == "import-md":
        msg = f"{import_md(data, args.item)} readings imported from readings.md"
    elif args.cmd == "add":
        r = add(data, args.url, group=args.group, note=args.note, batch=date.today().isoformat(),
                **({"title": args.title} if args.title else {}), **({"seed": True} if args.seed else {}))
        if r:
            fill_snippets({"readings": [r]})
        msg = f"added {r['id']}" if r else "already in the list"
    elif args.cmd == "snippets":
        msg = f"{fill_snippets(data, args.force)} snippets fetched"
    else:
        if xai_route_state() not in ("live", "readable"):
            sys.exit(f"The broker's `xai` route is {xai_route_state()}: Alejo saves the `xai` item in 1Password "
                     "(docs/capabilities.md, Adding a broker route); the broker picks it up within 5 minutes.")
        msg = f"{run_x_search(data, args.days, args.per_seed, set(args.seed or ()), args.item)} tweets found on X"
    save_list(data, args.item)
    print(msg)
    if args.commit:
        desk_commit(f"AI uplift readings: {msg}", [args.item / "readings.json"])


if __name__ == "__main__":
    main()
