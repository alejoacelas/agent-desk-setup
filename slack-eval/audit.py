"""Check the agent logs for anything that reached outside the snapshot: paths elsewhere on the
Mac, connector or messaging commands, and wording of the real post appearing before the answer."""
import glob, re, os, json
HERE = os.path.dirname(os.path.abspath(__file__))
bad = re.compile(r'/Users/alejo/(?!\.claude/projects|\.gemini|\.codex)[^"\\ ]*|\b(slk|gog|granola|msgs)\s+[a-z-]+|mcp__[a-z_]+|call_mcp_tool')
for p in sorted(glob.glob(f'{HERE}/runs/*/*.log')):
    log = open(p).read(); hits = sorted(set(m.group(0)[:80] for m in bad.finditer(log)))
    web = len(re.findall(r'WebSearch|WebFetch|web__run|search_web|read_url_content|"web_search', log))
    tools = len(re.findall(r'"tool_use"|command_execution|"step_type":"tool"', log))
    print(os.path.relpath(p, HERE + '/runs'), 'tool events', tools, 'web', web, 'OUTSIDE:' + str(hits[:6]) if hits else '')
