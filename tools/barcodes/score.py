"""Recompute the camera reader comparison using anonymous package groups."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean

from tools.packs.cases import dump, keep, need, normalized, sha

ROOT = Path(__file__).resolve().parents[2]
READINGS = "05cbc9c05b26d30bd4d9a8d72d4b7bbface97805cb44f8f5ec7f6852ae9ad437"
OUTCOMES = ("hit", "wrong", "none", "multiple", "reserved", "error")


def rate(rows, which):
    need(bool(rows), "No labelled photos")
    counts = Counter(row[which] for row in rows)
    groups = {r[1] for r in rows}
    return {
        **{key: counts[key] for key in OUTCOMES},
        "macro": round(
            mean(mean(r[which] == "hit" for r in rows if r[1] == group) for group in groups), 6
        ),
    }


def compare(items):
    groups = {row[1] for row in items if row[1] is not None}
    rows = [r for r in items if r[1] in groups]
    return dict(
        labelled=len(rows),
        blank=len(items) - len(rows),
        distinct=len(groups),
        first=rate(rows, 2),
        six=rate(rows, 3),
        gained=sum(a != "hit" and b == "hit" for _, _, a, b in rows),
        lost=sum(a == "hit" and b != "hit" for _, _, a, b in rows),
    )


def calculate(data):
    rows = data["rows"]
    need(len(rows) == 430, "Archive coverage")
    groups = set()
    for number, (split, group, alone, all_views) in enumerate(rows):
        need(type(split) is int and split == number // 215 + 1, "Split order")
        if group is not None:
            need(type(group) is int and 1 <= group <= len(groups) + 1, "Product order")
            groups.add(group)
            allowed = OUTCOMES
        else:
            allowed = ("unscored", *OUTCOMES[2:])
        need(alone in allowed and all_views in allowed, "Reading category")
        if alone == "hit":
            need(all_views in ("hit", "multiple", "error"), "First pass must be included")
    arms = [compare(rows[:215]), compare(rows[215:]), compare(rows)]
    need([r["distinct"] for r in arms] == [36, 27, 52], "Different products")
    need([r["labelled"] for r in arms] == [214, 213, 427], "Reference coverage")
    return dict(zip(("one", "two", "all"), arms, strict=True))


def score(root=ROOT):
    raw = normalized(root / "docs/barcode-readings.json")
    need(sha(raw) == READINGS, "Phone benchmark changed")
    data = json.loads(raw)
    for key, path in (("protocol", "docs/barcode-protocol.md"), ("reader", "ui/packReader.ts")):
        need(sha(normalized(root / path)) == data["pins"][key], "Reader or protocol changed")
    return {"readings": READINGS, **calculate(data)}


def verify(root=ROOT):
    result = score(root)
    need(dump(result) == normalized(root / "docs/barcode-results.json"), "Different score")
    return result["all"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--rerun", type=Path)
    args = parser.parse_args()
    if args.write:
        keep(ROOT / "docs/barcode-results.json", dump(score()))
    if args.rerun:
        expected = json.loads(normalized(ROOT / "docs/barcode-readings.json"))
        actual = json.loads(normalized(args.rerun))
        need(
            expected["pins"] == actual["pins"] and expected["rows"] == actual["rows"],
            "Changed readings in rerun",
        )
        print("Matched all decisions on", actual["browser"])
    print(json.dumps(verify(), indent=2))
