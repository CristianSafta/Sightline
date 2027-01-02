"""Re-score the published synthetic video checks. Never contact an inference service."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

import av

from scripts.encounter_cycles import PEAKS
from scripts.encounter_cycles import score as cycle_score
from scripts.encounter_pair import DEMO, ROOT, distances, load
from sightline.encounters.examples import checked, load_study
from sightline.encounters.models import Event, Reading
from sightline.media import normalize

REPORT = ROOT / "docs" / "encounter-video.json"
INPUT = DEMO / "video-study.json"
KINDS = {"reach", "touch", "lift", "return", "inspect", "held"}
SCRIPTS = {"A": "script", "B": "script-secondary"}


def timing(script: list[dict], events: list[Event] | None, tolerance_ms: int = 0) -> dict:
    """A time can match at most one same-kind interval and vice versa."""
    targets = [e for e in script if e["kind"] in KINDS]
    claims = [e for e in events or [] if e.kind in KINDS]
    available = sorted(targets, key=lambda e: e["end_ms"])
    matches = []
    for event in sorted(claims, key=lambda e: e.ms):
        for item in available:
            if (
                item["kind"] == event.kind
                and item["start_ms"] - tolerance_ms <= event.ms < item["end_ms"] + tolerance_ms
            ):
                matches.append(event.kind)
                available.remove(item)
                break
    return {
        "labeled": len(targets),
        "reported": len(claims),
        "matched": len(matches),
        "missed": len(available),
        "unmatched": len(claims) - len(matches),
        "matching_kinds": matches,
    }


def overview(reading: Reading, elapsed_ms: int) -> dict:
    view = reading.video
    return {
        "requests": reading.requests,
        "frames": reading.frames,
        "reads": view.reads if view else None,
        "remote_deleted": view.remote_deleted if view else None,
        "elapsed_ms": elapsed_ms,
        "cost_usd": reading.cost_usd,
        "counts": dict(Counter(e.kind for e in reading.events)) if reading.events is not None else None,
        "mapped": sum(s.state == "target" for s in reading.gaze),
        "held": [e.product for e in reading.events or [] if e.kind == "held"],
    }


def first_pair_outcome(case: str, events: list[Event] | None) -> bool:
    """Check the order of product changes. Free text still requires a separate review."""
    if not events or case not in SCRIPTS:
        return False
    changes = [
        e
        for e in events
        if e.kind in ("lift", "return", "held", "basket", "drop", "misplaced", "restock")
    ]
    expected = [("lift", "red"), ("return", "red")]
    if case == "A":
        expected.extend([("lift", "green"), ("held", "green")])
    if len(changes) != len(expected) or any(
        (e.kind != kind or color not in (e.product or "").lower().split())
        for e, (kind, color) in zip(changes, expected, strict=True)
    ):
        return False
    if case == "A":
        return True
    # Require a green grip followed by an explicit observation of the release.
    # Manually verify the actual caption in B before interpreting it as empty.
    grips = [e.ms for e in events if e.kind == "touch" and "green" in (e.product or "").lower().split()]
    return bool(grips) and any(
        e.kind == "other" and e.ms > max(grips) and "green" in (e.product or "").lower().split()
        for e in events
    )


def gaze_errors(reference: dict, methods: dict[str, Reading]):
    # The 3D rig supplies projections at exactly 12 requested instants. Use
    # exact matches for a spatial comparison on a moving product.
    errors = {}
    on_time = {}
    for name, reading in methods.items():
        errors[name] = distances(reference, reading) if reading.gaze else {}
        actual = reading.video.gaze_ms if reading.video else [s.ms for s in reading.gaze]
        on_time[name] = (
            {
                s.ms
                for s, t in zip(reading.gaze, actual, strict=True)
                if t == s.ms and s.ms in errors[name]
            }
            if reading.gaze
            else set()
        )
    return errors, on_time


def paired_gaze(reference: dict, methods: dict[str, Reading]) -> dict:
    errors, on_time = gaze_errors(reference, methods)
    common = set.intersection(*on_time.values())
    scheduled = set.intersection(*(set(row) for row in errors.values()))

    def average(values):
        return round(mean(values), 2) if values else None

    return {
        "reference_targets": sum(g["state"] == "target" for g in reference["gaze"]),
        "common": len(common),
        "common_schedule": len(scheduled),
        "methods": {
            key: {
                "mapped": len(row),
                "exact_time": len(on_time[key]),
                "same_frame_mean_px": average([row[t] for t in common]),
                "scheduled_mean_px": average([row[t] for t in scheduled]),
            }
            for key, row in errors.items()
        },
    }


def score_film(case, reading, elapsed_ms, ref):
    summary = overview(reading, elapsed_ms)
    if case in SCRIPTS:
        summary["product_outcome"] = first_pair_outcome(case, reading.events)
        summary["exact"] = timing(ref["events"], reading.events)
        summary["tolerant"] = timing(ref["events"], reading.events, 200)
    else:
        items = [e.model_dump() for e in reading.events] if reading.events is not None else None
        summary["cycles"] = cycle_score("case-01" if case == "C" else "case-02", items)
        summary["product_outcome"] = summary["cycles"]["third_outcome"]
        reviewed = reading.video.full_ms if reading.video else reading.action_frames_ms
        summary["peak_frames"] = [sum(a <= ms < b for ms in reviewed or []) for a, b in PEAKS]
    return summary


def reference(case, sha256):
    if case in SCRIPTS:
        ref = load(DEMO / (SCRIPTS[case] + ".json"))
        if sha256 != ref["sha256"]:
            raise ValueError("The reference does not belong to the film.")
        return ref


def summarize(archive: dict) -> dict:
    study = checked(json.dumps(archive).encode())
    results = {}
    for case, row in sorted(study.films.items()):
        report = {}
        methods = {}
        ref = reference(case, row.sha256)
        for mode in ("stills", "video"):
            record = getattr(row, mode)
            methods[mode] = record.result
            report[mode] = score_film(case, record.result, record.elapsed_ms, ref)
        if case in SCRIPTS:
            methods["local"] = row.local
            report["gaze"] = paired_gaze(ref, methods)
        results[case] = report
    return results


def totals(rows: dict, mode: str) -> dict:
    cases = [r[mode] for r in rows.values()]
    return {
        "requests": sum(s["requests"] for s in cases),
        "product_outcomes": sum(s["product_outcome"] for s in cases),
        "elapsed_ms": sum(s["elapsed_ms"] for s in cases),
        "cost_usd": round(sum(s["cost_usd"] for s in cases), 6)
        if all(s["cost_usd"] is not None for s in cases)
        else None,
        "matched": sum(s["exact"]["matched"] for s in cases if "exact" in s),
        "labeled": sum(s["exact"]["labeled"] for s in cases if "exact" in s),
        "unmatched": sum(s["exact"]["unmatched"] for s in cases if "exact" in s),
        "tolerant": sum(s["tolerant"]["matched"] for s in cases if "tolerant" in s),
        "two_attempts": sum(s["cycles"]["two_attempts"] for s in cases if "cycles" in s),
        "final_action": sum(s["cycles"]["third_outcome"] for s in cases if "cycles" in s),
    }


def score(archive: dict) -> dict:
    rows = summarize(archive)
    return {"films": rows, "totals": {mode: totals(rows, mode) for mode in ("video", "stills")}}


def thumbnails() -> None:
    """Two matched frames from the normalized controls. Preserve the entire field of view."""
    study = load_study(verify_media=True)
    with TemporaryDirectory() as work:
        for label in ("c", "d"):
            path = Path(work) / f"{label}.mp4"
            with (DEMO / f"repeat-{label}.mp4").open("rb") as source:
                clip = normalize(source, path)
            if clip.digest != study.films[label.upper()].normalized_sha256:
                raise ValueError("The encoded video differs from the recorded model input.")
            with av.open(path) as movie:
                for i, frame in enumerate(movie.decode(video=0)):
                    if i in (183, 215):
                        pose = "grasp" if i == 183 else "end"
                        frame.reformat(width=704, height=396, format="rgb24").to_image().save(
                            DEMO / f"repeat-{label}-{pose}.webp", quality=86
                        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="Refresh the public aggregate from verified readings"
    )
    parser.add_argument("--frames", action="store_true", help="Extract four experiment thumbnails")
    args = parser.parse_args()
    load_study(verify_media=True)
    result = score(load(INPUT))
    if args.write:
        REPORT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    elif load(REPORT) != result:
        raise SystemExit("The published video metrics differ from the readings.")
    if args.frames:
        thumbnails()
    print(json.dumps(result["totals"], indent=2))


if __name__ == "__main__":
    main()
