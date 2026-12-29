"""Check published event counts and the normalized release digest, without private files."""

import hashlib
import json
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIGEST = "ed043bddf65502e2a4daa7eb4efcbf8918e06465f5a1fb1043f4fe923ed06f34"
LABELS = "2c9e582e87b991da2d459fb108a681318c917bc723d8ce7fb16b84a68cf70041"
OUTCOMES = ("product", "shelf", "other")


def require(test, message):
    if not test:
        raise ValueError(message)


def validate_counts(row, keys):
    require(
        set(row) == set(keys) and all(type(n) is int and n >= 0 for n in row.values()),
        "Invalid fields or counts",
    )


def check(data):
    require(
        data["schema"] == "sightline-action-chains/1" and data["labels_sha256"] == LABELS,
        "Different MERL study",
    )
    totals = {
        k: v for k, v in data.items() if k not in {"schema", "labels_sha256", "windows", "excluded_1_30"}
    }
    validate_counts(
        totals, ["participants", "recordings", "inspections", "reaches", "shared", "overlap"]
    )
    require(data["participants"] == 20 and data["recordings"] == 60, "Wrong training split")
    windows = data["windows"]
    require(len(windows) == 5, "Incomplete sensitivity study")
    for w in windows:
        validate_counts(w, ("min", "max", "linked", *OUTCOMES, *("all_" + k for k in OUTCOMES)))
        require(
            w["linked"] == sum(w[k] for k in OUTCOMES) <= data["inspections"]
            and data["reaches"] == sum(w["all_" + k] for k in OUTCOMES)
            and all(w[k] <= w["all_" + k] for k in OUTCOMES),
            "Linked and all-reach counts disagree",
        )
    require(
        [(r["min"], r["max"]) for r in windows] == [(1, 5), (1, 15), (1, 30), (1, 60), (0, 30)],
        "Unexpected frame differences",
    )
    base, shared = windows[2], windows[4]
    lost = data["excluded_1_30"]
    validate_counts(lost, ("other", "overlap", "shared", "late"))
    require(
        lost["shared"] <= data["shared"]
        and lost["overlap"] <= data["overlap"]
        and sum(lost.values()) + base["linked"] == data["inspections"]
        and shared["linked"] == base["linked"] + lost["shared"]
        and windows[3]["linked"] <= base["linked"] + lost["late"],
        "Inconsistent timing exclusions",
    )
    for narrow, wide in [*pairwise(windows[:4]), (base, shared)]:
        require(
            all(
                narrow[k] <= wide[k] for k in ("linked", "product", "shelf", "all_product", "all_shelf")
            ),
            "Relaxing a boundary lost a complete path",
        )


def verify(root=ROOT):
    raw = (root / "docs/action-chains.json").read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(raw).hexdigest() == DIGEST, "Changed action chain summary")
    data = json.loads(raw)
    check(data)
    return {k: data[k] for k in ("recordings", "inspections", "reaches")} | {
        "linked": data["windows"][2]["linked"],
        "allow_shared": data["windows"][4]["linked"],
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
