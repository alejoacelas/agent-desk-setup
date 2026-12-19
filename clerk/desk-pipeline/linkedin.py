"""Refresh the LinkedIn pages of desk people using the agent's Exa broker route."""
import argparse
import calendar
import hashlib
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal, ROUND_CEILING
from functools import lru_cache
from urllib.parse import quote, unquote, urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from lib import BROKER, DATA, DESK, desk_commit, desk_pull, git, lock, read_fm

START = date(2026, 12, 9)
PEOPLE = DESK / "people"
SNAPSHOTS = DESK / "linkedin"
FREE_MAIL = set("gmail googlemail hotmail yahoo outlook live proton protonmail pm icloud me mac aol gmx mail fastmail hey msn duck alumni edu ac".split())
TEXT = {"maxCharacters": 100000}


def plus_months(day, months):
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def cycle_start(today):
    months = (today.year - START.year) * 12 + today.month - START.month
    if today.day < START.day:
        months -= 1
    return plus_months(START, months // 3 * 3)


def normalized(value):
    text = unicodedata.normalize("NFKD", str(value)).casefold()
    return " ".join(re.findall(r"[^\W_]+", "".join(c for c in text if not unicodedata.combining(c))))


def linkedin_url(value):
    if not isinstance(value, str):
        return ""
    url = urlsplit(value)
    if url.scheme not in {"http", "https"} or not re.fullmatch(r"(?:[a-z]{2,3}\.)?linkedin\.com", url.hostname or ""):
        return ""
    match = re.fullmatch(r"/in/([^/]+)/?", url.path)
    if not match:
        return ""
    slug = unquote(match[1]).casefold()
    if not slug or any(not (c.isalnum() or c in "-_" or unicodedata.category(c) in {"So", "Mn"}) for c in slug):
        return ""
    return "https://www.linkedin.com/in/" + quote(slug, safe="-_")


def names_for(name):
    names = {normalized(name), normalized(re.sub(r"\s*\([^()]*\)", "", name))}
    nickname = re.match(r"^\S+ \(([^()]+)\) (.+)$", name)
    if nickname:
        names.add(normalized(" ".join(nickname.groups())))
    return {name for name in names if len(name.split()) >= 2}


PROFILE = re.compile(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/in/[\w%-]+", re.I)
EMAIL = re.compile(r"[\w.+%-]+@[\w.-]+\.[a-z]{2,}", re.I)


@lru_cache(maxsize=1)
def signed_urls():
    """Index a directly paired name/profile or email/profile in desk correspondence."""
    by_email, by_slug = defaultdict(set), defaultdict(set)
    people = {p.stem: names_for(read_fm(p)[0].get("name") or "") for p in PEOPLE.glob("*.md")}
    for file in (DESK / "comms").glob("*/*.md"):
        text = file.read_text()
        if "linkedin.com/in/" not in text.lower():
            continue
        fm, body = read_fm(file)
        slugs = [s for s in fm.get("people", []) or [] if s in people]
        body = body.replace("\\", "")
        for line in body.splitlines():
            urls = {linkedin_url(url) for url in PROFILE.findall(line)}
            if len(urls) != 1:
                continue
            url = next(iter(urls))
            # A contact row containing just this person's name, email and profile.
            row = re.fullmatch(r"([^,@:<>]{3,80}),\s*(" + EMAIL.pattern +
                               r"),\s*<?" + PROFILE.pattern + r"/?>?\s*", line.strip(), re.I)
            if row:
                by_email[(normalized(row[1]), row[2].casefold())].add(url)
            for label, linked in re.findall(r"\[([^]\n]{3,100})\]\((" + PROFILE.pattern + r")/?\)", line, re.I):
                for slug in slugs:
                    if normalized(label) in people[slug]:
                        by_slug[slug].add(linkedin_url(linked))
        # An owned document can list many other people; use only the owner's explicitly
        # labelled online-presence section and require the LinkedIn handle to match their name.
        owner = fm.get("shared_by")
        if owner in slugs and str(fm.get("source", "")).startswith("gdoc-shared"):
            section = re.search(r"^#{2,4} [* ]*Online presence[* ]*\n(.*?)(?=^#|\Z)", body, re.I | re.M | re.S)
            if section:
                urls = {linkedin_url(u) for u in PROFILE.findall(section[1])}
                if len(urls) == 1:
                    url = next(iter(urls))
                    handle = normalized(urlsplit(url).path.split("/")[-1]).replace(" ", "")
                    if any(n.replace(" ", "") == handle for n in people[owner]):
                        by_slug[owner].add(url)
        if not str(fm.get("source", "")).startswith("gmail "):
            continue
        for match in re.finditer(r"^## (.+?) · [^\n]+\n(.*?)(?=^## |\Z)", body, re.M | re.S):
            sender = normalized(match[1])
            # Only explicit signatures from the named sender, before any quoted/forwarded mail.
            message = re.split(r"(?im)^\s*(?:>|-{2,}\s*Forwarded|On .{0,200} wrote:)", match[2])[0]
            lines = message.splitlines()
            for i, line in enumerate(lines):
                if normalized(line.strip("* ")) != sender:
                    continue
                nearby = "\n".join(lines[max(i - 4, 0):i + 5])
                urls = {linkedin_url(url) for url in PROFILE.findall(nearby)}
                if len(urls) == 1:
                    for slug in slugs:
                        if sender in people[slug]:
                            by_slug[slug].update(urls)
    return by_email, by_slug


def correspondence_url(slug, person):
    by_email, by_slug = signed_urls()
    urls = set(by_slug[slug])
    for name in names_for(person["name"]):
        for email in person.get("emails") or []:
            urls.update(by_email[(name, str(email).casefold())])
    return next(iter(urls)) if len(urls) == 1 else ""


def own_contact_matches(result, person):
    # Ignore recommendations, activity and testimonials: their authors' contacts are other people's.
    sections = re.split(r"^## (.+?)\s*$", result.get("text") or "", flags=re.M)
    own = "\n".join(body for heading, body in zip(sections[1::2], sections[2::2])
                    if heading.strip().casefold() in {"about", "contact", "contact info"})
    emails = {s.casefold() for s in EMAIL.findall(own)}
    recorded_emails = {str(s).casefold() for s in person.get("emails") or []}
    if emails & recorded_emails:
        return True
    handles = set()
    if person.get("github"):
        handles.add("github.com/" + str(person["github"]).rstrip("/").split("/")[-1].casefold())
    site = person.get("website")
    if site and urlsplit(site).hostname:
        handles.add(site_key(site))
    if person.get("calendly"):
        path = urlsplit(person["calendly"]).path.strip("/").split("/")[0]
        handles.add("calendly.com/" + path.casefold())
    for url in re.findall(r"https?://[^()\s<>\]]+", own):
        page = site_key(url)
        domain = page.partition("/")[0]
        if any(email.endswith("@" + domain) for email in recorded_emails) and not FREE_MAIL.intersection(domain.split(".")):
            return True
        if any(page == h or page.startswith(h + "/") for h in handles):
            return True
    return False


def site_key(url):
    parsed = urlsplit(url)
    return (parsed.hostname or "").removeprefix("www.").lower() + parsed.path.rstrip("/").casefold()


def role_names_employer(role, company):
    if len(company) < 3:
        return False
    # Match the actual company from the candidate's career history against an explicit
    # relationship in the desk person's own role, excluding passing mentions in notes.
    patterns = (r"(?:ex|worked at|working at|contracting for|contractor with|advisor at|previously|"
                r"director of|founder of|employed by|engineer at|consultant at|coaching at) " +
                re.escape(company), re.escape(company) + r" (?:contractor|intern|employee|business consultant)")
    return any(re.search(r"\b" + pattern + r"\b", role) for pattern in patterns)


def org_hints(person):
    org = str(person.get("org") or "")
    names = company_names(org)
    for prior in person.get("linkedin_org_hints") or []:
        names.update(company_names(prior))
    return names - {
        "independent", "founder", "self employed", "consultant", "unknown", "freelance", "none"}


def company_names(value):
    names = set()
    for part in re.split(r"\s*[();/]\s*", str(value or "").replace("&", " and ")):
        name = normalized(part).removeprefix("the ")
        name = re.sub(r" (?:ltd|limited|inc|incorporated|llc|gmbh)$", "", name)
        if len(name) >= 3:
            names.add(name)
    return names


def email_orgs(person):
    # Use a work domain to check the public company name locally. Never send addresses to Exa.
    domains = set()
    for email in person.get("emails") or []:
        host = str(email).rpartition("@")[2].lower().split(".")
        if len(host) >= 2 and not FREE_MAIL.intersection(host):
            label = host[-3] if len(host) >= 3 and host[-2] in {"co", "org", "com"} else host[-2]
            if len(label) >= 4:
                domains.add(normalized(label).replace(" ", ""))
                # Some organizations use their full name as the domain, e.g. example.institute.
                domains.add(normalized(".".join(host[-2:])).replace(" ", ""))
    return domains


def corroborates(result, person):
    names = names_for(person["name"])
    orgs, domains = org_hints(person), email_orgs(person)
    for entity in result.get("entities") or []:
        props = entity.get("properties") or {}
        if entity.get("type") != "person" or normalized(props.get("name", "")) not in names:
            continue
        if own_contact_matches(result, person):
            return True
        for job in props.get("workHistory") or []:
            companies = company_names((job.get("company") or {}).get("name"))
            for company in companies:
                if (company in orgs or company.replace(" ", "") in domains
                        or role_names_employer(normalized(person.get("role") or ""), company)):
                    return True
    return False


def choose(results, person, url):
    matches = {}
    for result in results:
        candidate = linkedin_url(result.get("url"))
        if not candidate or not str(result.get("text") or "").strip():
            continue
        if (url and candidate == url) or (not url and corroborates(result, person)):
            matches[candidate] = result
    return next(iter(matches.items())) if len(matches) == 1 else None


def lookup(db, today, person, url, initial_run=False):
    # Reserve before sending. A timeout, unknown price or killed process keeps the full
    # reservation. Do not use lib.http: it automatically retries billable requests.
    cycle = cycle_start(today)
    if cycle == START:
        # Alejo raised the first run only. All later checks share the $5 cycle
        # ceiling, including $0.10 reserved for a separate [name] lookup.
        limit = 19_900_000 if initial_run else 4_900_000
    else:
        limit = 5_000_000
    reserved = 20_000 if not url else 5_000
    total, = db.execute("SELECT coalesce(sum(micros),0) FROM spend WHERE cycle=?", (cycle.isoformat(),)).fetchone()
    if total + reserved > limit:
        raise RuntimeError(f"budget for cycle starting {cycle} reached")
    with db:
        row = db.execute("INSERT INTO spend(cycle,micros) VALUES(?,?)", (cycle.isoformat(), reserved)).lastrowid
    if url:
        path, body = "contents", {"urls": [url], "text": TEXT}
    else:
        # Only a public name and the clean organization name go in the query.
        org = person.get("org") or next(iter(person.get("linkedin_org_hints") or []), "")
        organization = re.split(r"[(/;]", str(org))[0].strip()
        path, body = "search", {"query": f'{person["name"]} {organization}'.strip(), "category": "people",
                                "type": "auto", "numResults": 5, "contents": {"text": TEXT}}
    request = Request(f"{BROKER}/exa/{path}", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urlopen(request, timeout=75) as response:
        data = json.load(response, parse_float=Decimal)
    actual = (data.get("costDollars") or {}).get("total")
    if actual is not None:
        cost = int((Decimal(actual) * 1_000_000).to_integral_value(rounding=ROUND_CEILING))
        if cost < 0:
            raise ValueError("invalid Exa cost")
        with db:
            db.execute("UPDATE spend SET micros=? WHERE rowid=?", (cost, row))
        if cost > reserved:
            raise RuntimeError("Exa price exceeded the call reservation; check prices before continuing")
    if not isinstance(data.get("results"), list):
        raise RuntimeError("Exa response has no results array")
    for status in data.get("statuses") or []:
        if status.get("status") == "error" and str(status.get("error") or "").lower().find("not_found") < 0:
            raise RuntimeError(f"Exa contents error: {status.get('error')}")
    return data["results"]


def write_atomic(path, text):
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text(text)
    tmp.replace(path)


def identity_key(person, url):
    evidence = [person["name"], url, sorted(org_hints(person)), sorted(email_orgs(person))]
    if not url:
        evidence += [person.get(k) for k in ("role", "github", "website", "calendly", "emails")]
    return hashlib.sha256(json.dumps(evidence).encode()).hexdigest()


def sync_person(db, file, today, changed, initial_run=False):
    person, _ = read_fm(file)
    name = person.get("name")
    if not isinstance(name, str):
        raise ValueError(f"{file.name} has no readable name")
    known = linkedin_url(person.get("linkedin")) or correspondence_url(file.stem, person)
    snapshot = SNAPSHOTS / file.name
    previous = read_fm(snapshot)[0] if snapshot.exists() else {}
    url = known or (linkedin_url(previous.get("linkedin")) if previous.get("name") == name else "")
    fingerprint = identity_key(person, url)
    row = db.execute("SELECT checked,fingerprint,result FROM checks WHERE slug=?", (file.stem,)).fetchone()
    link = f"[LinkedIn profile](../linkedin/{file.name})"
    # A previously interrupted run may already have saved the profile but not its backlink.
    if snapshot.exists() and previous.get("linkedin") == url and link not in file.read_text():
        with db:
            db.execute("INSERT OR IGNORE INTO pending VALUES(?)", (file.stem,))
        write_atomic(file, file.read_text().rstrip("\n") + "\n\n" + link + "\n")
        changed.add(file)
    unchanged = row and (row[1] == fingerprint or (
        row[2] == "saved" and url and previous.get("name") == name
        and linkedin_url(previous.get("linkedin")) == url))
    if unchanged and plus_months(date.fromisoformat(row[0]), 3) > today:
        if row[2] != "saved" or snapshot.exists():
            return "current " + row[2]
    evidence = any(person.get(k) for k in ("org", "linkedin_org_hints", "role", "github", "website", "emails", "calendly"))
    if not url and ("@" in name or not names_for(name) or not evidence):
        return "insufficient identity"
    results = lookup(db, today, person, url, initial_run)
    match = choose(results, person, url)
    if match:
        accepted, result = match
        # A direct URL already filed by Alejo is an identity. Preserve his frontmatter and notes.
        updated, _ = read_fm(file)
        if updated != person:
            return "changed during lookup"
        metadata = {"name": name, "linkedin": accepted, "synced": today.isoformat(), "source": "exa"}
        if result.get("publishedDate"):
            metadata["exa_page_date"] = result["publishedDate"]
        header = "\n".join(f"{key}: {json.dumps(value, ensure_ascii=False)}" for key, value in metadata.items())
        with db:
            db.execute("INSERT OR IGNORE INTO pending VALUES(?)", (file.stem,))
        write_atomic(snapshot, f"---\n{header}\n---\n\n{result['text'].strip()}\n")
        changed.add(snapshot)
        original = file.read_text()
        if link not in original:
            write_atomic(file, original.rstrip("\n") + "\n\n" + link + "\n")
            changed.add(file)
        fingerprint = identity_key(person, accepted)
    outcome = "saved" if match else "unconfirmed"
    with db:
        db.execute("INSERT OR REPLACE INTO checks VALUES(?,?,?,?)", (file.stem, today.isoformat(), fingerprint, outcome))
    return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--person", help="process just this desk slug")
    parser.add_argument("--initial-run", action="store_true", help="use the one-time first full run budget")
    args = parser.parse_args()
    if args.initial_run and args.person:
        parser.error("--initial-run requires a full run")
    today = datetime.now(ZoneInfo("Europe/London")).date()
    with lock("linkedin"), sqlite3.connect(DATA / "linkedin.sqlite") as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS spend(cycle TEXT NOT NULL,micros INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS initial_complete(day TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS pending(slug TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS checks(slug TEXT PRIMARY KEY,checked TEXT,fingerprint TEXT,result TEXT);
        """)
        if args.initial_run and (cycle_start(today) != START or db.execute("SELECT 1 FROM initial_complete").fetchone()):
            parser.error("the initial run has closed")
        desk_pull()
        files = sorted(PEOPLE.glob("*.md"))
        if args.person:
            files = [p for p in files if p.stem == args.person]
            if not files:
                parser.error("unknown desk person")
        SNAPSHOTS.mkdir(exist_ok=True)
        counts = Counter()
        changed = set()
        try:
            for file in files:
                counts[sync_person(db, file, today, changed, args.initial_run)] += 1
        finally:
            pending = list(db.execute("SELECT slug FROM pending"))
            for (slug,) in pending:
                changed.update(p for p in (PEOPLE / (slug + ".md"), SNAPSHOTS / (slug + ".md")) if p.exists())
            if changed:
                desk_commit("Refresh desk LinkedIn profiles", sorted(changed))
                # desk_pull may already have committed leftovers from an interrupted run.
                # desk_commit then has nothing to stage and returns without pushing.
                with lock("git"):
                    if git("rev-list", "--count", "@{u}..HEAD").strip() != "0":
                        git("push")
                with db:
                    db.execute("DELETE FROM pending")
            total, = db.execute("SELECT coalesce(sum(micros),0) FROM spend WHERE cycle=?",
                                (cycle_start(today).isoformat(),)).fetchone()
            print(json.dumps({"people": counts, "cycle_spend_or_reserved_usd": total / 1_000_000}), flush=True)
        if args.initial_run:
            with db:
                db.execute("INSERT INTO initial_complete VALUES(?)", (today.isoformat(),))


if __name__ == "__main__":
    main()
