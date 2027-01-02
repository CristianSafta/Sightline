"""Score the paired native video requests offline. No API access."""

import argparse
import json
import re
from pathlib import Path
from statistics import mean

from scripts.encounter_pair import DEMO, ROOT, load
from scripts.encounter_video import KINDS, gaze_errors, paired_gaze, reference, score_film, totals
from scripts.run_encounter_density import MODES, ORDER, fingerprint
from sightline.astra.evidence import usage_estimate
from sightline.astra.protocol import MODEL
from sightline.encounters.examples import Run, duration, load_study
from sightline.encounters.models import sample_times
from sightline.encounters.native_protocol import EYES_ONLY_VERSION as VERSION

ARCHIVE = DEMO / "density-study.json"
REPORT = ROOT / "docs" / "encounter-density.json"


class Trial(Run):
    case: str
    mode: str
    normalized_sha256: str
    request_sha256: str
    usage: dict


def checked(data, study):
    try:
        trials = [Trial.model_validate(item) for item in data]
        if [(r.case, r.mode) for r in trials] != ORDER:
            raise ValueError
        for row in trials:
            reading = row.result.checked(duration(row.case), "astra")
            usage = row.usage
            receipt = {
                "usage": {
                    "input_tokens": usage["input_tokens"],
                    "output_tokens": usage["output_tokens"],
                    "input_tokens_details": {
                        "cached_tokens": usage["cached_tokens"],
                        "cache_write_tokens": usage["cache_write_tokens"],
                    },
                }
            }
            if (
                row.normalized_sha256 != study.films[row.case].normalized_sha256
                or row.request_sha256 != fingerprint(row.case, row.mode)
                or reading.model != MODEL
                or reading.version != VERSION
                or not reading.video
                or not reading.video.remote_deleted
                or reading.cost_usd is None
                or reading.cost_usd != usage["cost_usd"]
                or usage != usage_estimate(receipt)
                or re.search(
                    r"(?i)[a-z]:[\\/]|/users/|/home/|file[-_][a-z0-9]{10,}", row.model_dump_json()
                )
            ):
                raise ValueError
    except (KeyError, TypeError, ValueError):
        raise ValueError("Expected eight ordered, verified and sanitized native readings.") from None
    return {(r.case, r.mode): r for r in trials}


def score(data, *, study=None):
    if study is None:
        study = load_study(verify_media=True)
    trials = checked(data, study)
    rows = {}
    shared_errors = {mode: [] for mode in MODES}
    for case, film in sorted(study.films.items()):
        ref = reference(case, film.sha256)
        clock = sample_times(duration(case), every_frame=True)
        pair = {}
        methods = {}
        for mode in MODES:
            trial = trials[case, mode]
            reading = trial.result
            methods[mode] = reading
            pair[mode] = score_film(case, reading, trial.elapsed_ms, ref) | {
                "playback": len(clock),
                "full_ms": reading.video.full_ms,
                "complete": reading.video.full_ms == clock,
                "input_tokens": trial.usage["input_tokens"],
                "output_tokens": trial.usage["output_tokens"],
                "actions_available": reading.events is not None,
            }
            if ref:
                # Exploratory diagnostic. An available frame need not be the cited one.
                pair[mode]["interval_frames"] = [
                    sum(e["start_ms"] <= ms < e["end_ms"] for ms in reading.video.full_ms)
                    for e in ref["events"]
                    if e["kind"] in KINDS
                ]
        if ref:
            pair["gaze"] = paired_gaze(ref, methods)
            errors, on_time = gaze_errors(ref, methods)
            common = set.intersection(*on_time.values())
            for mode in MODES:
                shared_errors[mode].extend(errors[mode][t] for t in common)
        rows[case] = pair
    summary = {}
    for mode in MODES:
        stats = totals(rows, mode)
        films = [pair[mode] for pair in rows.values()]
        for field in ("frames", "reads", "playback", "complete", "input_tokens", "output_tokens"):
            stats[field] = sum(r[field] for r in films)
        stats["third_timing"] = sum(r["cycles"]["third_timing"] for r in films if "cycles" in r)
        stats["covered"] = sum(n > 0 for r in films for n in r.get("interval_frames", []))
        stats["missed"] = stats["labeled"] - stats["matched"]
        stats["reported"] = stats["matched"] + stats["unmatched"]
        stats["f1"] = round(2 * stats["matched"] / (stats["labeled"] + stats["reported"]), 4)
        stats["mean_cost_usd"] = round(stats["cost_usd"] / len(films), 8)
        gaze = [pair["gaze"] for pair in rows.values() if "gaze" in pair]
        shared = shared_errors[mode]
        stats["gaze"] = {
            "targets": sum(g["reference_targets"] for g in gaze),
            "mapped": sum(g["methods"][mode]["mapped"] for g in gaze),
            "exact_time": sum(g["methods"][mode]["exact_time"] for g in gaze),
            "common": len(shared),
            "mean_px": round(mean(shared), 2) if shared else None,
        }
        summary[mode] = stats
    return {"films": rows, "totals": summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--import-run", type=Path, help="New completed batch to validate and publish")
    args = parser.parse_args()
    if args.import_run:
        data = [load(args.import_run / f"{case}-{mode}.json") for case, mode in ORDER]
        result = score(data)
        for path, value in ((ARCHIVE, data), (REPORT, result)):
            path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    else:
        result = score(load(ARCHIVE))
        if result != load(REPORT):
            raise SystemExit("The frame comparison does not match the verified readings.")
    print(json.dumps(result["totals"], indent=2))


if __name__ == "__main__":
    main()
