"""Verify aggregate MERL timing counts without access to any video or label files."""

import json
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = "fe05a0a6d26f81e71dd10dee62c222d5bdfb67abd9a3fc44e91702a4322708fc"
PROTOCOL = "766d07cc87ad6783169de987335a5ac9bd51188c4b7d97760d4e46b1ca297883"
LABELS = "2c9e582e87b991da2d459fb108a681318c917bc723d8ce7fb16b84a68cf70041"
ARMS = ("even", "motion", "poses", "grid")
COUNTS = ("reach", "withdraw", "both", "prior", "prior_both", "both_inside", "both_following")
EDIT = ("short_short", "short_long", "long_short", "long_long")


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def counts(data, keys, n):
    need(
        set(data) == set(keys) and all(type(v) is int and 0 <= v <= n for v in data.values()),
        "Invalid fields or counts",
    )


def group(data):
    n = data["n"]
    counts(
        {k: v for k, v in data.items() if k not in (*ARMS, "warnings")},
        ("n", "inside", "following", "clipped"),
        n,
    )
    counts(data["warnings"], ("unstable", "low-motion", "too-short"), n)
    need(sum(data["warnings"].values()) <= n, "More warnings than windows")
    for method in ARMS:
        row = data[method]
        counts(row, COUNTS, n)
        for both, a, b in (
            ("both", row["reach"], row["withdraw"]),
            ("prior_both", row["both"], row["prior"]),
        ):
            # Grid values are separate maxima over potentially different sets of pictures.
            low = 0 if method == "grid" else a + b - n
            need(low <= row[both] <= min(a, b), "Impossible intersections")
        for phase in ("inside", "following"):
            need(row["both_" + phase] <= min(data[phase], row["both"]), "Unknown extra phase")
        need(all(row[k] <= data["grid"][k] for k in COUNTS), "Better than available frames")


def partition(total, groups):
    for child in groups:
        group(child)
    for k, value in total.items():
        if isinstance(value, dict):
            for sub, v in value.items():
                need(sum(g[k][sub] for g in groups) == v, "Unbalanced strata")
        else:
            need(sum(g[k] for g in groups) == value, "Unbalanced group sizes")


def check(data):
    need(
        data["schema"] == "sightline-visit-windows/1"
        and data["protocol"] == PROTOCOL
        and data["labels"] == LABELS,
        "Study changed",
    )
    need(data["people"] == 15 and data["recordings"] == 28, "Recording dropout")
    selected = data["selection"]
    counts(
        selected, ("reaches", "no_shelf", "no_withdrawal", "join", "long", "events"), selected["reaches"]
    )
    need(sum(selected.values()) == 2 * selected["reaches"], "Missing reach")
    events = selected["events"]
    pooled = data["pooled"]
    group(pooled)
    need(4 * events == pooled["n"], "Wrong window count")
    need(
        set(data["edits"]) == set(EDIT) and set(data["contexts"]) == {"isolated", "neighbour"},
        "Wrong partition",
    )
    for key in ("edits", "contexts"):
        partition(pooled, list(data[key].values()))
    for edit in data["edits"].values():
        need(
            edit["n"] == events and all(4 * edit[k] == pooled[k] for k in ("inside", "following")),
            "Selection changed between edits",
        )
    counts(data["every_edit"], ARMS, events)
    for method in ARMS:
        both = data["every_edit"][method]
        need(
            pooled[method]["both"] - 3 * events
            <= both
            <= min(g[method]["both"] for g in data["edits"].values()),
            "Impossible all-edit count",
        )
        need(both <= data["every_edit"]["grid"], "All-edit score above ceiling")
    n = pooled["n"]
    for a, b in (("poses", "even"), ("poses", "motion"), ("motion", "even")):
        pair = data["comparison"][a + "_minus_" + b]
        table = pair["counts"]
        counts(table, ("both", a, b, "neither"), n)
        need(
            sum(table.values()) == n
            and all(table["both"] + table[m] == pooled[m]["both"] for m in (a, b)),
            "Inconsistent paired comparison",
        )
        low, high = pair["ci_pp"]
        need(
            -100 <= low <= high <= 100 and pair["pp"] == round(100 * (table[a] - table[b]) / n, 4),
            "Invalid paired difference",
        )
    return data


def verify(root=ROOT):
    def raw(path):
        return (root / path).read_bytes().replace(b"\r\n", b"\n")

    report = raw("docs/visit-windows.json")
    need(sha256(report).hexdigest() == LOCK, "Timing summary changed")
    data = check(json.loads(report))
    need(sha256(raw("docs/visit-windows-protocol.md")).hexdigest() == PROTOCOL, "Plan changed")
    for path, h in data["sources"].items():
        need(sha256(raw(path)).hexdigest() == h, "Selector source changed")
    return data


if __name__ == "__main__":
    report = verify()["pooled"]
    print("Windows", report["n"], {method: report[method]["both"] for method in ARMS})
