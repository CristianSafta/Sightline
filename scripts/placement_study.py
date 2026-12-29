"""Reproduce the local head-box pilot in memory from frozen survey JPEGs and synthetic stills.

Run with SIGHTLINE_DEVICE=intel-gpu and python -m scripts.placement_study.
This never prepares a survey, updates an archive, or saves per-photo retail data.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections import Counter, defaultdict
from dataclasses import dataclass

import numpy as np
from pydantic import ValidationError

from scripts import paired, photo_examples, survey_score, survey_study
from scripts.archives import ROOT, digest
from scripts.placement_score import GROUPS, PLAN, verify
from scripts.survey_score import require
from sightline import examples, photos
from sightline.contracts import Box, Layout
from sightline.demo import read_demo
from sightline.gaze import detector
from sightline.gaze.estimate import MIN_SCORE
from sightline.geometry import zone_at


@dataclass
class Input:
    group: str
    identifier: int  # synthetic time or in-memory retail pair code
    rgb: np.ndarray
    layout: Layout
    truth: str
    archived: str
    version: str


def inputs():
    require(os.environ.get("SIGHTLINE_DEVICE") == "intel-gpu", "Intel GPU required.")
    require(detector.MIN_DETECTION == 0.4 and MIN_SCORE == 0.14, "Changed thresholds.")
    require(paired.SEED == 712301, "Changed sample seed.")
    demo = ROOT / "demo"
    stills = []
    for key, count in [("demo", 8), ("subtle", 4)]:
        require(photo_examples.verify(demo, key) == count, "Changed stills.")
        _, clip, _, reference = read_demo(examples.source_path(demo, key))
        for row in json.loads((demo / "stills" / (key + ".json")).read_bytes())["cases"]:
            at = row["ms"]
            jpeg = examples.picture_path(demo, key, at).read_bytes()
            layout, rgb, *_ = photo_examples.inputs(clip, at, jpeg, row["head"])
            truth = reference[clip.times_ms().index(at)]
            stills.append(
                Input(key, at, rgb, layout, truth, row["gaze"]["zone"], row["gaze"]["version"])
            )
    saved = survey_score.verify(ROOT)
    archive = json.loads((ROOT / "docs" / "survey-choices.json").read_bytes())
    aggregate = survey_study.make(survey_study.panel(), archive, *paired.pilot_choices())
    require(
        aggregate == json.loads((ROOT / "docs" / "survey-results.json").read_bytes()), "Pilot mismatch."
    )
    panel = []
    digest = hashlib.sha256()
    for item, saved_zone in zip(survey_study.files(), archive["local"]["choices"], strict=True):
        _, row, layout, rgb, _, jpeg, png, prompt = item
        for content in (jpeg, png, prompt.encode()):
            digest.update(hashlib.sha256(content).digest())
        require(layout.head == row.head, "Wrong retail head.")
        panel.append(
            Input(
                f"camera{row.camera}",
                row.subject,
                rgb,
                layout,
                zone_at(layout, *row.target),
                saved_zone,
                archive["local"]["version"],
            )
        )
    require(digest.hexdigest() == archive["input_sha256"], "Changed normalized survey inputs.")
    require(len(panel) == 60 and len(stills) == 12, "Incorrect sample.")
    pairs = {(r.identifier, r.group) for r in panel}
    require(len(pairs) == 60 and len({r.identifier for r in panel}) == 30, "Changed pair structure.")
    require(Counter(r.group for r in panel) == {"camera0": 30, "camera1": 30}, "Changed cameras.")
    require(all(r.rgb.shape == (720, 1280, 3) for r in panel + stills), "Unexpected JPEG size.")
    print(
        "Verified 12 synthetic stills, 60 normalized pilot inputs, 30 pairs and frozen records.",
        flush=True,
    )
    return stills, panel, saved


@dataclass
class Trial:
    photo: Input
    boxes: list[Box]
    ious: list[float]
    elapsed_ms: float
    reference: str
    suggested: str | None


def single(layout: Layout, boxes: list[Box]) -> Layout | None:
    """One raw candidate is necessary even when only one of several boxes fits Layout."""
    if len(boxes) != 1:
        return None
    try:
        return Layout.model_validate(layout.model_dump() | {"head": boxes[0]})
    except ValidationError:
        return None


def measure(model, photo: Input) -> Trial:
    rgb = photo.rgb
    before = photos._digest(rgb)
    start = time.perf_counter_ns()
    boxes = model.predict(rgb)
    ms = (time.perf_counter_ns() - start) / 1e6
    layout = single(photo.layout, boxes)
    alt = photos._gaze(rgb, layout) if layout is not None else None
    ref = photos._gaze(rgb, photo.layout)
    require("Intel GPU" in ref.version and ref.version == photo.version, "Changed Gaze-LLE version.")
    require(alt is None or alt.version == ref.version, "Mismatched model versions.")
    require(before == photos._digest(rgb), "Inference altered pixels.")
    ious = [detector.overlap(box, photo.layout.head) for box in boxes]
    return Trial(photo, boxes, ious, ms, ref.zone, alt.zone if alt is not None else None)


def distribution(values):
    if not values:
        return None
    labels = ["min", "q25", "median", "q75", "p95", "max"]
    return dict(
        zip(labels, np.quantile(values, [0, 0.25, 0.5, 0.75, 0.95, 1]).round(6).tolist(), strict=True)
    )


def count_outcomes(trials: list[Trial], arm: str) -> dict:
    guesses = [getattr(o, arm) for o in trials]
    valid = [(o.photo.truth, getattr(o, arm)) for o in trials if o.photo.truth != "unknown"]
    hits = sum(y == p for y, p in valid)
    answered = sum(p != "unknown" for _, p in valid)
    return dict(
        all_photo_decisions=dict(sorted(Counter(guesses).items())),
        scored=len(valid),
        answered=answered,
        correct=hits,
        wrong=answered - hits,
        withheld=len(valid) - answered,
        off_targets=sum(y == "off" for y, _ in valid),
        false_shelf=sum(y == "off" and p not in {"off", "unknown"} for y, p in valid),
        on_correct=sum(y != "off" and p == y for y, p in valid),
    )


def scores(trials: list[Trial]) -> dict:
    one = [o for o in trials if len(o.boxes) == 1]
    multi = [o for o in trials if len(o.boxes) > 1]
    allowed = [o for o in trials if o.suggested is not None]
    all_best = [max(o.ious) for o in trials if o.ious]
    eligible = [o for o in allowed if o.photo.truth != "unknown"]
    shared = [o for o in eligible if "unknown" not in (o.reference, o.suggested)]
    return dict(
        n=len(trials),
        zero=len(trials) - len(one) - len(multi),
        one=len(one),
        multiple=len(multi),
        multiplicity=dict(sorted(Counter(str(len(o.boxes)) for o in trials).items())),
        singleton_hits=sum(o.ious[0] > 0.50 for o in one),
        singleton_disjoint=sum(o.ious[0] == 0 for o in one),
        suggestible=len(allowed),
        suggestible_hits=sum(o.ious[0] > 0.50 for o in allowed),
        suggestible_disjoint=sum(o.ious[0] == 0 for o in allowed),
        any_positive=sum(v > 0 for v in all_best),
        any_hit=sum(v > 0.50 for v in all_best),
        multiple_any_positive=sum(max(o.ious) > 0 for o in multi),
        multiple_any_hit=sum(max(o.ious) > 0.50 for o in multi),
        multiple_includes_disjoint=sum(min(o.ious) == 0 for o in multi),
        iou_singleton=distribution([o.ious[0] for o in one]),
        iou_best_if_nonempty=distribution(all_best),
        detection_ms=distribution([o.elapsed_ms for o in trials]),
        archived_reference_agreements=sum(o.reference == o.photo.archived for o in trials),
        reference_all=count_outcomes(trials, "reference"),
        paired=dict(
            n=len(allowed),
            reference=count_outcomes(allowed, "reference"),
            suggested=count_outcomes(allowed, "suggested"),
            same_including_unknown=sum(o.reference == o.suggested for o in allowed),
            scored_same_including_unknown=sum(o.reference == o.suggested for o in eligible),
            scored_changed_to_unknown=sum(
                o.reference != "unknown" and o.suggested == "unknown" for o in eligible
            ),
            scored_changed_from_unknown=sum(
                o.reference == "unknown" and o.suggested != "unknown" for o in eligible
            ),
            scored_gained_hits=sum(o.reference != o.photo.truth == o.suggested for o in eligible),
            scored_lost_hits=sum(o.suggested != o.photo.truth == o.reference for o in eligible),
            shared_answered=len(shared),
            shared_same=sum(o.reference == o.suggested for o in shared),
            shared_reference_correct=sum(o.reference == o.photo.truth for o in shared),
            shared_suggested_correct=sum(o.suggested == o.photo.truth for o in shared),
        ),
    )


def pair_summary(trials: list[Trial]) -> dict:
    pairs = defaultdict(list)
    for o in trials:
        pairs[o.photo.identifier].append(o)
    totals = np.array(
        [
            [
                sum(o.suggested is not None for o in pair),
                sum(o.suggested is not None and o.ious[0] > 0.5 for o in pair),
            ]
            for _, pair in sorted(pairs.items())
        ]
    )
    draws = np.random.default_rng(712301).integers(30, size=(10_000, 30))
    intervals = np.quantile(totals[draws].sum(axis=1) / 60, [0.025, 0.975], axis=0)
    return {
        name: {
            "people_with_0_1_2": np.bincount(totals[:, k], minlength=3).tolist(),
            "rate_ci": intervals[:, k].round(6).tolist(),
        }
        for k, name in enumerate(["suggestible", "suggestible_hits"])
    }


def replay():
    stills, panel, saved = inputs()
    model = detector.get_detector()
    require(isinstance(model, detector.IntelDetector), "Detector device mismatch.")
    model.predict(np.zeros_like(stills[0].rgb))
    print("Intel GPU detector warmed. Starting fixed sample.", flush=True)
    synth = [measure(model, p) for p in stills]
    retail = [measure(model, p) for p in panel]
    result = dict(
        protocol_sha256=PLAN,
        detector_sha256=detector.MODEL.sha256,
        local_gaze=panel[0].version,
        synthetic=scores(synth),
        pilot=scores(retail),
        pairs=pair_summary(retail),
        synthetic_records=[
            dict(
                film=o.photo.group,
                ms=o.photo.identifier,
                reference_box=o.photo.layout.head,
                boxes=o.boxes,
                iou=o.ious,
                truth=o.photo.truth,
                reference=o.reference,
                suggested=o.suggested,
            )
            for o in synth
        ],
    )
    for name in ["demo", "subtle", "camera0", "camera1"]:
        result[name] = scores([o for o in synth + retail if o.photo.group == name])
    for group, archived in [
        ("pilot", saved["all"]["local"]),
        ("camera0", saved["cameras"][0]["local"]),
        ("camera1", saved["cameras"][1]["local"]),
    ]:
        check = result[group]
        observed = check["reference_all"]
        check["matches_frozen_counts"] = all(
            observed[k] == archived[k]
            for k in (
                "answered",
                "correct",
                "wrong",
                "withheld",
                "off_targets",
                "false_shelf",
                "on_correct",
            )
        )
    return result


def run():
    prior = verify(ROOT)
    current = replay()
    for key in GROUPS:
        current[key].pop("detection_ms")
        prior[key].pop("detection_ms")
    require(digest(current) == digest(prior), "Non-timing results changed. Check inputs and device.")
    print("Reproduced the frozen non-timing results on 72 photos. Existing records preserved.")


if __name__ == "__main__":
    run()
