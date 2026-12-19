"""Build the review page: each tag's purpose with the sample items Haiku gave it. Writes $DESK_TAGS_OUT/review.html
and, inside BB, a copy in thread storage at reports/desk-tags.html."""
import json, os, pathlib, re
from common import DESK, OUT, TAGS
defs = [{"group": d["group"], "slug": d["tag"], "path": ", ".join(d["paths"]), "definition": d["purpose"]} for d in json.load(open(TAGS))]
items = json.load(open(OUT / "tags.json"))
for r in items:
    t = (DESK / r["path"]).read_text(errors="replace")
    r["excerpt"] = (t[t.find("\n---\n", 4) + 5:] if t.startswith("---\n") else t).strip()[:3000]
    p = pathlib.Path(r["path"]); r["title"] = re.sub(r"^\d{4}-\d\d-\d\d-", "", (p.parent.name if p.name == "README.md" else p.stem)).replace("-", " ")
    r["date"] = re.search(r"\d{4}-\d\d-\d\d", r["path"]).group(0)
    if r["why"].strip() in ("x", ""): r["why"] = "(no reason given)"
page = (pathlib.Path(__file__).with_name("page.html").read_text()
        .replace("__DATA__", json.dumps({"defs": defs, "items": items}).replace("</", "<\\/")))
(OUT / "review.html").write_text(page); print(OUT / "review.html")
if os.environ.get("BB_THREAD_STORAGE"):
    f = pathlib.Path(os.environ["BB_THREAD_STORAGE"]) / "reports/desk-tags.html"; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(page); print(f)
