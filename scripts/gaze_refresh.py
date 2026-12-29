"""Reconcile the paired MoGaze replay from public counts with the standard library."""

import json

from scripts.mogaze_check import PROTOCOL as ORIGINAL
from scripts.mogaze_check import ROOT, SOURCE, TABLES, UNCLEAR, counts, read, require

PROTOCOL = "9973bc6d40f199c26883eee7eb6f2ab0853ac087122c0db0f75d33f992a3e816"
RESULT = "01906c080978010dffe9333a04b90f9eec63ed7b0a2cabffe0fc95f84e6bccf1"
OUTCOMES = ("match", "different", "unclear")
TIMING = ("file_start", "instruction", "previous_motion")
POSITION = ("translation", "rotation", "both")
SLOTS = ("usable", "current_only", "earlier_only", "neither")


def pool(rows):
    """Sum like-shaped trees of integer counts across recordings or participants."""
    first = rows[0]
    if isinstance(first, dict):
        return {key: pool([row[key] for row in rows]) for key in first}
    if isinstance(first, list):
        return [pool(list(items)) for items in zip(*rows, strict=True)]
    return sum(rows)


def summarize(group):
    table = group["table"]
    current = sum(table[0])
    earlier = sum(row[0] for row in table)
    n = group["events"]
    return dict(
        events=n,
        current=current,
        earlier=earlier,
        both_match=table[0][0],
        current_only=current - table[0][0],
        earlier_only=earlier - table[0][0],
        gain_pp=round(100 * (current - earlier) / n, 2) if n else None,
        both_called=sum(sum(row[:2]) for row in table[:2]),
        current_on_both=sum(table[0][:2]),
        earlier_on_both=table[0][0] + table[1][0],
    )


def bucket(row, keys):
    require(set(row) == set(keys) and counts(row.values()), "Invalid counts")
    return sum(row.values())


def check_group(group):
    n, table, slots = group["events"], group["table"], group["slots"]
    require(
        counts([n])
        and len(table) == 3
        and all(len(r) == 3 and counts(r) for r in table)
        and sum(map(sum, table)) == n,
        "Paired outcomes",
    )
    require(
        bucket(group["current"], UNCLEAR[1:]) == sum(table[2])
        and bucket(group["earlier"], UNCLEAR[1:]) == sum(r[2] for r in table),
        "Abstention totals",
    )
    low = group["current"]["insufficient"]
    require(
        low == group["earlier"]["insufficient"] <= table[2][2]
        and bucket(slots, SLOTS) == n * 60
        and 30 * (n - low) <= slots["usable"] <= 60 * (n - low) + 29 * low,
        "Shared slot mask",
    )


def check(data):
    sizes = {"p1": 173, "p2": 216, "p4": 254, "p5": 210, "p6": 261, "p7": 321}
    people = data["participants"]
    require(
        data["schema"] == "sightline-gaze-refresh/1"
        and data["protocol"] == PROTOCOL
        and data["source"] == SOURCE
        and data["tables"] == TABLES
        and data["missing_gaze_events"] == 192
        and people.keys() == sizes.keys()
        and data["outcomes"] == list(OUTCOMES),
        "Different study",
    )
    for person, row in [*people.items(), ("total", data["total"])]:
        full, mild = row["eligible"], row["mild"]
        check_group(full)
        check_group(mild)
        require(
            bucket(row["excluded"], (*TIMING, "unstable")) + full["events"] == sizes.get(person, 1435)
            and bucket(row["pose_excluded"], POSITION) + mild["events"] == full["events"],
            "Eligibility accounting",
        )
        for key in ("current", "earlier", "slots"):
            require(all(v <= full[key][k] for k, v in mild[key].items()), "Impossible subset")
        require(
            all(mild["table"][i][j] <= full["table"][i][j] for i in range(3) for j in range(3)),
            "Impossible subset",
        )
    require(pool(list(people.values())) == data["total"], "Participant totals")


def verify(root=ROOT):
    read(root / "docs/mogaze-protocol.md", ORIGINAL)
    read(root / "docs/gaze-refresh-protocol.md", PROTOCOL)
    data = json.loads(read(root / "docs/gaze-refresh.json", RESULT))
    check(data)
    return {key: summarize(data["total"][key]) for key in ("eligible", "mild")}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
