"""List desk tags from the `Purpose:` lines in AGENTS.md files under ~/best and write them to desk/tags.json,
which clerk on the agent server reads (the server has no copy of work/ or personal/)."""
import json, os, pathlib, re
from common import BEST, TAGS
SKIP = {".git", "node_modules", "projects", ".claude", "__pycache__", "runs", "test-runs", "desk"}
GROUPS = (("work/calls", "Calls"), ("work/clients", "Clients"), ("work/community", "Community"), ("work/", "Work"),
          ("orgs/", "Orgs"), ("archive/", "Past"), ("personal", "Personal"), ("systems", "Systems"))
tags = {}
for root, dirs, files in os.walk(BEST):
    dirs[:] = sorted(d for d in dirs if d not in SKIP)
    if "AGENTS.md" not in files: continue
    head = (pathlib.Path(root) / "AGENTS.md").read_text(errors="replace")[:2000]
    m = re.search(r"^Purpose: (.+)$", head, re.M)
    if not m: continue
    rel = str(pathlib.Path(root).relative_to(BEST))
    t = re.search(r"^Tag: (\S+)", head, re.M)
    slug = t.group(1) if t else re.sub(r"^\d{4}-\d\d(-\d\d)?-", "", pathlib.Path(root).name)
    group = next((g for p, g in GROUPS if rel.startswith(p)), "Other")
    if slug in tags:
        tags[slug]["paths"].append(rel)
        if tags[slug]["purpose"] != m.group(1).strip(): print(f"WARNING: {slug} has different Purpose lines in {tags[slug]['paths']}")
    else:
        tags[slug] = {"tag": slug, "purpose": m.group(1).strip(), "paths": [rel], "group": group}
order = [g for _, g in GROUPS] + ["Other"]
out = sorted(tags.values(), key=lambda d: (order.index(d["group"]), d["paths"][0]))
old = TAGS.read_text() if TAGS.exists() else ""
new = json.dumps(out, indent=1) + "\n"
TAGS.write_text(new)
for d in out: print(f"{d['tag']:20} {', '.join(d['paths']):45} {d['purpose']}")
print(f"\n{len(out)} tags; {TAGS} {'changed: commit and push desk' if new != old else 'unchanged'}")
