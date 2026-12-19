"""A rejected Claude login leaves instructions queued and lets local actions finish."""

import json
import sys
import tempfile
import unittest
from contextlib import ExitStack
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lib
import replies


class ReplyLoginTest(unittest.TestCase):
    def test_expired_login_then_recovery(self):
        name = "2026-11-22"
        at = (datetime.now(lib.UTC) - timedelta(minutes=2)).isoformat()
        docket = {"date": name, "entries": [{"n": 1, "title": "Finish", "ref": "friction:fixed"}]}
        path = f"page-actions/{name}.json"
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as mocks:
            data = Path(tmp)
            for mod in (lib, replies):
                mocks.enter_context(patch.object(mod, "DATA", data))
            for fn in ("desk_pull", "desk_commit", "check_frontmatter", "commit_frictions"):
                mocks.enter_context(patch.object(replies, fn))
            skip = mocks.enter_context(patch.object(replies, "skip_or_snooze", return_value=[]))
            claude = mocks.enter_context(patch.object(replies, "run_claude"))
            mocks.enter_context(patch.object(replies, "live_state", return_value={}))  # no live checks in tests
            logf = data / "reply.json"
            logf.write_text(json.dumps({"terminal_reason": "api_error", "modelUsage": {}}))
            error = "Failed to authenticate: OAuth session expired and could not be refreshed"
            claude.return_value = (error, True, logf)
            lib.save(path, {"prompt": [{"status": "queued", "text": "Remember this", "action": "instruct", "at": at}],
                            "1": [{"status": "queued", "action": "done", "at": at}]})
            for _ in range(replies.MAX_ATTEMPTS + 1):
                with self.assertRaises(replies.ReplyLoginExpired):
                    replies.apply_page_actions(name, docket)
            acts = lib.load(path)
            self.assertEqual(acts["1"][0]["status"], "applied")
            self.assertEqual((acts["prompt"][0]["status"], acts["prompt"][0]["attempts"]), ("queued", 0))
            self.assertEqual(lib.load(f"answers/{name}.json")[-1]["text"], "1. marked done")
            claude.return_value = ("Remembered", False, logf)
            replies.apply_page_actions(name, docket)
            skip.assert_called_once()
            self.assertEqual(lib.load(path)["prompt"][0]["status"], "applied")
            self.assertEqual(lib.load(f"answers/{name}.json")[-1]["text"], "Remembered")


if __name__ == "__main__":
    unittest.main()
