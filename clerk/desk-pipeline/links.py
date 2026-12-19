#!/usr/bin/env python3
"""File the pages Alejo read in Chrome into ~/best/systems/desk/links/: links.py [--days N] [--dry-run] [--no-commit].

Two sources, both copied from the Mac by the day timeline's hourly `publish` (launchd job
com.alejoacelas.day-timeline):

1. /srv/agent-share/chrome-history/visits.json: the last 3 days of Chrome history with full URLs
   (~/best/systems/day-timeline/chrome_export.py).
2. The day timeline page (127.0.0.1:8777, 14 days): visits with host and title but no URL. Used
   for pages the first source doesn't have, so the space fills even before (1) arrives.

Each page is classed once (domain rules, then Haiku) as work or other, with a sub-split, and
each day becomes links/<work|other>/YYYY-MM/YYYY-MM-DD.md. The files are rebuilt from the
per-day state in links/ of the data folder, so reruns are idempotent. Spec: docs/desk-pipeline.md#links.
"""

import argparse
import html as html_lib
import json
import re
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

from lib import (DESK, calendar_tz, desk_commit, desk_pull, haiku, load, log, run_job, save, stamp_synced)

EXPORT = Path("/srv/agent-share/chrome-history/visits.json")
TIMELINE = "http://127.0.0.1:8777/"
LINKS = DESK / "links"

GROUPS = {
    "work": [("ai", "AI and agents"), ("research", "Research, EA and policy"), ("tools", "Tools and code"),
             ("docs", "Docs and work apps"), ("people", "People and organisations")],
    "other": [("news", "News"), ("reading", "Reading"), ("media", "Video, music and fun"),
              ("shopping", "Shopping"), ("life", "Life admin, travel and health"), ("reference", "Lookups")],
}
CATEGORIES = {f"{g}/{c}" for g, cs in GROUPS.items() for c, _ in cs}

CONTEXT = ("Alejo works on AI uplift for effective-altruism and AI safety organisations (helping them use AI "
           "and agents well), on operations for EA orgs ([org]), and builds AI "
           "agent tooling for himself (Claude Code, MCP, automations). Work-relevant means it bears on any of "
           "that, or on his career and professional network; a tweet is work when its topic is.")

# Pages that aren't links he read: his own apps, inboxes, logins, searches, feeds.
SKIP_HOSTS = re.compile(
    r"(^|\.)(localhost|127\.0\.0\.1|ts\.net|mail\.google\.com|calendar\.google\.com|meet\.google\.com|"
    r"accounts\.google\.com|myaccount\.google\.com|slack\.com|granola\.ai|1password\.com|"
    r"zoom\.us|whatsapp\.com|web\.telegram\.org|messenger\.com|chatgpt\.com|claude\.ai|file|accounts\.youtube\.com|"
    r"monzo\.com|wise\.com|revolut\.com|paypal\.com|stripe\.com)$"
    r"|^(auth|authenticate|authenticator|login|signin|sso|id|api)\.|^\d+\.\d+\.\d+\.\d+$")
SKIP_SCHEMES = ("chrome:", "chrome-extension:", "about:", "file:", "data:", "blob:", "devtools:")
SKIP_TITLES = re.compile(r"^(home|notifications|search|explore|messages|bookmarks) / x$|^x$|^new tab$|^youtube$|"
                         r" - google search$|^google$|^untitled|^sign in|^log in|^inbox| - gmail$|^https?://\S*[?#]", re.I)
SKIP_PATH = re.compile(r"/(login|signin|sign-in|oauth|auth|callback|logout|checkout|payment)\b", re.I)
SEARCH = re.compile(r"^(google\.[a-z.]+|bing\.com|duckduckgo\.com|kagi\.com)$")
KEEP_QUERY = {"youtube.com": {"v", "t", "list"}, "news.ycombinator.com": {"id"}, "google.com": set()}

