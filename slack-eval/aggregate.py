"""Reduce private per-draft scores to group means. Prints only known groups and numbers."""
import json
import math
import statistics
import sys
from collections import defaultdict

METRICS = {"voice": (1, 5), "concise": (1, 5), "len": (0, math.inf),
           "cover": (0, 1), "added": (0, math.inf)}
GROUPS = ("real", "astra", "opus", "neon")


def aggregate(data):
    cases = defaultdict(dict)
    for key, scores in data.items():
        case, sample = key.rsplit("/", 1)
        group = sample.split("-", 1)[0]
        if group not in GROUPS:
            raise ValueError("Unexpected author group")
        row = {}
        for field, (low, high) in METRICS.items():
            if group == "real" and field in ("cover", "added"):
                continue
            value = scores[field]
            if type(value) not in (float, int) or not math.isfinite(value) or not low <= value <= high:
                raise ValueError("Invalid score for " + field)
            row[field] = value
        cases[case][sample] = row
    expected = {"real"} | {f"{g}-{i}" for g in GROUPS[1:] for i in (1, 2)}
    if not cases or any(set(case) != expected for case in cases.values()):
        raise ValueError("Each post needs an original and two drafts from each model")
    result = {}
    for group in GROUPS:
        rows = [r for case in cases.values() for sample, r in case.items()
                if sample.split("-", 1)[0] == group]
        result[group] = {"count": len(rows), **{
            k: round(statistics.mean(r[k] for r in rows), 6) for k in rows[0]}}
    return result


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as handle:
        print(json.dumps(aggregate(json.load(handle)), indent=2, allow_nan=False))
