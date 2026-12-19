"""Pick a stratified sample of recent desk items and record their resource type."""
import json, random, re, pathlib
from common import DESK, OUT
random.seed(6)

def fm(path):
    t = path.read_text(errors="replace")
    if not t.startswith("---\n"): return {}, t
    end = t.find("\n---\n", 4)
    head, body = t[4:end], t[end+5:]
    d = {}
    for line in head.split("\n"):
        m = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if m: d[m.group(1)] = m.group(2).strip().strip('"')
    return d, body

def rtype(folder, f, d):
    s = d.get("source", "")
    if folder == "comms":
        if f.name.endswith("-trans.md"): return None
        if s.startswith("slack"): return "slack"
        if s.startswith("gmail"): return "email"
        if s in ("granola", "phone-recording"): return "call"
        if s.startswith("gdoc-shared"): return "shared-doc"
        return "other"
    if folder == "notes":
        if s == "diary": return "diary"
        return "my-note" if d.get("written_by") in ("alejo", "mixed") else "ai-note"
    return {"sent": "sent", "requested": "request", "generated": "agent-proposal"}[folder]

items = []
for folder in ("comms", "notes", "sent", "requested", "generated"):
    for f in sorted((DESK / folder).glob("2026-1[012]/*")):
        p = f / "README.md" if f.is_dir() else f
        if not p.exists() or p.suffix != ".md": continue
        d, body = fm(p)
        t = rtype(folder, f, d)
        if t: items.append({"path": str(p.relative_to(DESK)), "type": t, "old_projects": d.get("projects", ""),
                            "gist": d.get("gist", ""), "people": d.get("people", ""), "gdoc": d.get("gdoc", "")})
quota = {"slack": 12, "email": 10, "call": 10, "shared-doc": 5, "my-note": 6, "ai-note": 4, "diary": 3,
         "sent": 6, "request": 6, "agent-proposal": 6, "other": 1}
sample = []
for t, n in quota.items():
    pool = [i for i in items if i["type"] == t]
    sample += random.sample(pool, min(n, len(pool)))
json.dump(sample, open(OUT / "sample.json", "w"), indent=1)
from collections import Counter
print(len(items), Counter(i["type"] for i in items)); print(len(sample))
