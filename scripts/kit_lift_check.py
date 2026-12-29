"""Check the public KIT aggregates and partitions without the private archive cache."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = "a4b70eb9c7fd0381d2e00685e888cd3e988d515814c840f24a3c1a9a16937b42"
DIGEST = "7bbe0d13918ae474d31cf9f907ce6a7173257faff14575bfd7ae506b521c4e8f"
METHODS = {"proximity", "hand", "object", "joint", "right"}
TRUTH = {"lift", "hold"}
ANSWERS = {*TRUTH, "unknown"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def count(x):
    return type(x) is int and x >= 0


def validate_group(group):
    require(count(group["n"]) and set(group["methods"]) == METHODS, "Missing methods")
    reference = None
    for method, matrix in group["methods"].items():
        require(set(matrix) == TRUTH, "Missing truth class")
        for row in matrix.values():
            require(set(row) == ANSWERS and all(count(v) for v in row.values()), "Invalid matrix")
        counts = {k: sum(v.values()) for k, v in matrix.items()}
        require(sum(counts.values()) == group["n"], "Method dropped observations")
        require(reference is None or reference == counts, "Methods used different classes")
        reference = counts
        if method == "right":
            require(all(row["unknown"] == 0 for row in matrix.values()), "Unresolved hand shortcut")
    for truth in TRUTH:
        m = group["methods"]
        require(
            m["joint"][truth]["unknown"] >= max(m[k][truth]["unknown"] for k in ("hand", "object")),
            "Joint rise cannot reconstruct a missing track",
        )
    return reference


def cells(group):
    for m, a, p in sorted((m, a, p) for m in METHODS for a in TRUTH for p in ANSWERS):
        yield group["methods"][m][a][p]


def check(data):
    require(data["schema"] == "sightline-kit-lift/1" and data["protocol"] == PROTOCOL, "Study changed")
    require(
        data["thresholds"] == dict(proximity=0, hand=30, object=20, joint=20, right=1),
        "Different thresholds",
    )
    counts = data["counts"]
    require(set(counts) == {"calibration", "omitted", "test"}, "Different split")
    require(
        [counts[s]["takes"] for s in ("calibration", "omitted", "test")] == [40, 220, 280]
        and all(count(v) for row in counts.values() for v in row.values())
        and sum(v for row in counts.values() for k, v in row.items() if k != "takes") == 2559,
        "Unexpected approach count",
    )
    test = data["test"]
    main = test["all"]
    for name, group, expected in [
        ("calibration", data["calibration"], dict(lift=80, hold=80)),
        ("test", main, dict(lift=696, hold=340)),
    ]:
        require(
            validate_group(group) == expected == {k: counts[name][k] for k in TRUTH},
            "Unexpected partition sizes",
        )
    for label in ("early", "late"):
        require(validate_group(test[label]) == dict(lift=696, hold=340), "Changed shifted cohort")
    for label in ("measurable", "sustained"):
        group = test[label]
        validate_group(group)
        require(
            all(v <= limit for v, limit in zip(cells(group), cells(main), strict=True)),
            "Subset has additional decisions",
        )
    for m in test["measurable"]["methods"].values():
        require(all(r["unknown"] == 0 for r in m.values()), "Incomplete common subset")
    for name, size in (("person", 4), ("task", 7)):
        groups = test[name]
        require(set(groups) == {str(i) for i in range(3, 3 + size)}, "Unexpected stratification")
        for group in groups.values():
            validate_group(group)
        totals = [sum(v) for v in zip(*(cells(group) for group in groups.values()), strict=True)]
        require(list(cells(main)) == totals, "Group totals do not reconcile")

    pairs = test["pairs"]
    require(pairs["n"] == 151 and set(pairs["methods"]) == METHODS, "Missing pairs")
    for method, row in pairs["methods"].items():
        require(
            set(row) == {"stronger", "weaker", "tie", "unknown", "both"}
            and all(count(v) for v in row.values())
            and sum(row.values()) - row["both"] == pairs["n"]
            and row["both"] <= row["stronger"]
            and all(row["both"] <= main["methods"][method][t][t] for t in TRUTH),
            "Invalid within-hand contrast",
        )
    require(pairs["methods"]["right"]["tie"] == pairs["n"], "Hand changed in pair")


def verify(root=ROOT):
    def read(name, digest):
        raw = (root / "docs" / name).read_bytes().replace(b"\r\n", b"\n")
        require(hashlib.sha256(raw).hexdigest() == digest, "Changed " + name)
        return raw

    read("kit-lift-protocol.md", PROTOCOL)
    data = json.loads(read("kit-lift.json", DIGEST))
    check(data)
    rows = data["test"]["all"]["methods"]
    return {
        k: dict(lifts=rows[k]["lift"]["lift"], false_lifts=rows[k]["hold"]["lift"])
        for k in ("proximity", "hand")
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
