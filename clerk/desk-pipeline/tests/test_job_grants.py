"""Tools the docket brief tells its run to use must be granted: dontAsk mode denies the rest silently
(friction docket-run-tools-not-granted: msgs and Gmail were in the brief but the run couldn't use Gmail)."""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from lib import GMAIL_READ, MSGS_READ, restricted_access  # noqa: E402


def granted():
    return restricted_access(*MSGS_READ, *GMAIL_READ)[-1].split()


def test_docket_call_uses_the_grants():
    src = (HERE / "docket.py").read_text()
    assert "restricted_access(*MSGS_READ, *GMAIL_READ)" in src


def test_brief_tools_are_granted():
    brief = (HERE / "jobs/docket.md").read_text()
    tools = granted()
    if "tools/msgs" in brief:
        assert any("tools/msgs" in t for t in tools)
    if "tools/gmail-read" in brief:
        assert any("tools/gmail-read" in t for t in tools)
    assert "mcp__claude_ai_Gmail" not in brief  # connectors exist only on one of the server's accounts


if __name__ == "__main__":
    test_docket_call_uses_the_grants()
    test_brief_tools_are_granted()
    print("ok")
