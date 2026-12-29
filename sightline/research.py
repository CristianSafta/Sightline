"""Read only the reviewed aggregate results. Source images stay outside the app."""

from __future__ import annotations

import json
from pathlib import Path


def validate_strata(data, baseline, followup):
    for name, aggregate in (
        ("flow", baseline["joint"]),
        ("control", baseline["joint_control"]),
        ("detector", followup["joint"]),
    ):
        groups = data["strata"][name]
        for field in ("answered", "astra_correct", "gaze_correct"):
            if (
                groups["all"][field] != aggregate[field]
                or groups["on"][field] + groups["off"][field] != aggregate[field]
            ):
                raise ValueError("Mismatched paired target counts.")
        if groups["all"]["difference_ci"] != aggregate["difference_ci"]:
            raise ValueError("Mismatched participant resampling.")
        for part in groups.values():
            if (
                part["both_correct"] + part["astra_only"] != part["astra_correct"]
                or part["both_correct"] + part["gaze_only"] != part["gaze_correct"]
                or part["astra_correct"] + part["gaze_only"] + part["both_wrong"] != part["answered"]
                or not 1 <= part["contributing_participants"] <= baseline["participants"]
                or not 0 < part["valid_draws"] <= data["draws"]
            ):
                raise ValueError("Inconsistent shared-answer evidence.")
    for name, scores in (
        ("astra", baseline["astra"]),
        ("flow", baseline["gaze"]),
        ("detector", followup["gaze"]),
    ):
        known = data["predictions"][name]
        if any(
            group["cell"] + group["off"] + group["unknown"] != group["total"] or min(group.values()) < 0
            for group in known.values()
        ):
            raise ValueError("Inconsistent prediction totals.")
        if any(
            known["labelled"][k] + known["unlabelled"][k] != known["all"][k]
            for k in ("total", "cell", "off", "unknown")
        ):
            raise ValueError("Inconsistent unlabelled subset.")
        if (
            known["all"]["total"] != baseline["sampled"]
            or known["labelled"]["total"] != baseline["images"]
            or known["labelled"]["unknown"] != baseline["images"] - scores["answered"]
            or known["labelled"]["off"]
            != scores["correct"]
            - scores["on_correct"]
            + scores["answered"]
            - scores["bay"]
            - scores["false_shelf"]
        ):
            raise ValueError("Predictions refer to a different study.")


def transfer(root: Path) -> dict:
    docs = root / "docs"

    def read(stem):
        return json.loads((docs / f"{stem}.json").read_bytes())

    original = read("retail-sequences")
    gaze = read("cross-store")
    detected = read("detector-results")
    followup = read("detected-gaze")
    if any(
        gaze[k] != followup[k]
        for k in (
            "images",
            "participants",
            "sampled",
            "sessions",
            "no_label",
            "astra",
            "annotated_head",
            "device",
            "majority_count",
        )
    ):
        raise ValueError("Moving shopper results refer to different evaluation sets.")
    if (
        original["head_index_sha256"] != detected["profile"]["heads"]
        or {**detected["profile"], "tracker": detected["tracker"]} != followup["detector"]
        or original["all"]["scored"] != detected["all"]["overall"]["scored"]
        or gaze["gaze"]["correct"] + followup["change"]["net_correct"] != followup["gaze"]["correct"]
    ):
        raise ValueError("Inconsistent tracking study inputs or counts.")
    diagnostics = read("sequence-diagnostics")
    validate_strata(diagnostics, gaze, followup)
    return {
        "diagnostics": diagnostics,
        "tracking": original,
        "transfer": gaze,
        "detector": detected,
        "updated": followup,
    }
