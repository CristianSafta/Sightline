"""Verify the aggregate virtual shelf results without the source CSVs."""

import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = "011f4ee614a7f69caadb4314a72c9a1c0f890bb4d1a1642b84c4be0ef1a992c5"
REPORT = "e35928c8f347204c426e71ba2e6db1301e29d7f37111d5bc8ef2117a17d62e5f"
INPUTS = "75722dbb59a4f2710b7556be05052b2d32e12923b89d5315071fcab5ca340841"
METHODS = ("first", "most", "last")
PAIRS = ("first_last", "first_most", "most_last")
COUNTS = ("agree", "agree_right", "left_only", "right_only", "disagree_wrong")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def count(n):
    return type(n) is int and n >= 0


def bounded(x, lo, hi):
    return type(x) in (int, float) and math.isfinite(x) and lo <= x <= hi


def validate_row(row):
    n, answered, people, trials = (row[k] for k in ("n", "answered", "people", "trials"))
    require(
        all(count(x) for x in (n, answered, people, trials))
        and 1 <= people <= trials <= n
        and answered <= n,
        "Pickup counts",
    )
    scores = row["methods"]
    require(set(scores) == set(METHODS) and set(row["paired"]) == set(PAIRS), "Method list")
    for score in scores.values():
        require(
            count(score["matches"])
            and score["matches"] <= answered
            and bounded(score["expected"], 0, answered),
            "Hit and shuffle totals",
        )
    for key, pair in row["paired"].items():
        first, last = key.split("_")
        agree, both, a, b, neither = (pair[k] for k in COUNTS)
        require(
            all(count(x) for x in (agree, both, a, b, neither))
            and both <= agree
            and agree + a + b + neither == answered,
            "Paired answers",
        )
        require(
            both + a == scores[first]["matches"] and both + b == scores[last]["matches"], "Paired hits"
        )
        person = pair["by_person"]
        directions = [person[k] for k in ("higher", "lower", "equal")]
        require(
            all(count(x) for x in directions)
            and sum(directions) == people
            and bounded(person["mean"], -1, 1),
            "Participant accounting",
        )
        lo, hi = pair["ci"]
        require(bounded(lo, -1, 1) and bounded(hi, lo, 1), "Participant interval")


def partition(main, a, b):
    for field in ("n", "answered"):
        require(main[field] == a[field] + b[field], "Group totals")
    for key in METHODS:
        require(
            main["methods"][key]["matches"] == sum(row["methods"][key]["matches"] for row in (a, b)),
            "Group hits",
        )
    for key in PAIRS:
        for field in COUNTS:
            require(
                main["paired"][key][field] == sum(row["paired"][key][field] for row in (a, b)),
                "Group paired counts",
            )


def gain(row):
    return row["methods"]["last"]["matches"] - row["methods"]["first"]["matches"]


def reconcile(data):
    require(
        data["schema"] == "sightline-virtual-shelf/1"
        and data["inputs_sha256"] == INPUTS
        and data["protocol"] == PLAN,
        "Study inputs",
    )
    require(data["resampling"] == dict(unit="participant", seed=261226, n=20000), "Resampling settings")
    source = data["source"]
    rows = data["settings"]
    require(
        [(row["lead_ms"], row["minimum_ms"]) for row in rows]
        == [(250, 100), (0, 100), (500, 100), (1000, 100), (250, 50), (250, 200)],
        "Timing settings",
    )
    main = rows[0]
    groups = data["groups"]
    safe = data["clock_check"]["result"]
    for row in [*rows, *groups.values(), safe]:
        validate_row(row)
    require(
        source["pickups"] == source["releases"]
        and source["trials"] == 1054
        and source["samples"] == 8080552,
        "Source rows",
    )
    for k, v in (("trials", "trials"), ("pickups", "n")):
        require(source[k] - sum(r[k] for r in data["rejected"].values()) == main[v], "Trial exclusions")
        require(source[k] - data["clock_check"]["flagged"][k] == safe[v], "Clock sensitivity")
    require(
        all(row[key] == main[key] for row in rows for key in ("n", "people", "trials")),
        "Changed evaluation cases",
    )
    require(
        rows[1]["answered"] >= main["answered"] >= rows[2]["answered"] >= rows[3]["answered"]
        and rows[4]["answered"] >= main["answered"] >= rows[5]["answered"],
        "Coverage is not nested",
    )
    for left, right in (("easy", "hard"), ("opening", "later"), ("moved", "same_cell")):
        partition(main, groups[left], groups[right])
    require(
        groups["opening"]["n"] == main["trials"]
        and groups["new_first"]["n"] == groups["new_first"]["answered"] <= groups["later"]["answered"],
        "Previous item control",
    )
    keep = main["paired"]["first_last"]["ci"][0] > 0 and all(
        gain(r) > 0 for r in (rows[2], groups["easy"], groups["hard"])
    )
    return dict(
        pickups=main["n"],
        answered=main["answered"],
        matches=[main["methods"][k]["matches"] for k in METHODS],
        improvement=round(100 * gain(main) / main["n"], 3),
        keep_later_observation=keep,
    )


def verify(root: Path = ROOT):
    for name, key in (("virtual-shelf-protocol.md", PLAN), ("virtual-shelf.json", REPORT)):
        raw = (root / "docs" / name).read_bytes().replace(b"\r\n", b"\n")
        require(hashlib.sha256(raw).hexdigest() == key, "Changed virtual shelf evidence")
    return reconcile(json.loads(raw))


if __name__ == "__main__":
    print(verify())
