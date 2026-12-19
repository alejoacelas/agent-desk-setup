#!/usr/bin/env python3
"""A failed morning generation alerts at once and is retried on the next docket runs, up to MORNING_TRIES a
day, without holding up the 8 am docket: python3 tests/test_docket_morning.py (no network; temp folder)."""

import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import docket  # noqa: E402
import lib  # noqa: E402


def main():
    with tempfile.TemporaryDirectory() as t:
        data = Path(t)
        lib.DATA = docket.DATA = data
        (data / "dockets").mkdir()
        clock = {}
        docket.now_local = lambda: clock["now"]
        docket.calendar_tz = lambda: None
        docket.build = lambda test=False, drop=False: ([], [])
        docket.patterns.run = lambda: None
        gen = {"fail": True, "runs": 0}

        def generate(morning):
            assert morning
            gen["runs"] += 1
            if gen["fail"]:
                raise RuntimeError("generation failed; log x.json")
        docket.generate.run = generate
        sys.argv = ["docket.py"]

        def tick(day, hh, mm):
            clock["now"] = datetime(2026, 11, day, hh, mm, tzinfo=timezone.utc)
            docket.main()
            return lib.load("docket-runs.json").get(f"2026-11-{day}", {}), lib.load("state.json")

        # 18 Nov (a Wednesday): fails at 07:30 and alerts once, with the right journal; retried at 07:45.
        status, st = tick(18, 7, 30)
        assert gen["runs"] == 1 and st.get("generated_day") is None and status["generate_error"], status
        alerts = lib.load("alerts.json", [])
        assert len(alerts) == 1 and "morning generation" in alerts[0]["text"] and "desk-docket" in alerts[0]["text"], alerts
        tick(18, 7, 45)
        assert gen["runs"] == 2 and len(lib.load("alerts.json")) == 1
        # 08:00: the docket is due, so it is published without waiting for another retry.
        status, st = tick(18, 8, 0)
        assert gen["runs"] == 2 and status["sent"] and st["docket_day"] == "2026-11-18", status
        # 08:15: the third and last try works.
        gen["fail"] = False
        status, st = tick(18, 8, 15)
        assert gen["runs"] == 3 and st["generated_day"] == "2026-11-18" and "generate_error" not in status
        assert lib.load("job-health.json")["generate-morning"] == {"fails": 0}
        tick(18, 8, 30)
        assert gen["runs"] == 3

        # 19 Nov: it keeps failing: three tries, then nothing more that day; the docket still goes out.
        gen["fail"] = True
        for hh, mm in ((7, 30), (7, 45), (8, 0), (8, 15), (8, 30), (8, 45)):
            status, st = tick(19, hh, mm)
        assert gen["runs"] == 6 and status["generate_tries"] == 3 and st.get("generated_day") == "2026-11-18", status
        assert status["sent"] and st["docket_day"] == "2026-11-19"
        assert len(lib.load("alerts.json")) == 2  # a new alert after the recovery on the 18th, then no more
        # The hourly run's health is kept apart: its success doesn't hide the morning's failures.
        lib.job_result("generate", None)
        assert lib.load("job-health.json")["generate-morning"]["fails"] == 3

        # A midday operator retry after the outage runs generation before the unpublished docket,
        # even at the retry limit. Repeating it leaves the published docket alone.
        lib.save("docket-runs.json", {"2026-11-20": {"generate_tries": 3, "generate_error": "expired",
                                                     "error_notified": True, "error": "expired"}})
        sys.argv.append("--retry-morning")
        gen["fail"] = False
        def build_after_generation(test=False, drop=False):
            assert lib.load("state.json")["generated_day"] == "2026-11-20"
            return [], []
        docket.build = build_after_generation
        status, st = tick(20, 12, 0)
        assert st["docket_day"] == "2026-11-20" and status["generate_tries"] == 4
        assert status["sent"] and status["status"] == "ok"
        assert not {"error", "error_notified", "generate_error"}.intersection(status)
        tick(20, 12, 5)
        assert gen["runs"] == 7
    print("ok")


if __name__ == "__main__":
    main()