RULES = [  # host suffix -> category, so Haiku only sees the ambiguous ones (x.com, YouTube, blogs)
    (("docs.google.com", "drive.google.com", "notion.so", "airtable.com", "asana.com", "figma.com"), "work/docs"),
    (("github.com", "gitlab.com", "stackoverflow.com", "pypi.org", "npmjs.com", "vercel.com", "netlify.com",
      "supabase.com", "docs.python.org", "developer.mozilla.org"), "work/tools"),
    (("anthropic.com", "openai.com", "huggingface.co", "docs.claude.com", "modelcontextprotocol.io"), "work/ai"),
    (("arxiv.org", "lesswrong.com", "alignmentforum.org", "forum.effectivealtruism.org", "80000hours.org",
      "openphilanthropy.org", "givewell.org"), "work/research"),
    (("linkedin.com",), "work/people"),
    (("amazon.co.uk", "amazon.com", "waitrose.com", "ebay.co.uk", "ebay.com"), "other/shopping"),
    (("netflix.com", "spotify.com", "twitch.tv"), "other/media"),
    (("merriam-webster.com", "dictionary.cambridge.org", "wordreference.com", "maps.google.com"), "other/reference"),
    (("bbc.co.uk", "bbc.com", "theguardian.com", "nytimes.com", "ft.com", "eltiempo.com"), "other/news"),
]


def host_of(url):
    return (urllib.parse.urlsplit(url).hostname or "").removeprefix("www.")


def clean_url(url):
    """Drop fragments and query strings (they carry tokens and trackers), except the few that name the page."""
    p = urllib.parse.urlsplit(url)
    host = (p.hostname or "").removeprefix("www.")
    keep = next((v for h, v in KEEP_QUERY.items() if host == h or host.endswith("." + h)), set())
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if k in keep]
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, urllib.parse.urlencode(q), ""))


def skip(url, host, title):
    if not host or url.startswith(SKIP_SCHEMES) or SKIP_HOSTS.search(host) or SEARCH.search(host):
        return True
    return bool(SKIP_TITLES.search(title.strip()) or SKIP_PATH.search(urllib.parse.urlsplit(url).path))


def rule(host):
    for hosts, cat in RULES:
        if any(host == h or host.endswith("." + h) for h in hosts):
            return cat
    return None


# ---------- sources ----------

def from_export(tz, first):
    """{day: [visit]} from the Mac's export, or {} when there is none."""
    if not EXPORT.exists():
        return {}, None
    d = json.loads(EXPORT.read_text())
    out = {}
    for v in d.get("visits", []):
        t = datetime.fromisoformat(v["t"]).astimezone(tz)
        if t.date() < first:
            continue
        url = clean_url(v["url"])
        out.setdefault(t.date().isoformat(), []).append(
            {"key": url, "url": url, "host": host_of(url), "title": html_lib.unescape(v.get("title") or "").strip() or url,
             "time": t.strftime("%H:%M"), "dur": v.get("dur", 0) / 60, "raw": v["url"]})
    return out, d.get("generated")


def from_timeline(first):
    """{day: [visit]} from the day timeline page: no URLs, minutes since local midnight."""
    try:
        html = urllib.request.urlopen(TIMELINE, timeout=60).read().decode()
    except OSError as e:
        log(f"links: day timeline unavailable: {e}")
        return {}
    m = re.search(r"const DATA = (\{.*?\});\s*</script>", html, re.S) or re.search(r"const DATA = (\{.*\});", html)
    if not m:
        log("links: no DATA in the day timeline")
        return {}
    data = json.loads(m.group(1).replace("<\\/", "</"))
    out = {}
    for day in data.get("days", []):
        if date.fromisoformat(day["date"]) < first:
            continue
        for v in day.get("visits", []):
            mins = int(v["m"])
            title = html_lib.unescape(v.get("title") or "").strip()
            out.setdefault(day["date"], []).append(
                {"key": f"{v['host']}|{title}", "url": None, "host": v["host"], "title": title or v["host"],
                 "time": f"{mins // 60:02d}:{mins % 60:02d}", "dur": v.get("dur", 0), "raw": ""})
    return out


# ---------- classing ----------

def classify(pages, cache):
    """Fill cache[key] = 'group/category' for each (key, host, title) not yet in it."""
    todo = []
    for key, host, title in pages:
        if key in cache:
            continue
        cat = rule(host)
        if cat:
            cache[key] = cat
        else:
            todo.append((key, host, title))
    cats = "\n".join(f"- {g}/{c}: {label}" for g, cs in GROUPS.items() for c, label in cs)
    for i in range(0, len(todo), 60):
        batch = todo[i:i + 60]
        lines = "\n".join(f"{n}\t{h}\t{t[:160]}" for n, (_, h, t) in enumerate(batch))
        prompt = (f"{CONTEXT}\n\nClass each web page Alejo opened into exactly one category:\n{cats}\n\n"
                  f"Pages (number, site, title):\n{lines}\n\n"
                  "Answer one line per page, `number category`, nothing else.")
        try:
            answer = haiku(prompt, max_tokens=1500)
        except Exception as e:  # leave them unclassed; the next run retries
            log(f"links: classing failed: {e}")
            return
        for line in answer.splitlines():
            m = re.match(r"\s*(\d+)\s+([a-z]+/[a-z]+)", line)
            if m and int(m.group(1)) < len(batch) and m.group(2) in CATEGORIES:
                cache[batch[int(m.group(1))][0]] = m.group(2)


