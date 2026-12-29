"""Recount the published turns without third-party modules or any private inputs."""

import argparse
import json
import math
from collections import Counter
from hashlib import sha256
from pathlib import Path

from scripts.elevation_check import read
from tools.turn_pairs import design as d
from tools.turn_pairs import score as s
from tools.turn_pairs.calibration import verify as verify_calibration
from tools.turn_pairs.score import require

ROOT = Path(__file__).resolve().parents[1]
DIGEST = "1cb791bfbea38c13464f3fe9efa23421b96b4b30168055b2f2d52957f17745ce"
LOCK = "efbfbfff491a79e9984c5299c0538f0cc3219884ec357ab61285522638aeb675"
LOCAL_SIZES = {
    "earlierConflict": (40, 27),
    "earlierBothConflict": (37, 26),
    "earlierStrongConflict": (23, 19),
    "headRelativeReversal": (2, 2),
    "screenA": (150, 50),
    "screenB": (150, 50),
    "close": (242, 50),
    "closeSteady": (84, 34),
}


def rows_ok(records, receipts):
    d.balance()
    plan = {(g, p): (left, extra) for g, p, left, extra in d.plan()}
    unavailable = set()
    letters = Counter()
    for r in records:
        require(set(r) == {"group", "poses", "earlierLeft", "geometry", "answers"}, "Unexpected keys")
        key = r["group"], r["poses"]
        require(key in plan, "Unknown or repeated block")
        left, extra = plan.pop(key)
        require(r["earlierLeft"] is left, "Screen side does not match assignment")
        geometry = r["geometry"]
        require(
            set(geometry)
            == {
                "head",
                "cameraHead",
                "close",
                "steady",
                "longer",
                "earlierBothOverOne",
                "headRelativeFlip",
            },
            "Unrecognized flag",
        )
        for n in ("head", "cameraHead"):
            require(
                len(geometry[n]) == 4 and set(geometry[n]) <= set("AB"), "Invalid measured direction"
            )
        for n in ("steady", "close"):
            require(
                type(geometry[n]) is list
                and len(geometry[n]) == 4
                and all(type(v) is bool for v in geometry[n]),
                "Malformed flags",
            )
        for n in ("longer", "earlierBothOverOne", "headRelativeFlip"):
            require(type(geometry[n]) is bool, "Flag must be boolean")
        if geometry["earlierBothOverOne"]:
            require(geometry["head"][2] == geometry["cameraHead"][2] == "B", "Conflicting tilt criteria")
        require(set(r["answers"]) == set(d.MODES if extra else ["visible"]), "Wrong conditions")
        for mode, trial in r["answers"].items():
            s.classify(trial)
            letters.update(trial)
            for i, value in enumerate(trial):
                if value == "X":
                    unavailable.add(("-".join((*key, d.EDGES[i])), mode))
    require(not plan and letters.total() == d.TRIALS, "Incomplete panel")
    require(
        set(receipts) == {"presentations", "letters", "failed"}
        and receipts["presentations"] == d.TRIALS,
        "Receipt keys",
    )
    require(receipts["letters"] == dict(letters), "Presentation counts")
    for name, mode, error in receipts["failed"]:
        require(
            (name, mode) in unavailable and error in ("format", "presentation"), "Undocumented failure"
        )
        unavailable.remove((name, mode))
    require(not unavailable, "Missing failure reason")
    require(sum(r["geometry"]["longer"] for r in records) == 149, "Timing")


