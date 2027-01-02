"""Compare PaGE with the saved, matching gaze readings. Never send data to a provider."""

import argparse
import json
import os
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.encounter_pair import DEMO, ROOT, load
from scripts.encounter_summary import SOURCES, summarize
from scripts.encounter_video import SCRIPTS, paired_gaze
from sightline.__main__ import auto_device
from sightline.encounters.examples import Film, load_study
from sightline.encounters.local import analyze
from sightline.encounters.models import Reading, sample_times
from sightline.media import normalize

OUTPUT = ROOT / "docs" / "encounter-page.json"
CHECKS = ROOT / "docs" / "encounter-checks.json"


def compare_film(film: Film, reference: dict, page: Reading) -> dict:
    if film.sha256 != reference["sha256"]:
        raise ValueError("The script belongs to a different film.")
    return paired_gaze(
        reference,
        {"video": film.video.result, "stills": film.stills.result, "local": film.local, "page": page},
    )


def predict(path: Path, ms: int, baseline: Reading) -> Reading:
    times = sample_times(ms)
    page = analyze(path, times, lambda *_: None, local_model="page").checked(ms, "local")
    if page.model != "PaGE" or page.frames != len(times):
        raise ValueError("Expected a local PaGE run at the original sample times.")
    if any(a.head != b.head for a, b in zip(page.gaze, baseline.gaze, strict=True)):
        raise ValueError("Head boxes differ from those in the original local run.")
    return page


def canonical_results(record: dict) -> dict:
    """Compare recordings under today's schema while preserving every score and field count."""
    films = {}
    for case, film in record["films"].items():
        reading = Reading.model_validate_json(json.dumps(film["predictions"]))
        films[case] = {**film, "predictions": reading.model_dump(mode="json")}
    return {**record, "films": films}


def measure_films() -> dict:
    study = load_study(verify_media=True)
    films = {}
    with TemporaryDirectory() as folder:
        for case, script in SCRIPTS.items():
            reference = load(DEMO / (script + ".json"))
            film = study.films[case]
            path = Path(folder) / f"{case}.mp4"
            with (DEMO / reference["filename"]).open("rb") as video:
                movie = normalize(video, path)
            if movie.digest != film.normalized_sha256 or movie.duration_ms != reference["duration_ms"]:
                raise ValueError("Normalized film differs from the recorded input.")
            page = predict(path, movie.duration_ms, film.local)
            films[case] = {
                "predictions": page.model_dump(mode="json"),
                "scores": compare_film(film, reference, page),
            }
            print(f"Film {case}: {films[case]['scores']['common']} exact frames in common", flush=True)
    return films


def measure(root: Path, cache: Path) -> dict:
    # Verify each normalized movie digest against both private archives. Keep only
    # counts from the field clips. The entire real-video cache stays on this device.
    if summarize(root, cache) != load(CHECKS):
        raise ValueError("The original field benchmark no longer reproduces.")
    films = measure_films()
    fields = {}
    for case, label, stem in SOURCES:
        ms = load(root / case / "receipts.json")["duration_ms"]
        local = Reading.model_validate_json((cache / (stem + ".reading.json")).read_bytes())
        reading = predict(root / case / "visit.mp4", ms, local)
        counts = Counter(s.state for s in reading.gaze)
        fields[label] = {key: counts[key] for key in ("target", "away", "unclear")}
        print(f"{label}: {counts['target']} mapped", flush=True)
    return {"films": films, "fields": fields}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / ".local" / "report-check")
    parser.add_argument("--cache", type=Path, default=ROOT / ".local" / "validation-local" / "intel-gpu")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--public-only", action="store_true", help="Replay only the bundled films.")
    args = parser.parse_args()
    # Match the saved PaGE CPU readings without changing the shared Intel head detector.
    os.environ["SIGHTLINE_PAGE_CPU"] = "1"
    auto_device()
    if args.public_only:
        if canonical_results({"films": measure_films()}) != canonical_results(
            {"films": load(OUTPUT)["films"]}
        ):
            raise SystemExit("The public PaGE readings differ from the published benchmark.")
        print("All public PaGE readings and scores match.")
        return
    result = measure(args.root, args.cache)
    if args.write:
        OUTPUT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    elif canonical_results(result) != canonical_results(load(OUTPUT)):
        raise SystemExit("The current PaGE readings differ from the published benchmark.")


if __name__ == "__main__":
    main()
