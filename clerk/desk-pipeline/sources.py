"""The sources in sources/: one file per way something reaches Alejo's attention.

Each file's frontmatter:

  title     what the page lists it as
  type      ask     posts an item every time it is due (its body has an `## Item` section)
            check   runs on its schedule and posts an item only when it finds something
            stream  raises entries whenever there is something (mail, generated items, frictions)
            ping    reaches him outside the docket (a Telegram check-in)
            rule    a rule about when the docket shows things
  schedule  `daily`; weekdays (`fri` or `mon, thu`); `monthly 1` (day of month);
            `monthly first fri`; `every 2 weeks from 2026-11-20`. Anything else, such as
            `hourly 09:40-22:40`, is shown as written and has no next date.
  time      optional, e.g. 07:30
  runs      where and by what it runs, in words
  why       why it exists, in a line
  next      for an ask: the proposed action on its docket item
  chrome_login  for a source whose run uses a login in Alejo's Chrome: a URL that loads whether or not
            he is signed in and shows which (often the homepage's header), then in brackets what shows
            he is signed in and when the run uses it. Open it before writing it here: an account
            page that 404s shows neither state. The login-check watch (see
            docs/capabilities.md, Chrome logins) opens it the evening before the run is due and raises
            'sign in to <site>' on the docket when it lands on a sign-in page.

The rest of the file says what done means and what to do when Alejo answers.
Docket entries name their source with `source:`; `source_of` works it out from an entry's refs.
"""

import re
from datetime import date, timedelta
from pathlib import Path

DIR = Path(__file__).resolve().parent / "sources"
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "last": -1}


def load_all():
    from lib import read_fm
    out = []
    for f in sorted(DIR.glob("*.md")):
        fm, body = read_fm(f)
        out.append({"slug": f.stem, **{k: v for k, v in fm.items()}, "body": body, "path": f})
    return out


def get(slug):
    return next((s for s in load_all() if s["slug"] == slug), None)


def due(schedule, day):
    """Whether `schedule` fires on `day`. None when the schedule isn't one of the dated forms."""
    s = str(schedule or "").strip().lower()
    if s == "daily":
        return True
    parts = [p.strip() for p in s.split(",")]
    if parts and all(p in DAYS for p in parts):
        return DAYS[day.weekday()] in parts
    m = re.fullmatch(r"monthly (\d{1,2})", s)
    if m:
        return day.day == int(m.group(1))
    m = re.fullmatch(r"monthly (first|second|third|fourth|last) (mon|tue|wed|thu|fri|sat|sun)", s)
    if m:
        if DAYS[day.weekday()] != m.group(2):
            return False
        n = ORD[m.group(1)]
        if n == -1:
            return (day + timedelta(days=7)).month != day.month
        return (day.day - 1) // 7 + 1 == n
    m = re.fullmatch(r"every (\d+) weeks? from (\d{4}-\d{2}-\d{2})", s)
    if m:
        start = date.fromisoformat(m.group(2))
        return day >= start and (day - start).days % (7 * int(m.group(1))) == 0
    return None


def next_due(schedule, today, horizon=400):
    """The first day from `today` on which `schedule` fires, or None."""
    for i in range(horizon):
        d = today + timedelta(days=i)
        r = due(schedule, d)
        if r is None:
            return None
        if r:
            return d
    return None


def source_of(ref, fm=None):
    """The source slug behind one docket ref; `fm` is the item's frontmatter for desk items."""
    fm = fm or {}
    if ref.startswith(("systems/desk/generated/", "systems/desk/requested/")):
        if fm.get("source") or fm.get("recurring"):
            return str(fm.get("source") or fm.get("recurring"))
        return "queued" if ref.startswith("systems/desk/requested/") else "generated"
    kind = ref.split(":", 1)[0] if ":" in ref else ""
    return {"mail": "mail", "errand": "errands", "watch": "watches", "friction": "frictions"}.get(kind) or (
        "conversations" if ref.startswith("systems/desk/comms/") else "other")
