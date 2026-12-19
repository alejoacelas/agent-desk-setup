"""Tag the sampled desk items with Sonnet via `claude -p` (Alejo's subscription), using desk/tags.json."""
import json, os, subprocess
from concurrent.futures import ThreadPoolExecutor
from common import DESK, OUT, TAGS
tags = json.load(open(TAGS)); sample = json.load(open(OUT / "sample.json"))
slugs = {d["tag"] for d in tags}
plist = "\n".join(f"- {d['tag']}: {d['purpose']}" for d in tags)
# Same rule as clerk's tag_rule() in record.py, so a sample here predicts what the server does.
SYSTEM = ("You tag items in Alejo's desk with the purposes they serve. Return only JSON: "
          "{\"why\": \"one clause on what the item is mainly about\", \"projects\": [tags]}. projects: tags for the "
          "purposes this item is mainly about, from the list below, main one first, at most two. Many items fit no tag: "
          "return [] unless a tag's purpose is clearly what the item is about. A purpose the item only touches on "
          "doesn't count.")
# BB routes Claude through its account pool; a subscription call needs these unset and the OAuth token instead.
env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_BASE_URL", "CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST",
       "_CLAUDE_CODE_ASSUME_FIRST_PARTY_BASE_URL", "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_CHILD_SESSION")}
env["CLAUDE_CODE_OAUTH_TOKEN"] = "op://mac-agents/<item id>/credential"
def one(item):
    text = (DESK / item["path"]).read_text(errors="replace")[:8000]
    prompt = f"{SYSTEM}\n\nTags:\n{plist}\n\nDocument ({item['path']}):\n{text}"
    out = ""
    for _ in range(2):
        r = subprocess.run(["op-agent", "run", "--", "claude", "-p", "--model", "sonnet", "--tools", ""],
                           input=prompt, capture_output=True, text=True, env=env, cwd="/tmp")
        out = r.stdout or r.stderr
        try:
            got = json.loads(out[out.find("{"):out.rfind("}") + 1])
            return {**item, "tags": [p for p in got.get("projects", []) if p in slugs][:2], "why": got.get("why", "")}
        except Exception:
            pass
    return {**item, "tags": [], "why": "ERROR: " + out[:200]}
with ThreadPoolExecutor(8) as ex:
    res = list(ex.map(one, sample))
json.dump(res, open(OUT / "tags.json", "w"), indent=1)
print(sum(r["why"].startswith("ERROR") for r in res), "errors;", sum(not r["tags"] for r in res), "untagged of", len(res))
