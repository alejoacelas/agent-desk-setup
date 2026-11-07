"""Render tests/*.json into tests/summaries.md, one Friday summary per week."""

import json
import pathlib
from datetime import date, timedelta

TESTS = pathlib.Path(__file__).parent / "tests"


def link(item, text):
    # The link title shows the email's own text when hovering.
    title = " ".join(item.get("excerpt", "").split()).replace('"', "'")
    return f'[{text}]({item["url"]} "{title}")'


def week(data):
    end = date.fromisoformat(data["week_end"])
    start = end - timedelta(days=7)
    out = [
        f"## Friday {end:%-d %B}",
        "",
        f"Mail from Friday {start:%-d %b} 12:00 to Friday {end:%-d %b} 12:00 "
        "that was archived without reaching your inbox.",
        "",
    ]
    by_label = {}
    for item in data["summary"]:
        by_label.setdefault(item["label"], []).append(item)
    for label in sorted(by_label):
        out += [f"### {label}", ""]
        for item in sorted(by_label[label], key=lambda i: i["date"], reverse=True):
            out.append(f"- {link(item, item['line'])}")
        out.append("")
    if data["deleted"]:
        out += [f"### Deleted ({len(data['deleted'])})", ""]
        for item in data["deleted"]:
            sender = item["from"].split("<")[0].strip() or item["from"]
            out.append(f"- {sender}: {link(item, item['subject'])}")
        out.append("")
    out += ["### Not in this email: what the sorter left in your inbox", ""]
    for item in sorted(data["inbox"], key=lambda i: i["date"], reverse=True):
        out.append(f"- {item['label']}: {link(item, item['line'])} ({item['reason']})")
    for item in sorted(data["calls"], key=lambda i: i.get("call_date", "")):
        out.append(f"- Call {item.get('call_date', '')}: {link(item, item['line'])}")
    if not data["inbox"] and not data["calls"]:
        out.append("- Nothing.")
    out.append("")
    return "\n".join(out)


weeks = sorted(TESTS.glob("*.json"), reverse=True)
body = "\n".join(week(json.loads(p.read_text())) for p in weeks)
(TESTS / "summaries.md").write_text(
    "# Friday summaries, dry run\n\n"
    "Written by agents following RULES.md on past weeks, without changing the "
    "mailbox. Hover a line to see the email's text.\n\n" + body
)
