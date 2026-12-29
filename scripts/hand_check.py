"""Check the public hand timing simulation using only Python's standard library."""

import json
from hashlib import sha256

from scripts import windows_check as timing
from scripts.windows_check import COUNTS, EDIT, LABELS, ROOT, counts, need

LOCK = "eec6bacff0d8f425a3a5b05789aa8bd28e1adec0270cd60ced4073a35cb1129f"
METHODS = ("two", "one", "pause", "middle", "even")


def intersect(n, a, b, joint):
    need(a + b - n <= joint <= min(a, b), "Impossible intersection")


def group(x, reference=None):
    n = x["n"]
    need(set(x) == {*METHODS, "n", "inside", "following"}, "Unexpected fields")
    need(type(n) is int and 0 < n <= 552, "Invalid sample size")
    counts({k: x[k] for k in ("inside", "following")}, ("inside", "following"), n)
    if reference is not None:
        need(
            all(x[k] == reference[k] for k in ("n", "inside", "following", "even")), "Different control"
        )
    for method in METHODS:
        row = x[method]
        counts(row, COUNTS, n)
        intersect(n, row["reach"], row["withdraw"], row["both"])
        intersect(n, row["prior"], row["both"], row["prior_both"])
        need(row["prior"] == x["even"]["prior"], "Opening changed")
        for z in ("inside", "following"):
            need(row["both_" + z] <= min(x[z], row["both"]), "Extra phase too frequent")
        if reference is not None:
            need(all(row[k] <= reference["grid"][k] for k in COUNTS), "Above grid limit")


def partition(total, slices):
    for name in ("n", "inside", "following"):
        need(sum(x[name] for x in slices) == total[name], "Missing windows")
    for k in METHODS:
        for m in COUNTS:
            need(sum(x[k][m] for x in slices) == total[k][m], "Inconsistent subtotals")


def shifts(d, sub):
    n = sub["n"]
    need(set(d) == {"two", "one", "all200", "all300", "single200", "single300"}, "Error fields")
    one, two = d["one"], d["two"]
    need(len(two) == 5 and all(len(a) == 5 for a in [one, *two]), "Wrong grid size")
    other = [d[k] for k in ("all200", "all300", "single200", "single300")]
    need(all(type(t) is int and 0 <= t <= n for v in [*two, one, other] for t in v), "Invalid count")
    need(two[2][2] == sub["two"]["both"] and one[2] == sub["one"]["both"], "Zero error differs")
    need(
        d["all200"] >= d["all300"] and d["single200"] >= d["single300"],
        "Wider grid gave more robust cases",
    )
    for k, g in (
        ("all200", [v for row in two[1:4] for v in row[1:4]]),
        ("all300", sum(two, [])),
        ("single200", one[1:4]),
        ("single300", one),
    ):
        need(sum(g) - (len(g) - 1) * n <= d[k] <= min(g), "Impossible all-shift intersection")
    return [*sum(two, []), *one, *other]


