"""Audit the two public Gaze4HRI ledgers and recount them with standard Python.

Run python -B -S -m scripts.elevation_check [--detail]. Does not read the
protected source material, session receipts or model weights. The two ledgers
use different left/right conventions. Cross-check them before counting.
"""

import json
import math
from collections import Counter
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path

from tools.elevation.design import OPPOSITE, POSES, design

ROOT = Path(__file__).resolve().parents[1]
CUTS = ("gaze", "gaze2", "gaze5")
LOCAL = CUTS + ("pose_only", "shared_pose", "unaligned")
METHODS = ("visible", "lower", "eyes", "head", *LOCAL)
PAIRINGS = (("visible", "head"), ("lower", "eyes"), ("visible", "lower"), ("visible", "eyes"))
LABELS = ("right", "wrong", "unclear")
STATES = ("aligned", "opposed", "variable")
FLAGS = {
    "smallPitch": 82,
    "smallRotation": 103,
    "cameraMoved": 1,
    "cameraAgrees": 150,
    "relativeAgrees": 150,
    "steeperLater": 149,
    "pilot": 3,
    "fallback": 5,
}
PUBLIC = {
    "elevation-turn": "440e1fdf9bc710ecdef9a48233724037b60623b38c788c916fe5732a5cefa0db",
    "elevation": "9bf3c82828ae419675b59a082b1b177df883ea2df3f36a048b3af99c98ec2ae7",
}


def require(ok, error):
    if not ok:
        raise ValueError(f"Elevation mismatch in {error}")


def read(name, root=ROOT):
    raw = (root / "docs" / f"{name}.json").read_bytes().replace(b"\r\n", b"\n")
    require(sha256(raw).hexdigest() == PUBLIC[name], name)
    data = json.loads(raw)
    require(data["schema"] == f"sightline-{name}/1", "schema")
    return data


def check_files(main, turns, root=ROOT):
    for data, key, path in (
        (main, "protocol", "docs/elevation-protocol.md"),
        (main, "masks", "tools/elevation/masks.json"),
        (main, "window", "tools/elevation/window.json"),
        (turns, "protocol", "docs/elevation-turn-protocol.md"),
    ):
        contents = (root / path).read_bytes().replace(b"\r\n", b"\n")
        require(sha256(contents).hexdigest() == data["sha256"][key], path)
    require(main["sha256"]["source"] == turns["sha256"]["source"], "source")
    require(main["receiptAudit"] == {"attempts": 550, "failed": [], "malformed": []}, "receipt audit")
    require(turns["scales"] == [1, 2, 4, 8] and turns["thresholds"] == [0, 2, 5], "settings")
    require(
        turns["originalScaleCheck"] == {"same_values": 386, "failed_pairs": 7}, "repeated predictions"
    )
    for bounds in main["minMedianMax"].values():
        for values in bounds.values():
            require(
                len(values) == 3 and all(math.isfinite(x) for x in values) and sorted(values) == values,
                "bounds",
            )


def choices(row, keys):
    require(set(row) == set(keys) and all(s in OPPOSITE for s in row.values()), "letter")
    first = row["gaze"]
    for k in CUTS[1:]:
        require(row[k] in (first, "U"), "nested cutoffs")
        first = row[k]


def check_pairs(rows, root=ROOT):
    labels = json.loads((root / "tools/elevation/window.json").read_bytes())
    plan = {(v["group"], p): (i == 1, v) for (i, p), v in design().items()}
    require(len(rows) == len(plan) == 150, "sample")
    for r in rows:
        group, pose = r["group"], r["pose"]
        require((group, pose) in plan, "duplicate or unplanned pair")
        pilot, p = plan.pop((group, pose))
        a = r["answer"]
        require(a == p["answer"], "side")
        flags, m = r["flags"], r["methods"]
        require(set(flags) == set(FLAGS) and all(type(v) is bool for v in flags.values()), "flags")
        require(pilot == flags["pilot"], "pilot")
        require(
            set(r)
            == {"group", "pose", "answer", "methods", "flags", "stability"}
            | ({"audit"} if "control" in p else set()),
            "row keys",
        )
        choices(m, METHODS)
        require(m["head"] != "U", "tied head")
        if flags["fallback"]:
            require(all(m[k] == "U" for k in LOCAL), "missing face")
        state = r["stability"]
        require(state in STATES and labels[f"{group}-{pose}"] == state, "window label")
        if state != "variable":
            require((state == "aligned") == (m["head"] == a), "window direction")
        if "control" in p:
            w = r["audit"]
            require(
                set(w) == {"later", "marker", "withinDegree", "same", "swapped", "localSame"},
                "control keys",
            )
            require(
                w["withinDegree"] is True and all(w[k] == v for k, v in p["control"].items()),
                "control plan",
            )
            require(w["same"] in OPPOSITE and w["swapped"] in OPPOSITE, "audit letter")
            choices(w["localSame"], LOCAL)
    require(Counter(k for r in rows for k, v in r["flags"].items() if v) == FLAGS, "subset size")
    require(sum(r["methods"]["head"] == r["answer"] for r in rows) == 122, "head agreement")


