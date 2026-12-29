"""Check the head-box pilot from public counts and synthetic examples. No model or photo cache needed."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np

from scripts.archives import SURVEY_RESULTS, digest

PLAN = "b70d4c3a6b5263f0796d56f70a8671da4f7bd801a1888c8465999b0aafe17459"
RESULTS = "2ba4cf38e06c34a4e37b64712be72b751df89ada3c11702b3191543fbdb3e7dd"
GROUPS = ("pilot", "camera0", "camera1", "synthetic", "demo", "subtle")


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def pair_interval(histogram, total):
    """Resample whole pairs from anonymous counts of participants contributing 0, 1 or 2 hits."""
    counts = np.asarray(histogram)
    require(
        counts.shape == (3,)
        and counts.dtype.kind in "iu"
        and (counts >= 0).all()
        and counts.sum() == 30,
        "Expected 30 participant pairs.",
    )
    values = np.repeat([0, 1, 2], counts)
    require(values.sum() == total, "Pair counts disagree with the photo total.")
    draws = np.random.default_rng(712301).choice(values, (10_000, 30))
    return np.quantile(draws.sum(axis=1) / 60, [0.025, 0.975]).round(6).tolist()


def check_counts(row):
    n = row["n"]
    counts = row["multiplicity"]
    require(
        sum(counts.values()) == n == row["zero"] + row["one"] + row["multiple"]
        and row["zero"] == counts.get("0", 0)
        and row["one"] == counts.get("1", 0)
        and row["any_hit"] == row["singleton_hits"] + row["multiple_any_hit"]
        and row["any_positive"] == row["one"] - row["singleton_disjoint"] + row["multiple_any_positive"]
        and row["any_hit"] <= row["any_positive"] <= n - row["zero"],
        "Inconsistent detector counts.",
    )
    p = row["paired"]
    require(
        row["archived_reference_agreements"] == n
        and p["n"] == row["suggestible"] <= row["one"]
        and row["suggestible_hits"] <= min(row["singleton_hits"], p["n"]),
        "Incorrect suggestion or reference count.",
    )
    r, s = p["reference"], p["suggested"]
    for size, arm in [(n, row["reference_all"]), (p["n"], r), (p["n"], s)]:
        require(
            sum(arm["all_photo_decisions"].values()) == size
            and arm["answered"] + arm["withheld"] == arm["scored"] <= size
            and arm["answered"] == arm["correct"] + arm["wrong"]
            and arm["false_shelf"] <= arm["off_targets"],
            "Inconsistent gaze counts.",
        )
    require(
        r["scored"] == s["scored"]
        and p["shared_answered"] == r["answered"] - p["scored_changed_to_unknown"]
        and p["shared_answered"] == s["answered"] - p["scored_changed_from_unknown"]
        and s["correct"] - r["correct"] == p["scored_gained_hits"] - p["scored_lost_hits"]
        and p["scored_same_including_unknown"]
        == p["shared_same"] + r["withheld"] - p["scored_changed_from_unknown"],
        "Inconsistent paired answers.",
    )


def check_totals(total, first, second):
    """Reconcile counts across cameras or films. Quantiles cannot be added."""
    for key, value in total.items():
        if type(value) is int:
            require(value == first[key] + second[key], f"Views disagree on {key}.")
        elif key in ("all_photo_decisions", "multiplicity"):
            require(
                Counter(value) == Counter(first[key]) + Counter(second[key]), "Views disagree on counts."
            )
        elif isinstance(value, dict):
            check_totals(value, first[key], second[key])


def check_synthetic(root, report):
    rows = report["synthetic_records"]
    require(len(rows) == 12, "Expected 12 synthetic predictions.")
    for sid, folder in [("demo", root / "demo"), ("subtle", root / "demo/subtle")]:
        cases = json.loads((root / "demo/stills" / f"{sid}.json").read_bytes())["cases"]
        script = json.loads((folder / "scene.json").read_text(encoding="utf-8-sig"))["labels"]
        examples = [o for o in rows if o["film"] == sid]
        for o, case in zip(examples, cases, strict=True):
            truth = next(r["zone"] for r in script if r["start_ms"] <= case["ms"] < r["end_ms"])
            require(
                (o["ms"], o["truth"], o["reference"], o["reference_box"])
                == (case["ms"], truth, case["gaze"]["zone"], case["head"]),
                "Changed synthetic reference.",
            )
            a = np.array(case["head"])
            (b,) = np.asarray(o["boxes"])
            intersection = np.prod(np.maximum(0, np.minimum(a[2:], b[2:]) - np.maximum(a[:2], b[:2])))
            union = np.prod(a[2:] - a[:2]) + np.prod(b[2:] - b[:2]) - intersection
            require(abs(o["iou"][0] - intersection / union) < 1e-10, "Changed synthetic overlap.")
        require(
            sum(o["iou"][0] > 0.5 for o in examples) == report[sid]["singleton_hits"], "Hit mismatch."
        )
        for arm in ["reference", "suggested"]:
            result = report[sid]["paired"][arm]
            scored = [o for o in examples if o["truth"] != "unknown"]
            require(
                result["all_photo_decisions"] == Counter(o[arm] for o in examples)
                and result["correct"] == sum(o[arm] == o["truth"] for o in scored)
                and result["wrong"] == sum(o[arm] not in ("unknown", o["truth"]) for o in scored),
                "Incorrect synthetic score.",
            )


def verify(root: Path):
    docs = root / "docs"
    plan = (docs / "placement-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    report = json.loads((docs / "placement-results.json").read_bytes())
    require(
        hashlib.sha256(plan).hexdigest() == PLAN == report["protocol_sha256"], "Changed placement plan."
    )
    survey = json.loads((docs / "survey-results.json").read_bytes())
    require(digest(survey) == SURVEY_RESULTS, "Changed original survey scores.")
    for key in GROUPS:
        check_counts(report[key])
    check_totals(report["pilot"], report["camera0"], report["camera1"])
    check_totals(report["synthetic"], report["demo"], report["subtle"])
    for key, before in zip(
        GROUPS[:3], [survey["scores"]["all"], *survey["scores"]["cameras"]], strict=True
    ):
        arm = report[key]["reference_all"]
        require(
            arm["scored"] == before["local"]["n"]
            and all(
                v == before["local"][k]
                for k, v in arm.items()
                if k not in {"scored", "all_photo_decisions"}
            ),
            "Reference arm disagrees with the frozen survey.",
        )
    for key, item in report["pairs"].items():
        expected = pair_interval(item["people_with_0_1_2"], report["pilot"][key])
        require(item["rate_ci"] == expected, "Incorrect paired interval.")
    check_synthetic(root, report)
    require(digest(report) == RESULTS, "Changed frozen placement results.")
    return report


if __name__ == "__main__":
    print("Verified", verify(Path(__file__).resolve().parents[1])["pilot"]["n"], "pilot photo counts.")
