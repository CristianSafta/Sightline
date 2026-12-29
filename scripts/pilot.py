"""Score paired complete exports on one held-out shelf without reopening media.

The synthetic practice path can run without weights or credentials. Only
aggregates are written. See docs/pilot.md for the protocol and limitations.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

import numpy as np
from pydantic import Field

from sightline.app import ROOT
from sightline.astra.evidence import MAX_SKEW_MS
from sightline.astra.protocol import MODEL as ASTRA_MODEL
from sightline.contracts import Analysis, Clip, Layout, Record
from sightline.cues import SCHEMA as CUE_SCHEMA
from sightline.demo import install_demo
from sightline.export import export_run
from sightline.gaze.provider import MODEL as GAZE_MODEL
from sightline.sensitivity import _PROFILE_FIELDS
from sightline.storage import Store

SEED = 261225
DRAWS = 10_000
LEVELS = ("zone", "row", "column", "bay")
ARMS = ("baseline", "candidate")


class Pair(Record):
    participant: str = Field(pattern=r"^p[0-9]{2,4}$")
    condition: Literal["turn", "steady", "occlusion"]
    baseline: str
    candidate: str


class Plan(Record):
    level: Literal["zone", "row", "column", "bay"]
    clips: list[Pair] = Field(min_length=1, max_length=1200)


def cell(id: str, level: str):
    if id in ("off", "unknown"):
        return id
    return {"zone": id, "row": id[0], "column": id[1], "bay": "bay"}[level]


@dataclass(frozen=True)
class Sample:
    group: str
    condition: str
    duration: int
    reference: str
    baseline: str
    candidate: str


def denominator(num, den):
    return round(float(num) / den, 6) if den else None


def check_exports(a: dict, b: dict):
    if (
        not a.get("id")
        or not a.get("media", {}).get("digest")
        or a.get("cue_review") != b.get("cue_review")
        or any(
            a[k] != b[k]
            for k in ("id", "media", "layout", "windows", "reference", "reference_kind", "revision")
        )
    ):
        raise ValueError("Use two exports of the same study, media, layout and reference revision.")
    if a["schema"] != "sightline/1" or b["schema"] != "sightline/1" or a["run"]["id"] == b["run"]["id"]:
        raise ValueError("Expected two different completed exports in sightline/1 format.")
    clip = Clip(Path("unused"), a["media"]["duration_ms"], Layout.model_validate(a["layout"]))
    if not 1000 <= clip.duration_ms <= 45_000 or [tuple(w) for w in a["windows"]] != clip.windows():
        raise ValueError("Invalid sample boundaries.")
    if len(a["reference"]) != len(clip.windows()) or set(a["reference"]) - {
        *clip.layout.zones,
        "off",
        "unknown",
    }:
        raise ValueError("Review all samples, including unclear intervals, before evaluating the pilot.")
    if not set(a["reference"]) - {"unknown"}:
        raise ValueError("A pilot clip needs scorable targets.")
    records = []
    for study in (a, b):
        run = study["run"]
        if run["study_id"] != study["id"] or run["status"] != "done":
            raise ValueError("Incomplete or mismatched analysis.")
        result = Analysis.model_validate(run["result"]).check(clip)
        records.append(result)
    return clip, records


def check_trial(a: dict, b: dict, results: list[Analysis], clip: Clip):
    """Check evidence available in direct exports. This cannot authenticate a file."""
    if a["reference_kind"] != "review" or a["media"]["demo"]:
        raise ValueError("Keep synthetic demos separate from the participant pilot.")
    for study in (a, b):
        run = study["run"]
        revisions = (
            study["revision"],
            study.get("first_enqueue_revision"),
            run.get("reference_revision_at_enqueue"),
        )
        if (
            any(type(n) is not int or n < 1 for n in revisions)
            or len(set(revisions)) != 1
            or run.get("reference_complete_at_enqueue") is not True
        ):
            raise ValueError(
                "The reference must be complete before the first run and unchanged since then."
            )
        if run["bundled"] or "fixture_key" in run["result"].get("metadata", {}):
            raise ValueError("The participant pilot needs direct local and API runs.")
    local, hosted = results
    meta = hosted.metadata
    resolved = meta.get("resolved_model")
    if (
        a["run"]["method"] != "gaze"
        or local.model != GAZE_MODEL
        or local.metadata.get("source", "local") != "local"
        or local.metadata.get("tracking") not in ("detector", "flow")
        or local.metadata.get("sample_ms") != clip.step_ms
        or b["run"]["method"] != "astra"
        or hosted.model != ASTRA_MODEL
        or meta.get("source") != "openai"
        or not isinstance(resolved, str)
        or not re.fullmatch(re.escape(ASTRA_MODEL) + r"(-\d{4}-\d{2}-\d{2})?", resolved)
    ):
        raise ValueError("Use a direct Gaze-LLE baseline and a direct Astra API candidate.")

    times = meta.get("nearest_frame_ms")
    if not isinstance(times, list) or len(times) != len(clip.windows()):
        raise ValueError("Astra frame evidence must cover every sample, including missing frames.")
    verified = len(times) - times.count(None)
    if (
        meta.get("verified_frames") is not (verified == len(times))
        or type(meta.get("full_frames")) is not int
        or meta["full_frames"] < verified
        or type(meta.get("video_reads")) is not int
        or meta["video_reads"] < int(verified > 0)
    ):
        raise ValueError("Astra frame receipts conflict with the reported coverage.")
    for t, midpoint, obs in zip(times, clip.times_ms(), hosted.observations, strict=True):
        if t is None:
            if obs.zone != "unknown":
                raise ValueError("Astra cannot assign a target without a confirmed full frame.")
        elif (
            type(t) not in (int, float)
            or not obs.start_ms <= t < obs.end_ms
            or abs(t - midpoint) > MAX_SKEW_MS
        ):
            raise ValueError("Astra frame evidence falls outside the permitted sample time.")


def tally_review(totals: Counter, study: dict, condition: str, clip: Clip):
    record = study.get("cue_review")
    if record is None:
        totals["without_cue_record"] += 1
        return
    if not isinstance(record, dict):
        raise ValueError("Invalid timed review summary.")

    def integer(name, lo=0, hi=32):
        value = record.get(name)
        if type(value) is not int or not lo <= value <= hi:
            raise ValueError("Invalid timed review counts.")
        return value

    if (
        record.get("schema") != CUE_SCHEMA
        or record.get("cohort") != "held-out"
        or record.get("condition") != condition
        or integer("revision", 1, 1) != study["revision"]
        or (clip.duration_ms, clip.layout.rows, clip.layout.cols) != (20000, 2, 3)
    ):
        raise ValueError("Use an unchanged held-out timed review matching the manifest condition.")
    references = study["reference"]
    available = integer("supported")
    scorable = integer("scorable", 0, available)
    if references[::5] != ["unknown"] * 8 or scorable != 40 - references.count("unknown"):
        raise ValueError("Timed review counts disagree with the retained half-seconds.")
    totals["timed_clips"] += 1
    totals["additional_exclusions"] += available - scorable
    if integer("reviews", 1, 2) == 2:
        held, unclear, disputed = (
            integer(name) for name in ("agreed_held", "agreed_unknown", "disputed")
        )
        if held != available or held + unclear + disputed != 32:
            raise ValueError("Double-review counts must cover the 32 hold windows.")
        totals["double_reviewed_clips"] += 1
        totals["agreed_held"] += held
        totals["agreed_unknown"] += unclear
        totals["disputed"] += disputed
    elif any(record.get(k) is not None for k in ("agreed_held", "agreed_unknown", "disputed")):
        raise ValueError("A single timed review cannot supply agreement counts.")


def _durations(items: list[Sample], attr: str) -> Counter:
    totals = Counter()
    for row in items:
        totals[getattr(row, attr)] += row.duration
    return totals


def _clip_errors(clips, attr, regions):
    """One absolute error per clip, before opposite errors can cancel across clips."""
    worst = []
    counts = Counter()

    def leaders(times):
        peak = max((times[z] for z in regions), default=0)
        return {z for z in regions if times[z] == peak} if peak else set()

    for items in clips:
        reference = _durations(items, "reference")
        target = leaders(reference)
        if not target:
            continue
        predicted = _durations(items, attr)
        worst.append(max(abs(predicted[z] - reference[z]) for z in regions) / reference.total())
        if len(target) > 1:
            counts["reference_ties"] += 1
            continue
        estimate = leaders(predicted)
        if not estimate:
            counts["no_prediction"] += 1
        elif len(estimate) > 1:
            counts["prediction_ties"] += 1
        else:
            counts["matched" if estimate == target else "different"] += 1
    return {
        "clips_with_shelf_targets": len(worst),
        "mean_max_abs_share_error": denominator(sum(worst), len(worst)),
        "p90_max_abs_share_error": round(float(np.quantile(worst, 0.9)), 6) if worst else None,
        "leader": {
            "reference_ties": counts["reference_ties"],
            "unique_references": len(worst) - counts["reference_ties"],
            "matched": counts["matched"],
            "different": counts["different"],
            "prediction_ties": counts["prediction_ties"],
            "no_prediction": counts["no_prediction"],
        }
        if len(regions) > 1
        else None,
    }


def _participant(items: list[Sample], regions: list[str]) -> dict:
    """Sufficient counts for one participant across all included conditions."""
    truth = _durations(items, "reference")
    off = [r for r in items if r.reference == "off"]
    shared = [r for r in items if "unknown" not in (r.baseline, r.candidate)]
    counts = {
        "scorable_ms": truth.total(),
        "samples": len(items),
        "off_samples": len(off),
        "shelf_samples": len(items) - len(off),
        "shelf_ms": truth.total() - truth["off"],
        "shared": len(shared),
    }
    for z in regions:
        counts["reference", z] = truth[z]
    for arm in ARMS:
        predictions = _durations(items, arm)
        correct = [r for r in items if getattr(r, arm) == r.reference]
        counts[arm, "correct_ms"] = sum(r.duration for r in correct)
        counts[arm, "correct"] = len(correct)
        counts[arm, "shared_correct"] = sum(getattr(r, arm) == r.reference for r in shared)
        counts[arm, "answered"] = sum(getattr(r, arm) != "unknown" for r in items)
        counts[arm, "off_answers"] = sum(getattr(r, arm) != "unknown" for r in off)
        counts[arm, "false_shelf"] = sum(getattr(r, arm) not in ("unknown", "off") for r in off)
        counts[arm, "shelf_correct_ms"] = sum(r.duration for r in correct if r.reference != "off")
        counts[arm, "shelf_answers"] = counts[arm, "answered"] - counts[arm, "off_answers"]
        for z in regions:
            counts[arm, z] = predictions[z] - truth[z]
    counts["gain_ms"] = counts["candidate", "correct_ms"] - counts["baseline", "correct_ms"]
    return counts


def _resample(people: list[dict]) -> dict:
    """Use identical participant draws for both arms, all regions and all outcomes."""
    n = len(people)
    if n < 2:
        return {}
    data = np.array([list(p.values()) for p in people], dtype=np.int64)
    draws = np.empty((DRAWS, data.shape[1]), dtype=np.int64)
    rng = np.random.default_rng(SEED)
    for start in range(0, DRAWS, 200):
        block = draws[start : start + 200]
        # Count repeats before summing to avoid allocating a draws × people × outcomes array.
        indices = rng.integers(0, n, size=(len(block), n))
        indices += np.arange(len(block))[:, None] * n
        weights = np.bincount(indices.ravel(), minlength=indices.size).reshape(indices.shape)
        block[:] = weights @ data
    return dict(zip(people[0], draws.T, strict=True))


def metric_table(rows: list[Sample], level: str, *, zones=None):
    """Use scorable time for regional shares and count coverage in samples."""
    grouped = defaultdict(list)
    clips = defaultdict(list)
    excluded = []
    for r in rows:
        item = Sample(
            r.group,
            r.condition,
            r.duration,
            cell(r.reference, level),
            cell(r.baseline, level),
            cell(r.candidate, level),
        )
        if r.reference == "unknown":
            excluded.append(item)
        else:
            grouped[r.group].append(item)
            clips[r.group, r.condition].append(item)
    if zones is None:
        zones = {v for r in rows for v in (r.reference, r.baseline, r.candidate)} - {"off", "unknown"}
    regions = sorted({cell(z, level) for z in zones})
    people = [_participant(items, regions) for _, items in sorted(grouped.items())]
    totals = Counter()
    for person in people:
        totals.update(person)
    draws = _resample(people)

    def support(key):
        return sum(p[key] > 0 for p in people)

    def interval(num, den, *, required=None):
        if not draws or support(required or den) < 2:
            return None
        valid = draws[den] > 0
        values = draws[num][valid] / draws[den][valid]
        return np.quantile(values, [0.025, 0.975]).round(6).tolist() if len(values) else None

    def usable_draws(den):
        return int((draws[den] > 0).sum()) if draws and support(den) >= 2 else 0

    total = totals["scorable_ms"]
    table = {}
    for arm in ARMS:
        answered = totals[arm, "answered"]
        unscored = _durations(excluded, arm)
        table[arm] = {
            "scorable_samples": totals["samples"],
            "answered": answered,
            "correct": totals[arm, "correct"],
            "accuracy": denominator(totals[arm, "correct"], answered),
            "coverage": denominator(answered, totals["samples"]),
            "coverage_interval": interval((arm, "answered"), "samples"),
            "off_samples": totals["off_samples"],
            "false_shelf": totals[arm, "false_shelf"],
            "false_shelf_share": denominator(totals[arm, "false_shelf"], totals["off_samples"]),
            "false_shelf_interval": interval((arm, "false_shelf"), "off_samples"),
            "off_answers": totals[arm, "off_answers"],
            "off_coverage": denominator(totals[arm, "off_answers"], totals["off_samples"]),
            "off_coverage_interval": interval((arm, "off_answers"), "off_samples"),
            "shelf_samples": totals["shelf_samples"],
            "shelf_answers": totals[arm, "shelf_answers"],
            "shelf_coverage": denominator(totals[arm, "shelf_answers"], totals["shelf_samples"]),
            "shelf_coverage_interval": interval((arm, "shelf_answers"), "shelf_samples"),
            "shelf_correct_time_share": denominator(totals[arm, "shelf_correct_ms"], totals["shelf_ms"]),
            "shelf_correct_time_interval": interval((arm, "shelf_correct_ms"), "shelf_ms"),
            "shared_correct": totals[arm, "shared_correct"],
            "joint_accuracy": denominator(totals[arm, "shared_correct"], totals["shared"]),
            "share_error": {z: denominator(totals[arm, z], total) for z in regions},
            "share_error_interval": {
                z: interval((arm, z), "scorable_ms", required=("reference", z)) for z in regions
            },
            "max_abs_share_error": denominator(max(abs(totals[arm, z]) for z in regions), total)
            if totals["shelf_ms"]
            else None,
            "clip_errors": _clip_errors(clips.values(), arm, regions),
            "excluded_predictions_ms": {z: unscored[z] for z in (*regions, "off", "unknown")},
            "correct_time_share": denominator(totals[arm, "correct_ms"], total),
            "correct_time_interval": interval((arm, "correct_ms"), "scorable_ms"),
        }
    return {
        "level": level,
        "groups": len(people),
        "shared_answers": totals["shared"],
        "scorable_ms": total,
        "shelf_ms": totals["shelf_ms"],
        "region_support": {
            z: {"reference_ms": totals["reference", z], "groups": support(("reference", z))}
            for z in regions
        },
        "groups_with_off_shelf_controls": support("off_samples"),
        "off_shelf_resamples": usable_draws("off_samples"),
        "groups_with_shelf_targets": support("shelf_samples"),
        "shelf_resamples": usable_draws("shelf_samples"),
        "excluded_ms": sum(r.duration for r in excluded),
        "paired_correct_time_difference": denominator(totals["gain_ms"], total),
        "participant_interval": interval("gain_ms", "scorable_ms"),
        **table,
    }


def profile(run, analysis):
    meta = analysis.metadata
    return json.dumps(
        [
            run["method"],
            run["bundled"],
            analysis.model,
            analysis.version,
            *[meta.get(k) for k in _PROFILE_FIELDS],
        ],
        sort_keys=True,
    )


def summarize(pairs, level: str, *, practice=False):
    seen = set()
    rows = []
    sessions = set()
    expected = None
    elapsed = [[], []]
    costs = [[], []]
    methods = []
    duration = 0
    receipts = Counter()
    reviews = Counter()
    for group, condition, a, b in pairs:
        clip, results = check_exports(a, b)
        if not practice:
            check_trial(a, b, results, clip)
            tally_review(reviews, a, condition, clip)
            meta = results[1].metadata
            frames = meta["nearest_frame_ms"]
            receipts["samples"] += len(frames)
            receipts["missing_frame_samples"] += frames.count(None)
            receipts["missing_scorable_frame_samples"] += sum(
                t is None and truth != "unknown" for t, truth in zip(frames, a["reference"], strict=True)
            )
            receipts["clips_with_missing_frames"] += None in frames
            receipts["clips_without_confirmed_deletion"] += meta.get(
                "remote_deleted"
            ) is not True or bool(meta.get("cleanup_warning"))
        if a["media"]["digest"] in seen or (group, condition) in sessions:
            raise ValueError("Repeated footage or duplicate participant condition.")
        seen.add(a["media"]["digest"])
        sessions.add((group, condition))
        duration += clip.duration_ms
        settings = [clip.layout.model_dump(exclude={"head"}), a["media"]["width"], a["media"]["height"]]
        for i, (payload, analysis) in enumerate(zip((a, b), results, strict=True)):
            run = payload["run"]
            meta = analysis.metadata
            settings.append(profile(run, analysis))
            if expected is None:
                methods.append(
                    {
                        "method": run["method"],
                        "model": analysis.model,
                        "resolved_model": meta.get("resolved_model"),
                        "version": analysis.version,
                        "source": meta.get("source", "local"),
                        "tracking": meta.get("tracking"),
                    }
                )
            ms, usd = run.get("elapsed_ms"), meta.get("cost_usd")
            if ms is not None:
                if type(ms) is not int or ms < 0:
                    raise ValueError("Invalid recorded runtime.")
                elapsed[i].append(ms)
            if usd is not None:
                if type(usd) not in (int, float) or not math.isfinite(usd) or usd < 0:
                    raise ValueError("Invalid recorded cost.")
                costs[i].append(usd)
        if expected is not None and settings != expected:
            raise ValueError(
                "Do not pool different camera layouts, model versions or tracking configurations."
            )
        expected = settings
        for truth, left, right in zip(
            a["reference"], results[0].observations, results[1].observations, strict=True
        ):
            rows.append(
                Sample(group, condition, left.end_ms - left.start_ms, truth, left.zone, right.zone)
            )
    if not rows:
        raise ValueError("No paired observations.")
    if not practice:
        methods[1]["receipts"] = dict(receipts)
    for i, method in enumerate(methods):
        method.update(
            recorded_runtime_clips=len(elapsed[i]),
            median_runtime_ms=float(np.median(elapsed[i])) if elapsed[i] else None,
            runtime_ms_per_clip_minute=denominator(60_000 * sum(elapsed[i]), duration)
            if len(elapsed[i]) == len(seen)
            else None,
            costed_clips=len(costs[i]),
            estimated_usd_per_clip_minute=denominator(60_000 * sum(costs[i]), duration)
            if len(costs[i]) == len(seen)
            else None,
        )
    conditions = sorted({r.condition for r in rows})
    groups = {r.group for r in rows}
    complete = sum(all((g, c) in sessions for c in ("turn", "steady", "occlusion")) for g in groups)
    missing_away = len(sessions - {(r.group, r.condition) for r in rows if r.reference == "off"})
    missing_shelf = len(
        sessions - {(r.group, r.condition) for r in rows if r.reference not in ("off", "unknown")}
    )
    zones = clip.layout.zones
    return {
        "schema": "sightline-pilot/1",
        "practice": practice,
        "clips": len(seen),
        "duration_ms": duration,
        "complete_conditions": complete,
        "timed_reviews": None
        if practice
        else {
            "clips": reviews["timed_clips"],
            "clips_without_cue_record": reviews["without_cue_record"],
            "double_reviewed_clips": reviews["double_reviewed_clips"],
            "double_reviewed_holds": 32 * reviews["double_reviewed_clips"],
            "agreed_held": reviews["agreed_held"],
            "agreed_unknown": reviews["agreed_unknown"],
            "disputed": reviews["disputed"],
            "additional_exclusions": reviews["additional_exclusions"],
            "agreement": denominator(
                reviews["agreed_held"] + reviews["agreed_unknown"], 32 * reviews["double_reviewed_clips"]
            ),
        },
        "clips_without_off_shelf_controls": missing_away,
        "clips_without_shelf_targets": missing_shelf,
        "methods": dict(zip(ARMS, methods, strict=True)),
        "primary": metric_table(rows, level, zones=zones),
        "by_condition": {
            c: metric_table([r for r in rows if r.condition == c], level, zones=zones)
            for c in conditions
        },
        "exploratory": [metric_table(rows, k, zones=zones) for k in LEVELS if k != level],
        "seed": SEED,
        "draws": DRAWS,
    }


def load_pairs(path: Path):
    plan = Plan.model_validate_json(path.read_bytes())
    base = path.parent.resolve()

    def read(name):
        file = (base / name).resolve()
        if not file.is_relative_to(base) or file.suffix.lower() != ".json":
            raise ValueError("Keep exports under the manifest directory.")
        return json.loads(file.read_bytes())

    return plan.level, (
        (item.participant, item.condition, read(item.baseline), read(item.candidate))
        for item in plan.clips
    )


def rehearsal():
    with TemporaryDirectory() as directory:
        store = Store(Path(directory), ROOT / "demo")
        install_demo(store)
        for item in store.catalog():
            if item["id"] not in ("demo", "subtle"):
                continue
            sid = item["id"]
            study = store.detail(sid)
            yield (
                "animation",
                "turn" if sid == "demo" else "steady",
                export_run(study, sid + "-detector"),
                export_run(study, sid + "-video"),
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--manifest", type=Path)
    source.add_argument("--practice", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    level, pairs = ("zone", rehearsal()) if args.practice else load_pairs(args.manifest)
    data = summarize(pairs, level, practice=args.practice)
    text = json.dumps(data, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as f:
            f.write(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
