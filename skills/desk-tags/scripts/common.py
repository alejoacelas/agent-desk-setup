import os, pathlib
BEST = pathlib.Path.home() / "best"
DESK = BEST / "systems/desk"
TAGS = DESK / "tags.json"
OUT = pathlib.Path(os.environ.get("DESK_TAGS_OUT", "/tmp/desk-tags")); OUT.mkdir(parents=True, exist_ok=True)
