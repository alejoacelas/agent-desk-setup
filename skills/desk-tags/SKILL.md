---
name: desk-tags
description: Create, change, merge or check the purpose tags that desk items carry in `projects:`, defined by `Purpose:` lines in AGENTS.md files under ~/best. Use when creating an undated folder, upgrading a dated project to an undated one, archiving or merging folders, writing or rewording a Purpose line, or when desk items have no fitting tag or the wrong one.
---

# Desk tags

A desk tag is an ongoing purpose Alejo gives time to. It is defined by a `Purpose:` line
near the top of an undated folder's `AGENTS.md` (right under its title), plus a `Tag:`
line when the tag's name differs from the folder's. Desk items carry tags in their
`projects:` field; clerk on the agent server applies them with Sonnet.

The server has no copy of `work/` or `personal/`, so `scripts/purposes.py` writes the
tags into `~/best/systems/desk/tags.json`, which clerk reads. Run it after any change to a
`Purpose:` or `Tag:` line, then commit and push desk.

## When a tag is needed

Do this when creating an undated folder, upgrading a dated project, moving or archiving
folders, or finding desk items no tag fits.

1. Run `python3 scripts/purposes.py` and read the current tags, especially those in the
   same top folder.
2. Check whether an existing tag already covers the work's purpose. The test: would Alejo
   want these desk items found together? If so, put the folder under that tag's folder
   and give it no `Purpose:` line. When moving it is costly (something runs from its
   path), give it the same `Purpose:` and `Tag:` lines as the existing tag instead.
3. Create a new tag only for an ongoing purpose that has, or will have, conversations or
   notes in desk. Never for a person (`people:` covers them), a resource type (`source:`
   covers it) or a dated project (`projects/YYYY-MM-DD-name`). A dated project gets a
   `Purpose:` line only when it becomes undated.

## Writing a Purpose line

1. One short sentence on what the work is for, not what the folder holds today.
2. Broad enough that future work with the same aim fits without a rewrite: leave out
   today's tools, files and specific goals.
3. Narrow enough to tell it apart from neighbouring tags: read each neighbour's line and
   check that items belonging to the neighbour wouldn't match this one.
4. When the name already says it, keep it plain (`relationships`: "Alejo's relationships.").
5. For a client or org, name who the work is with.

Before keeping a new or changed line, test it:

```bash
cd ~/best/systems/dotfiles/skills/desk-tags/scripts
python3 purposes.py    # refresh desk/tags.json
python3 sample.py      # stratified sample of recent desk items into $DESK_TAGS_OUT (default /tmp/desk-tags)
python3 tag.py         # Sonnet via `claude -p` on Alejo's subscription
python3 build.py       # review page; inside BB also written to thread storage as reports/desk-tags.html
```

Show Alejo the page (in BB, with `::inline-vis{source="thread-storage" file="reports/desk-tags.html"}`).
If the tag catches its neighbours' items or misses its own, reword and test again.

## Archiving, merging, removing

- An archived folder keeps its `Purpose:` line, so old items keep the tag.
- After merging, renaming or removing a tag, rerun `purposes.py`, push desk, and have clerk
  re-tag the items that carried the old tag (`record.py --retag <old>` on the server).