def validate(study, local):
    records = study["rows"]
    rows_ok(records, study["audit"])
    rows = s.assemble(records, local)
    n = {k: (v["pairs"], v["people"]) for k, v in s.edge_tallies(rows, "head").items()}
    require(n == LOCAL_SIZES, "Conflict or screen groups differ")
    lengths = {k: len(group) for k, group in s.block_groups(rows)}
    require(
        lengths
        == {"all": 150, "ml": 50, "lr": 50, "mr": 50, "close": 107, "steady": 52, "closeSteady": 37},
        "Wrong group sizes",
    )
    require(len({r["group"] for r in rows if len(r["answers"]) > 1}) == 24, "Detail sample")
    for key, values in study["timing"].items():
        if key in ("signedPitchResidual", "steadyLaterMinusEarlier"):
            require(math.isfinite(values), "Timing summary")
        else:
            require(
                len(values) == 3 and all(math.isfinite(v) for v in values) and sorted(values) == values,
                "Timing range",
            )
    for k, a, b, c in (
        ("head", 196, 48, 0),
        ("intel0", 225, 82, 0),
        ("intel2", 161, 32, 18),
        ("intel5", 71, 6, 6),
    ):
        raw = s.tally(rows, k)
        require(
            (raw["changes"]["right"], raw["states"]["both"], raw["strict"]) == (a, b, c),
            "Previous baseline",
        )
    return rows


def read_rows(root=ROOT):
    path = root / "docs"
    data = (path / "turn-pairs.json").read_bytes().replace(b"\r\n", b"\n")
    require(sha256(data).hexdigest() == DIGEST, "Different cross-pose ledger")
    study = json.loads(data)
    require(
        study["schema"] == "sightline-turn-pairs/1" and study["model"] == "gpt-6.3-astra",
        "Different study",
    )
    plan = (path / "turn-pairs-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    require(sha256(plan).hexdigest() == study["sha256"]["protocol"] == LOCK, "Protocol")
    source = read("elevation-turn", root)
    require(source["sha256"]["source"] == study["sha256"]["source"], "Different source")
    verify_calibration(root)
    return validate(study, source["rows"])


def summarize(rows):
    subset = [r for r in rows if "eyes" in r["answers"]]
    return dict(
        legend=dict(
            changes="Correct, opposite, explicitly unclear and failed. Only the two marker changes have a correct side.",
            byMarker="22,25,52,55 in chronological order. A earlier, B later, U explicitly unclear, X failed.",
            edges="Counts in order correct, opposite, U, X for changes or earlier, later, U, X for controls.",
            delays="Later H5 down rows. Earlier H5 across columns. Order correct, opposite, U, X.",
            transitions="First method down rows, second across columns. Same order as edges. Block states both, reverse, sameSide, incomplete. Binary outcomes yes then no.",
            denominators="Signed and gap are count differences. Divide by twice the number of blocks to obtain rates.",
        ),
        groups={name: {k: s.tally(group, k) for k in s.BASE} for name, group in s.block_groups(rows)},
        edges={k: s.edge_tallies(rows, k) for k in s.BASE},
        matches={k: s.delays(rows, k) for k in s.BASE},
        detail={k: s.tally(subset, k) for k in s.SUBSET},
        transitions={
            a + "-" + b: s.transitions(group, a, b)
            for group, a, b in (
                (rows, "visible", "head"),
                (rows, "visible", "intel2"),
                (subset, "lower", "eyes"),
                (subset, "visible", "quarter"),
                (subset, "visible", "eighth"),
                (subset, "intel2", "quarter2"),
                (subset, "intel2", "eighth2"),
            )
        },
    )


def recount(root=ROOT):
    return summarize(read_rows(root))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--detail", action="store_true")
    args = parser.parse_args()
    data = recount()
    if args.detail:
        print(json.dumps(data, indent=2))
        return
    for group in [data["groups"]["all"], data["detail"]]:
        print("Method           Blocks  Both  Strict    Right  Opposite  Unclear  Failed  Control calls")
        for k, row in group.items():
            c = row["changes"]
            print(
                f"{k:16}{row['blocks']:7}{row['states']['both']:6}{row['strict']:8} "
                f"{c['right']:8}{c['opposite']:10}{c['unclear']:9}{c['failed']:8}{row['same']['direction']:15}"
            )


if __name__ == "__main__":
    main()
