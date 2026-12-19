#!/usr/bin/env python3
"""docs/capabilities.md is the one list of what agents can do, so a brief may only name a tool or route that has a
row there, and nothing the repository gives agents may lack one (friction stale-status-prose: `mac-run` was built
and documented, but the briefs that decide who does the work never pointed at it).

uv run -q --with pyyaml python tests/test_capabilities.py (reads files only).

A brief "names a tool" when a code span starts with a command: one this repository installs for agents, or any word
followed by a flag (`gog -a ...`). Ordinary shell commands are in SHELL. It "names a route" with
`127.0.0.1:8790/<route>` or "route `<name>`", and a connector with "the <Name> connector".
"""
import json
import re
import sys
from pathlib import Path

CLERK = Path(__file__).resolve().parent.parent.parent
REPO = CLERK.parent  # the systems repository: clerk, server and bb-plugin sit side by side
DIRECTORY = CLERK / "docs/capabilities.md"

BRIEFS = [*sorted((CLERK / "desk-pipeline/jobs").glob("*.md")), *sorted((CLERK / "desk-pipeline/sources").glob("*.md")),
          CLERK / "mail/agent-brief.md", CLERK / "mail/RULES.md", *sorted((CLERK / "mail/jobs").glob("*.md")),
          REPO / "server/server/agent-claude.md", REPO / "server/server/deputy-claude.md"]

# Ordinary commands a brief may show in an example without their being a capability.
SHELL = set("""git date cat ls cd curl python3 python uv sh bash ln cp mv mkdir rm grep sed tail head systemctl journalctl ssh
sudo flock timeout claude echo test command op-agent apt-get trash node npm pgrep reset""".split())  # `reset --hard` is git
# Capitalised words before "connector" that aren't a connector's name.
NOT_CONNECTORS = {"The", "A", "Google", "Claude", "Use", "Which"}


def directory():
    text = DIRECTORY.read_text()
    names, connectors = set(), set()
    for line in text.splitlines():
        if not line.startswith("| ") or set(line) <= set("|- "):
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]]
        names |= {n.split()[0] for n in re.findall(r"`([^`]+)`", cells[0])}
        if cells[0] == "claude.ai connectors":
            connectors = {c.strip().split(" (")[0] for c in cells[1].split(", on ")[0].split(",")}
    return text, names, connectors


def repo_tools():
    """What this repository installs for agents to run: clerk's tools, bb-plugin's `mac-run`, the broker's commands."""
    tools = {f.name for f in (CLERK / "tools").iterdir() if f.is_file() and f.stat().st_mode & 0o111 and f.name != "install"}
    tools |= {f.name for f in (REPO / "bb-plugin/bin").iterdir() if f.is_file() and f.stat().st_mode & 0o111}
    broker = (REPO / "server/server/agent-broker/broker.py").read_text()
    tools |= set(re.findall(r'"(\w+)":', re.search(r"^BIN = \{(.*?)\}", broker, re.M | re.S).group(1))) | {"svc"}
    return tools


SPAN = re.compile(r"`([^`\n]+)`")
PREFIX = re.compile(r"^(?:[A-Z_]+=\S+\s+)*(?:~/work/clerk/tools/|~/\.local/bin/|~/work/clerk/desk-pipeline/)?")


def named(text, tools):
    """({commands}, {routes}, {connectors}, {mcp servers}) a brief names."""
    commands = set()
    spans = SPAN.findall(text) + [line.strip() for block in re.findall(r"```[^\n]*\n(.*?)```", text, re.S) for line in block.splitlines()]
    for span in spans:
        words = PREFIX.sub("", span.strip()).split()
        if not words or not re.fullmatch(r"[a-z][a-z0-9_.-]*", words[0]):
            continue
        if words[0] in tools or re.search(r"\s--?[A-Za-z]", span):
            commands.add(words[0])
    routes = set(re.findall(r"127\.0\.0\.1:8790/([a-z][a-z0-9-]*)", text))
    routes |= set(re.findall(r"route `([a-z0-9-]+)`", text)) | set(re.findall(r"`([a-z0-9-]+)` route", text))
    connectors = set()
    for group in re.findall(r"((?:[A-Z][\w.]*(?: Flow)?(?:, | and | or )?)+) connectors?\b", text):
        connectors |= {n.strip() for n in re.split(r", | and | or ", group) if n.strip()}
    connectors |= set(re.findall(r"mcp__claude_ai_([A-Za-z]+?)__", text))
    servers = {s for s in re.findall(r"mcp__([a-z-]+)__", text) if s != "claude_ai"}
    return commands - SHELL, routes, connectors - NOT_CONNECTORS, servers


def test_briefs_name_only_what_the_directory_lists():
    text, names, connectors = directory()
    tools = repo_tools()
    missing = []
    for brief in BRIEFS:
        commands, routes, conns, servers = named(brief.read_text(), tools)
        for kind, found, listed in (("command", commands, names), ("route", routes, names), ("connector", conns, connectors)):
            missing += [f"{brief.relative_to(REPO)} names the {kind} `{x}`" for x in sorted(found - listed)]
        missing += [f"{brief.relative_to(REPO)} names the tools `mcp__{s}__*`" for s in sorted(servers) if f"mcp__{s}__" not in text]
    assert not missing, ("\n  " + "\n  ".join(missing) + "\ndocs/capabilities.md doesn't list them. Add a row (what it is, how to "
                         "use it, how to check it works now), or, for an ordinary shell command, add it to SHELL in this test.")


def test_the_directory_lists_what_the_repository_gives_agents():
    _, names, _ = directory()
    routes = set(json.loads((REPO / "server/server/agent-broker/routes.json").read_text()))
    lacking = sorted((repo_tools() | routes) - names)
    assert not lacking, f"docs/capabilities.md has no row for: {', '.join(lacking)}"


def test_every_row_says_how_to_use_and_check_it():
    """Four cells a row: name, what it is, how to use it, how to check it works now."""
    for line in DIRECTORY.read_text().splitlines():
        if line.startswith("| ") and not set(line) <= set("|- "):
            assert len(re.split(r"(?<!\\)\|", line)[1:-1]) == 4, line[:80]


def test_nothing_restates_the_directory():
    """The facts that used to be copied into each brief, and went stale there, live only in the directory."""
    files = BRIEFS + [CLERK / "AGENTS.md", CLERK / "tools/AGENTS.md", CLERK / "mail/AGENTS.md", REPO / "server/docs/setup.md"]
    for f in files:
        text = f.read_text()
        assert "00000000-0000-0000-0000-000000000000" not in text, f"{f.name} restates which Chrome is the main Mac's; link the Chrome row instead"
        assert "agent-services.md" not in text, f"{f.name} links the old agent-services.md; link docs/capabilities.md"
    for brief in ("desk-pipeline/jobs/docket.md", "desk-pipeline/jobs/reply.md", "desk-pipeline/jobs/generate.md",
                  "mail/agent-brief.md", "mail/jobs/errands.md"):
        assert "docs/capabilities.md" in (CLERK / brief).read_text(), f"{brief} doesn't link the directory"
    assert "capabilities.md" in (REPO / "server/server/agent-claude.md").read_text()


def test_the_directory_states_no_status():
    """It says how each thing works and how to check it, never whether it is set up today."""
    text = DIRECTORY.read_text().lower()
    for phrase in ("not set up", "live since", "waits on alejo", "set up yet", "receiving every day"):
        assert phrase not in text, f"docs/capabilities.md states a status in prose ({phrase!r}); give the check instead"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
