#!/usr/bin/env python3
"""The docket carries queued items' session and page links: python3 tests/test_docket_links.py (no network)."""

import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import docket  # noqa: E402


def main():
    docket.now_local = lambda: datetime(2026, 11, 10, 8, 0)
    bb = docket.BB_LINK + "thread=thr_abc"
    web = docket.BB_WEB_LINK + "thr_abc"
    link = docket.add_session_link
    assert link({"ref": "a"}, {"bb": bb, "queued": "2026-11-10"}) == {"ref": "a", "bb": bb}
    assert link({"ref": "a"}, {"bb": bb, "bb_web": web}) == {"ref": "a", "bb": bb, "bb_web": web}
    assert link({"ref": "a"}, {"bb": "http://127.0.0.1:38886/evil"}) == {"ref": "a"}
    assert link({"ref": "a"}, {"bb": "javascript:alert(1)", "bb_web": "http://x"}) == {"ref": "a"}
    assert link({"ref": "a"}, {"bb_web": "https://example.getbb.app.evil.example/threads/x"}) == {"ref": "a"}
    # Items queued while Umi was in use carry `umi:` lines; the docket ignores them.
    assert link({"ref": "a"}, {"umi": "umi://open?task=x", "umi_page": "https://x/umi/abc"}) == {"ref": "a"}
    assert link({"ref": "a"}, None) == {"ref": "a"}

    run = docket.CONFIG["open_base"] + "systems/desk/generated/2026-11/x/page.html&run=1"
    assert docket.add_page({"ref": "x", "url": "https://o/x"}, {"page": run}) == {"ref": "x", "url": run, "page": True}
    assert docket.add_page({"ref": "x", "url": "https://o/x"}, {"page": "https://evil.example/p"}) == {"ref": "x", "url": "https://o/x"}
    assert docket.add_page({"ref": "x", "url": "https://o/x"}, None) == {"ref": "x", "url": "https://o/x"}

    entries = [{"n": 1, "line": "Queued · why · do it (do)", "url": "https://o/1", "refs": [{"ref": "a", "bb": bb}]},
               {"n": 2, "line": "Other · why · skip (skip)", "url": None, "refs": [{"ref": "mail:1"}]}]
    text = docket.render("2026-11-10", entries, [])  # the --dry-run text
    assert f"1. Queued · why · do it (do) · https://o/1 · work in BB: {bb}" in text, text
    assert "2. Other · why · skip (skip)" in text and text.count("work in BB") == 1

    html = (Path(docket.HERE) / "docket.html").read_text()
    assert "Work on this in BB" in html and "Umi" not in html and 'case "w"' in html and "<kbd>w</kbd>" in html
    print("ok")


if __name__ == "__main__":
    main()
