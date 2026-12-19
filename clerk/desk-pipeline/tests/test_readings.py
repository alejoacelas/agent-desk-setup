#!/usr/bin/env python3
"""The readings list: python3 tests/test_readings.py (no network: xAI and X are stubbed)."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import readings  # noqa: E402

MD = """# AI uplift readings

## Taste

- (none yet)

## Batch 1 · 1 Nov 2026

### Research

1. [Paper A](https://arxiv.org/abs/1) · Someone · Oct 2026 · Finds a thing.
2. [A post](https://x.com/example/status/42) · [name] · 29 Oct 2026 · Ten people.

### GitHub topics near what you've built

- **[ghostty](https://github.com/topics/ghostty)**, for umi: [o/r](https://github.com/o/r) (a terminal).

## Sources the weekly run would check

- [Not a reading](https://example.com).
"""

RESPONSE = {"output": [{"type": "custom_tool_call"}, {"type": "message", "content": [{"type": "output_text",
            "text": 'Here:\n[{"url": "https://twitter.com/a/status/100", "why": "same kind"}, {"url": "https://x.com/b/status/999", "why": "made up"}]',
            "annotations": [{"type": "url_citation", "url": "https://x.com/c/status/200"}]}]}],
            "usage": {"server_side_tool_usage_details": {"x_search_calls": 2}}}


def main():
    with tempfile.TemporaryDirectory() as d:
        item = Path(d)
        (item / "readings.md").write_text(MD)
        data = {"readings": []}
        assert readings.import_md(data, item) == 3
        ids = [r["id"] for r in data["readings"]]
        assert ids[1] == "x-42" and data["readings"][1]["kind"] == "tweet", data
        assert data["readings"][0]["note"] == "Finds a thing." and data["readings"][0]["group"] == "Research"
        assert data["readings"][2]["url"] == "https://github.com/o/r" and data["readings"][2]["kind"] == "repo"
        assert readings.import_md(data, item) == 0  # never repeats a link

        data["readings"][1]["seed"] = True
        sent = []
        readings.http = lambda route, path, body=None, **kw: sent.append((route, path, body)) or RESPONSE
        real = {"https://x.com/a/status/100": "a", "https://x.com/c/status/200": "c"}  # 999 doesn't exist
        readings.tweet = lambda url: ({"handle": real[url], "name": real[url].upper(), "text": "text " + url, "date": "2026-11-19"}
                                      if url in real else None)
        assert readings.run_x_search(data, 7, 5, item=item) == 2
        route, path, body = sent[0]
        assert route == "xai" and path == "v1/responses" and body["tools"][0]["type"] == "x_search"
        found = {r["id"]: r for r in data["readings"] if r.get("group") == "Found on X"}
        assert set(found) == {"x-100", "x-200"}, found
        assert found["x-100"]["note"] == "same kind" and found["x-100"]["found_by"]["seed"] == "x-42"

        (item / "answers.json").write_text(json.dumps({"items": {"x-100": {"grade": "hit"}, "x-200": {"grade": "miss"},
                                                                  "x-42": {"opened": 1, "read_ms": 60000}}}))
        events = Path(d) / "events"
        t = readings.taste(data, item, events)
        assert "Interesting (1)" in t and "Not interesting (1)" in t and "60s" in t, t

        # Implicit signals now come from the page-events log (outside git); older answers.json counters still
        # count, and /o's snapshots of them don't count twice.
        events.mkdir()
        log = [{"type": "answers-implicit", "signals": {"items": {"x-42": {"opened": 1, "read_ms": 60000}}}},
               {"type": "signals", "items": {"x-42": {"read_ms": 30000}, "u-1": {"passed": 1, "views": 1}}},
               {"type": "signals", "items": {"x-42": {"focus_ms": 9000}, "u-1": {"passed": 1}}}]
        (events / f"{item.name}.jsonl").write_text("".join(json.dumps(e) + "\n" for e in log) + "not json\n")
        sig = readings.signals(item, events)
        assert sig["x-42"]["read_ms"] == 90000 and sig["x-42"]["opened"] == 1 and sig["x-42"]["focus_ms"] == 9000, sig
        assert sig["u-1"]["passed"] == 2, sig
        t = readings.taste(data, item, events)
        assert "99s" in t and "Passed over quickly without grading (1)" in t, t
    print("ok")


if __name__ == "__main__":
    main()