def check(data, reference):
    need(data["schema"] == "sightline-hand-timing/1" and data["simulated"] is True, "Unknown study")
    need(
        data["people"] == 15
        and data["recordings"] == 28
        and data["events"] == 138
        and data["labels"] == LABELS,
        "Unexpected sample",
    )
    need(
        data["draws"] == 20000
        and data["seed"] == 26122751
        and data["offsetMs"] == 400
        and data["errorsMs"] == [-300, -200, 0, 200, 300],
        "Simulation plan changed",
    )
    total = data["pooled"]
    group(total, reference["pooled"])
    contexts = data["contexts"]
    need(set(contexts) == {"direct", "pause", "isolated", "neighbour"}, "Context fields")
    need(set(data["edits"]) == set(data["by_edit_shifts"]) == set(EDIT), "Edit fields")
    for k, x in data["edits"].items():
        group(x, reference["edits"][k])
    for k, x in contexts.items():
        group(x, reference["contexts"].get(k))
    for key, rule, inside in (("direct", "one", 0), ("pause", "two", total["inside"])):
        d = contexts[key]
        need(d["inside"] == inside and d[rule] == d["pause"], "Pause policy mismatch")
    need(contexts["pause"]["n"] == total["inside"], "Incorrect pause count")
    partition(total, list(data["edits"].values()))
    partition(total, [contexts["pause"], contexts["direct"]])
    partition(total, [contexts["isolated"], contexts["neighbour"]])
    counts(data["every_edit"], METHODS, data["events"])
    for k, v in data["every_edit"].items():
        need(
            total[k]["both"] - 3 * data["events"]
            <= v
            <= min(x[k]["both"] for x in data["edits"].values()),
            "Invalid all-edit intersection",
        )
    need(data["every_edit"]["even"] == reference["every_edit"]["even"], "Different all-edit control")
    n = total["n"]
    need(set(data["comparisons"]) == set(METHODS[:-1]), "Missing comparison")
    for k, pair in data["comparisons"].items():
        c = pair["cases"]
        counts(c, ("both", "method", "even", "neither"), n)
        need(
            sum(c.values()) == n
            and c["both"] + c["method"] == total[k]["both"]
            and c["both"] + c["even"] == total["even"]["both"],
            "Different pairing",
        )
        low, high = pair["ci_pp"]
        need(
            -100 <= low <= high <= 100 and pair["pp"] == round(100 * (c["method"] - c["even"]) / n, 4),
            "Invalid difference",
        )
    combined = shifts(data["shifts"], total)
    grouped = [shifts(data["by_edit_shifts"][k], data["edits"][k]) for k in EDIT]
    need(combined == [sum(col) for col in zip(*grouped, strict=True)], "Error grid totals")
    return data


def verify(root=ROOT):
    def raw(path):
        return (root / path).read_bytes().replace(b"\r\n", b"\n")

    file = raw("docs/hand-timing.json")
    need(sha256(file).hexdigest() == LOCK, "Hand timing summary changed")
    data = json.loads(file)
    for path, h in data["sources"].items():
        need(sha256(raw(path)).hexdigest() == h, "Timing plan or implementation changed")
    result = check(data, timing.verify(root))
    clock = raw("docs/hand-clock.json")
    need(
        sha256(clock).hexdigest() == "9a248863f0bcabc2bba2861d2c0034b8b89b7bdc237620cd5bb2136fe596407a",
        "Clock summary changed",
    )
    sample = json.loads(clock)
    for key, digest in sample["code"].items():
        need(sha256(raw(key)).hexdigest() == digest, "Browser replay code changed")
    passes = sample["passes"]
    need(
        sample["windows"] == result["pooled"]["n"]
        and sample["schema"] == "sightline-hand-clock/1"
        and len(passes) == 2
        and passes[0] == passes[1]
        and sample["differentDurations"] == 0,
        "Clock repeats",
    )
    run = passes[0]
    need(
        run["durations"] == 202 and run["frames"] == 16591 and run["rechecked"] == 5 * run["durations"],
        "Decoder counts",
    )
    for k in METHODS:
        values = run["bothDirections"][k]
        counts(values, ("original", "browser", "both", "neither"), sample["windows"])
        need(
            sum(values.values()) == sample["windows"]
            and values["both"] + values["original"] == result["pooled"][k]["both"],
            "Clock crossover",
        )
    two = run["bothDirections"]["two"]
    need(0 <= run["all300"] <= run["all200"] <= two["both"] + two["browser"], "Clock robustness")
    return result


if __name__ == "__main__":
    data = verify()
    print("Simulated marks on", data["events"], "gestures,", data["pooled"]["n"], "windows")
    print({k: data["pooled"][k]["both"] for k in METHODS})
    print("Survive up to 0.3 seconds on both marks:", data["shifts"]["all300"])