def check_turns(rows, turns):
    # Turn inputs are H2 followed by H5, or early then late. Align to the
    # shuffled panels in the other file, including later choices on controls.
    plan = {}
    for r in rows:
        group, pose = r["group"], r["pose"][0] * 2
        plan[group, pose, "25"] = ("changed", r)
        if w := r.get("audit"):
            plan[group, pose, w["marker"][-1] * 2] = ("same", r)
    for key, (i, j), (a, b) in product(
        sorted({r["group"] for r in rows}), combinations("lmr", 2), product("25", repeat=2)
    ):
        plan[key, i + j, a + b] = ("turnSame" if a == b else "turnChanged", None)
    require(len(turns) == len(plan) == 800, "turn count")
    for s in turns:
        require(set(s) == {"group", "poses", "markers", "case", "close", "steady", "calls"}, "turn keys")
        key = (s["group"], s["poses"], s["markers"])
        require(key in plan, "duplicate or unplanned comparison")
        case, r = plan.pop(key)
        require(s["case"] == case and type(s["close"]) is type(s["steady"]) is bool, "control type")
        if case in ("changed", "turnChanged"):
            require(not s["close"], "different markers")
        require(
            len(s["calls"]) == 4
            and all(x in {"AAA", "AAU", "AUU", "BBB", "BBU", "BUU", "XXX", "UUU"} for x in s["calls"]),
            "threshold pattern",
        )
        if r is None:
            continue
        if case == "same":
            w = r["audit"]
            side, m = w["later"], w["localSame"]
            require(s["steady"] and s["close"], "short control")
        else:
            side, m = r["answer"], r["methods"]
            require(s["steady"] != r["flags"]["cameraMoved"], "camera")
            require((s["calls"][0] == "XXX") == r["flags"]["fallback"], "detection")
        for k, v in zip(CUTS, s["calls"][0], strict=True):
            expected = "U" if v in "UX" else side if v == "B" else OPPOSITE[side]
            require(m[k] == expected, "full-resolution local choice")


def result(choice, reference):
    return "unclear" if choice == "U" else "right" if choice == reference else "wrong"


def paired(rows, first, second):
    matrix = Counter(
        (result(r["methods"][first], r["answer"]), result(r["methods"][second], r["answer"]))
        for r in rows
    )
    return {
        "matrix": [[matrix[a, b] for b in LABELS] for a in LABELS],
        "both": matrix["right", "right"],
        "gain": sum(matrix["right", z] for z in LABELS[1:]),
        "loss": sum(matrix[z, "right"] for z in LABELS[1:]),
        "neither": sum(matrix[x, y] for x, y in product(LABELS[1:], repeat=2)),
    }


def breakdown(rows):
    yield "all", rows
    for p in POSES:
        yield p, [r for r in rows if r["pose"] == p]
    for side in "AB":
        yield side, [r for r in rows if r["answer"] == side]
    for group in ("agrees", "opposes"):
        yield group, [r for r in rows if (r["methods"]["head"] == r["answer"]) == (group == "agrees")]
    for k in ("smallPitch", "smallRotation", "pilot", "fallback", "cameraMoved"):
        include = k.startswith("small")
        yield k if include else "omit_" + k, [r for r in rows if r["flags"][k] == include]
    for state in STATES:
        yield state, [r for r in rows if r["stability"] == state]