# ---------- files ----------

def merge(day_state, visits, source):
    """Aggregate visits by page into day_state[source][key]."""
    pages = {}
    for v in visits:
        p = pages.setdefault(v["key"], {"url": v["url"], "host": v["host"], "title": v["title"], "first": v["time"],
                                        "visits": 0, "minutes": 0.0})
        p["visits"] += 1
        p["minutes"] += v["dur"] or 0
        p["first"] = min(p["first"], v["time"])
    day_state[source] = pages


def render(day, pages, group, cache):
    by_cat = {}
    for key, p in pages.items():
        cat = cache.get(key, "")
        if cat.split("/")[0] == group:
            by_cat.setdefault(cat.split("/")[1], []).append(p)
    if not by_cat:
        return None
    d = date.fromisoformat(day)
    out = ["---", f"date: {day}", f"group: {group}", f"pages: {sum(len(v) for v in by_cat.values())}", "---", "",
           f"# {group.capitalize()} links, {d.strftime('%A')} {d.day} {d.strftime('%B %Y')}", ""]
    if any(not p["url"] for ps in by_cat.values() for p in ps):
        out += ["Pages without a link come from the day timeline, which has titles only.", ""]
    for cat, label in GROUPS[group]:
        if cat not in by_cat:
            continue
        out += [f"## {label}", ""]
        for p in sorted(by_cat[cat], key=lambda p: p["first"]):
            title = p["title"].replace("[", "(").replace("]", ")").replace("\n", " ")
            link = f"[{title}]({p['url']})" if p["url"] else title
            extra = [p["host"]]
            if p["visits"] > 1:
                extra.append(f"{p['visits']} visits")
            if p["minutes"] >= 1:
                extra.append(f"{round(p['minutes'])} min")
            out.append(f"- {p['first']} {link} · {', '.join(extra)}")
        out.append("")
    return "\n".join(out)


def day_pages(state):
    """Export pages, plus timeline pages the export doesn't have (matched on host and title)."""
    exp = state.get("export", {})
    seen = {(p["host"], p["title"]) for p in exp.values()}
    pages = dict(exp)
    for key, p in state.get("timeline", {}).items():
        if (p["host"], p["title"]) not in seen:
            pages[key] = p
    return pages


def main(days=3, dry_run=False, commit=True):
    tz = calendar_tz()
    first = datetime.now(tz).date() - timedelta(days=days - 1)
    exported, generated = from_export(tz, first)
    timeline = from_timeline(first)
    if generated:
        log(f"links: Chrome export from {generated}")
    cache = load("links-classes.json")
    written = []
    if not dry_run:
        desk_pull()
    for day in sorted(set(exported) | set(timeline)):
        state = load(f"links/{day}.json")
        for source, visits in (("export", exported.get(day)), ("timeline", timeline.get(day))):
            if visits:
                kept = [v for v in visits if not skip(v["raw"] or f"https://{v['host']}/", v["host"], v["title"])]
                merge(state, kept, source)
        pages = day_pages(state)
        classify([(k, p["host"], p["title"]) for k, p in pages.items()], cache)
        for group in GROUPS:
            text = render(day, pages, group, cache)
            path = LINKS / group / day[:7] / f"{day}.md"
            if dry_run:
                if text:
                    print(text)
                continue
            text = text and stamp_synced(text, path.read_text() if path.exists() else None)
            if text:  # None when the day file already says the same
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
                written.append(path)
        if not dry_run:
            save(f"links/{day}.json", state)
    save("links-classes.json", cache)
    log(f"links: {len(written)} day file(s) updated")
    if written and commit and not dry_run:
        desk_commit(f"Links: Chrome pages read, {len(written)} day file(s) updated", ["links"])
    return written


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=3, help="days back to (re)file; the timeline covers 14")
    ap.add_argument("--dry-run", action="store_true", help="print the day files; write and commit nothing")
    ap.add_argument("--no-commit", action="store_true")
    a = ap.parse_args()
    if a.dry_run:
        main(a.days, dry_run=True)
    else:
        run_job("links", lambda: main(a.days, commit=not a.no_commit))
