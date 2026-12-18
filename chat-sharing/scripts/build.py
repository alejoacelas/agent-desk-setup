"""Build app/data.js from a claude.ai export and the Haiku descriptors.

Usage: python3 -I scripts/build.py <export-folder>

Reads data/descriptors.jsonl, data/assign.jsonl, data/facets.json and
data/task_groups.json, and app/menu.json. Only chats with a descriptor are
included. The output holds chat content, so it stays out of Git.
"""
import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_MESSAGE = 6000  # characters kept per message in the cleaned transcript

REDACTIONS = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "email"),
    (re.compile(r"https?://docs\.google\.com/\S+"), "Google Docs link"),
    (re.compile(r"[$£€]\s?\d[\d,]*(?:\.\d+)?(?:\s?[kKmM]\b)?"), "amount"),
    (re.compile(r"\+?\d[\d ().-]{8,}\d"), "number"),
]


def redact(text):
    for pattern, label in REDACTIONS:
        text = pattern.sub(f"⟦{label}⟧", text)
    return text


def clean_message(message):
    parts, removed = [], []
    for block in message.get("content") or []:
        kind = block.get("type")
        if kind == "text" and block.get("text"):
            parts.append(block["text"])
        elif kind == "tool_use":
            removed.append(f"tool call: {block.get('name')}")
        elif kind == "tool_result":
            removed.append("tool result")
    for attachment in (message.get("attachments") or []) + (message.get("files") or []):
        removed.append(f"attachment: {attachment.get('file_name', 'file')}")
    text = "\n".join(parts).strip()
    if len(text) > MAX_MESSAGE:
        text = text[:MAX_MESSAGE] + "\n… [shortened]"
    return {
        "role": "person" if message["sender"] == "human" else "claude",
        "text": redact(text),
        "removed": sorted(set(removed)),
    }


def main(export):
    data = ROOT / "data"
    descriptors = {}
    for line in open(data / "descriptors.jsonl"):
        d = json.loads(line)
        descriptors[d["uuid"]] = d
    assign = {json.loads(l)["uuid"]: json.loads(l) for l in open(data / "assign.jsonl")}
    facets = {f["id"]: f for f in json.load(open(data / "facets.json"))}
    groups = json.load(open(data / "task_groups.json"))
    menu = json.load(open(ROOT / "app" / "menu.json"))

    subcategories = {}
    for fid, f in facets.items():
        subcategories[fid] = {"id": fid, "label": f["label"], "description": f["description"]}
    for gid, label in groups.items():
        subcategories[gid] = {"id": gid, "label": label, "description": ""}

    chats = []
    for path in sorted(glob.glob(f"{export}/conversations/part-*/conversations.json")):
        for conv in json.load(open(path)):
            d = descriptors.get(conv["uuid"])
            if not d:
                continue
            a = assign.get(conv["uuid"], {"facets": [], "task_group": "empty"})
            own = [f for f in menu["facet_priority"] if f in a["facets"]]
            primary = own[0] if own else a["task_group"]
            chats.append({
                "id": conv["uuid"],
                "title": conv["name"] or "Untitled chat",
                "date": conv["created_at"][:10],
                "summary": d.get("summary", ""),
                "concerns": d.get("share_concerns", [])[:3],
                "hesitation": d.get("hesitation", "none"),
                "primary": primary,
                "tags": own,
                "messages": [clean_message(m) for m in conv["chat_messages"]],
            })

    out = {"menu": menu, "subcategories": subcategories, "chats": chats}
    target = ROOT / "app" / "data.js"
    target.write_text("window.SHARE_DATA = " + json.dumps(out, ensure_ascii=False) + ";\n")
    print(f"{len(chats)} chats, {target.stat().st_size / 1e6:.1f} MB -> {target}")


if __name__ == "__main__":
    main(sys.argv[1])