def count(rows):
    data = dict(pairs=len(rows), people=len({r["group"] for r in rows}))
    for key in METHODS:
        outputs = Counter(result(r["methods"][key], r["answer"]) for r in rows)
        data[key] = [outputs[z] for z in LABELS]
    return data


def controls(rows):
    selected = [r for r in rows if "audit" in r]
    stability = Counter()
    side_counts = {}
    correctness = Counter()
    for r in selected:
        x = r["methods"]["visible"]
        y = OPPOSITE[r["audit"]["swapped"]]
        if "U" in (x, y):
            stability["two_unclear" if x == y else "one_unclear"] += 1
        else:
            stability["same_picture" if x == y else "other_picture"] += 1
        correctness[result(x, r["answer"]), result(y, r["answer"])] += 1
    for k in ("same", *LOCAL):
        tally = Counter()
        for r in selected:
            q = r["audit"]
            answer = q["same"] if k == "same" else q["localSame"][k]
            tally[answer] += 1
            tally["later"] += int(answer == q["later"])
        side_counts[k] = [tally[z] for z in ("A", "B", "U", "later")]
    return dict(
        stability=dict(stability),
        swapped=[[correctness[a, b] for b in LABELS] for a in LABELS],
        same=side_counts,
        withinDegree=sum(r["audit"]["withinDegree"] for r in selected),
    )


def turn_tallies(rows):
    """Separate a failed crop from a withheld, but available, comparison."""
    groups = {}
    for r in rows:
        case = r["case"]
        labels = [case]
        if case.startswith("turn"):
            labels.append(case + "_" + r["poses"])
            if r["steady"]:
                labels.append(case + "_steady")
            if r["close"]:
                labels.append(case + "_close")
                if r["steady"]:
                    labels.append(case + "_steady_close")
        for k in labels:
            groups.setdefault(k, []).append(r)
    out = {}
    for name, group in groups.items():
        metrics = {}
        for i, scale in enumerate((1, 2, 4, 8)):
            for j, cut in enumerate((0, 2, 5)):
                tally = Counter()
                updates = Counter()
                people = set()
                for r in group:
                    a, b = r["markers"]
                    outcomes = []
                    for t in (0, i):
                        letter = r["calls"][t][j]
                        if letter in "AB":
                            if a == b:
                                letter = "direction"
                            elif (letter == "A" and a > b) or (letter == "B" and b > a):
                                letter = "right"
                            else:
                                letter = "wrong"
                        outcomes.append(letter)
                    before, after = outcomes
                    tally[after] += 1
                    if after == "direction":
                        people.add(r["group"])
                    if i:
                        updates[before + "-" + after] += 1
                metrics[f"{scale}/{cut}"] = dict(
                    pairs=len(group),
                    people=len({r["group"] for r in group}),
                    counts=dict(tally),
                    peopleWithDirection=len(people),
                    transitions=dict(updates),
                )
        out[name] = metrics
    return out


def recount(root=ROOT):
    main = read("elevation", root)
    turns = read("elevation-turn", root)
    check_files(main, turns, root)
    rows = main["rows"]
    check_pairs(rows, root)
    check_turns(rows, turns["rows"])
    return {
        "counts": {k: count(v) for k, v in breakdown(rows)},
        "contrasts": {x + "-" + y: paired(rows, x, y) for x, y in PAIRINGS},
        "controls": controls(rows),
        "turns": turn_tallies(turns["rows"]),
    }


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--detail", action="store_true", help="Print all crossover and threshold counts."
    )
    detail = parser.parse_args().detail
    data = recount()
    if detail:
        print(json.dumps(data, indent=2))
        return
    print("150 marker changes, 550 first answers, 800 local comparisons at 4 scales.")
    print("Correct, opposite, unclear including failures")
    for k in METHODS:
        print(f"{k:>13}", *data["counts"]["all"][k])
    print("Same marker (A, B, unclear, selected later)", data["controls"]["same"]["same"])
    for k in ("same", "turnSame", "turnSame_close", "turnSame_steady_close"):
        r = data["turns"][k]["1/2"]
        n = r["counts"].get("direction", 0)
        print(
            f"2 degrees, {k}: {n}/{r['pairs']} chose a side, {r['peopleWithDirection']}/{r['people']} people"
        )


if __name__ == "__main__":
    main()
