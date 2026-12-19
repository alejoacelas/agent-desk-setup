#!/usr/bin/env python3
"""Item names and automated addresses: python3 tests/test_names.py (no network)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import slugify, undated  # noqa: E402
from record import AUTO_FROM  # noqa: E402


def main():
    # A doc title that starts with a date doesn't repeat it after the item's own date.
    assert slugify(undated("2026-08-11 Alejo-Sam traits")) == "alejo-sam-traits"
    assert slugify(undated("08-02-2026 my EA blog snapshot")) == "my-ea-blog-snapshot"
    assert slugify(undated("2026-11-10: sharing prompt")) == "sharing-prompt"
    assert undated("Q3 2026-08-11 plan") == "Q3 2026-08-11 plan"
    assert slugify(undated("2026-08-11") or "untitled") == "untitled"
    assert undated(None) == ""
    # Automated addresses get no people file.
    assert AUTO_FROM.search("unsub+abc123@reply.github.com")
    assert AUTO_FROM.search("reply+abc@reply.github.com")
    assert not AUTO_FROM.search("name@example.org")
    assert not AUTO_FROM.search("unsure@example.org")
    print("ok")


if __name__ == "__main__":
    main()
