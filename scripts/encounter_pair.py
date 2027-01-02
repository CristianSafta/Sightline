"""Verify the two synthetic visits and score recorded readings without inference."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

import av

from sightline.encounters.models import Reading
from sightline.media import normalize

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo" / "encounters"


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def import_control(folder):
    """Refuse to publish an arbitrary recording, even with the right duration."""
    reference = load(DEMO / "script-secondary.json")
    receipt = load(folder / "receipts.json")
    movie = DEMO / "two-drinks-control.mp4"
    if digest(movie) != reference["sha256"]:
        raise ValueError("Unexpected control clip.")
    with TemporaryDirectory() as root:
        file = Path(root) / "check.mp4"
        with movie.open("rb") as f:
            normalize(f, file)
        if not digest(file) == receipt["movie_sha256"] == digest(folder / "visit.mp4"):
            raise ValueError("Control tasks were prepared for a different video.")
    results = {"source": "codex", "sha256": reference["sha256"]}
    for key in ("astra", "local"):
        reading = Reading.model_validate_json((folder / f"{key}.json").read_bytes())
        if reading.requests or reading.cost_usd is not None:
            raise ValueError("Only unmetered control readings belong here.")
        results[key] = reading.checked(reference["duration_ms"], key).model_dump(mode="json")
    results["detail_ms"] = receipt["tasks"]["detail"]["times_ms"]
    (DEMO / "control-readings.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def thumbnails():
    """Extract a shared pose and both final sample frames."""
    for clip, targets in [
        ("two-drinks.mp4", {228: "grip", 286: "carry"}),
        ("two-drinks-control.mp4", {286: "release"}),
    ]:
        with av.open(str(DEMO / clip), format="mov") as video:
            for i, frame in enumerate(video.decode(video=0)):
                if key := targets.get(i):
                    frame.reformat(width=704, height=396, format="rgb24").to_image().save(
                        DEMO / f"scene-{key}.webp", quality=86
                    )


def distances(reference, reading):
    result = {}
    for aim, sample in zip(reference["gaze"], reading.gaze, strict=True):
        if aim["ms"] != sample.ms:
            raise ValueError("Model output and script timestamps differ.")
        if aim["state"] != "target" or sample.state != "target":
            continue
        result[sample.ms] = math.hypot(
            reference["width"] * (sample.x - aim["x"]),
            reference["height"] * (sample.y - aim["y"]),
        )
    return result


def score(reference, methods):
    visible = sum(g["state"] == "target" for g in reference["gaze"])
    estimates = {key: distances(reference, reading) for key, reading in methods.items()}
    shared = estimates["astra"].keys() & estimates["local"].keys()
    metrics = {"reference_targets": visible, "common": len(shared)}
    for key, errors in estimates.items():
        metrics[key] = {
            "mapped": len(errors),
            "mean_px": round(mean(errors.values()), 2) if errors else None,
            "common_mean_px": round(mean(errors[t] for t in shared), 2) if shared else None,
        }
    events = methods["astra"].events
    if events is None:
        raise ValueError("No action assessment.")
    # Count kinds without assuming that a flavor or brand was identified correctly.
    metrics["actions"] = {
        verb: [e.ms for e in events if e.kind == verb] for verb in ("lift", "return", "held")
    }
    metrics["ending"] = events[-1].detail if events else None
    return metrics


def summarize():
    output = {}
    for label, name, readings, source in [
        ("carry", "script", "report", "api"),
        ("release", "script-secondary", "control-readings", "codex"),
    ]:
        ref = load(DEMO / f"{name}.json")
        data = load(DEMO / f"{readings}.json")
        if digest(DEMO / ref["filename"]) != ref["sha256"] or data["source"] != source:
            raise ValueError("Unexpected source for the experiment.")
        methods = {}
        for provider in ("astra", "local"):
            raw = data["lanes"][provider]["result"] if "lanes" in data else data[provider]
            methods[provider] = Reading.model_validate_json(json.dumps(raw)).checked(
                ref["duration_ms"], provider
            )
        if (methods["astra"].requests > 0) != (source == "api"):
            raise ValueError("Astra reading source does not match the recorded request count.")
        output[label] = {"source": source, **score(ref, methods)}
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", type=Path, help="Directory of verified control readings")
    parser.add_argument("--frames", action="store_true", help="Regenerate the small stills")
    args = parser.parse_args()
    if args.control:
        import_control(args.control)
    if args.frames:
        thumbnails()
    (ROOT / "docs" / "encounter-pair.json").write_text(
        json.dumps(summarize(), indent=2) + "\n", encoding="utf-8"
    )
