"""Evaluate the local estimator on participant-disjoint GOO-Real still images.

Only non-identifying aggregates go into the public report. Photos, per-example
records, head boxes and participant IDs stay in the ignored .local directory.
See docs/benchmark.md for the protocol.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sightline.contracts import Box, Layout, Point
from sightline.gaze.estimate import MIN_SCORE, Peak, classify, peak_from
from sightline.gaze.weights import Resource, weights_ready
from sightline.geometry import zone_at

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".local" / "bench"
REVISION = "ac7a9a5369490e6a7106797c4de25967b176a978"
BASE = f"https://huggingface.co/datasets/markytools/goorealv3/resolve/{REVISION}/data/"
DEVELOPMENT = Resource(
    BASE + "test-00000-of-00013-16a9f95a26063c23.parquet",
    487_478_756,
    "2c944dcb0e9521d00609538a142159257ba0df925ebfbcaa12454ace5f5e5bca",
)
TEST = Resource(
    BASE + "test-00003-of-00013-db83faa6fd3dd170.parquet",
    496_298_164,
    "7c3b0b43bf8732f0189c8a0b61b6758f9f06a4f26dc442d6cf4566dcc640894f",
)
# Marked on development shard images 10.jpg (camera 0) and 0.jpg (camera 1)
# before any test inference. The lower right corner is clipped by camera 0.
RIGHT_BAY = {
    0: ((908, 61), (1840, 205), (1640, 1080), (896, 795)),
    1: ((880, 0), (1825, 127), (1618, 1015), (875, 715)),
}
GRIDS = [(1, 1), (1, 3), (2, 1), (2, 3), (4, 4)]


@dataclass(frozen=True)
class Example:
    subject: int
    camera: int
    head: Box
    target: Point


@dataclass(frozen=True)
class Result:
    example: Example
    peak: Peak
    ms: float


def layout(camera: int, rows: int, cols: int) -> Layout:
    return Layout(
        corners=tuple((x / 1920, y / 1080) for x, y in RIGHT_BAY[camera]),
        head=(0, 0, 0.1, 0.1),  # The classifier receives each example's actual head separately.
        rows=rows,
        cols=cols,
    )


def examples(path: Path, split: str, images: bool = False):
    import pyarrow.parquet as pq

    columns = ["split", "bboxes", "cam_num", "person_num", "gaze_cx", "gaze_cy"]
    if images:
        columns.append("image.bytes")
    dataset = pq.ParquetFile(path)
    for batch in dataset.iter_batches(batch_size=8, columns=columns):
        for row in batch.to_pylist():
            if row["split"] != split:
                continue
            # GOO annotations are 640x480 coordinates, despite the 1920x1080 RGB.
            x1, y1, x2, y2 = json.loads(row["bboxes"])[-1]
            example = Example(
                subject=row["person_num"],
                camera=row["cam_num"],
                head=(x1 / 640, y1 / 480, x2 / 640, y2 / 480),
                target=(row["gaze_cx"] / 640, row["gaze_cy"] / 480),
            )
            yield example, row["image"]["bytes"] if images else None


def infer(path: Path, split: str, count: int, threads: int, destination: Path, intel: bool = False):
    import cv2
    import torch

    torch.set_num_threads(threads)
    if intel:
        from sightline.gaze.intel import get_gpu_model

        model = get_gpu_model()
    else:
        from sightline.gaze.model import get_model

        model = get_model()
    observations = []
    with destination.open("w", encoding="utf-8") as output:
        for i, (example, encoded) in enumerate(examples(path, split, images=True)):
            rgb = cv2.imdecode(np.frombuffer(encoded, np.uint8), cv2.IMREAD_COLOR_RGB)
            if i == 0:
                model.predict(rgb, example.head)  # Warm up kernels before timing.
            start = time.perf_counter()
            peak = peak_from(*model.predict(rgb, example.head))
            elapsed = (time.perf_counter() - start) * 1000
            row = Result(example, peak, elapsed)
            observations.append(row)
            output.write(json.dumps(asdict(row)) + "\n")
            output.flush()
            if len(observations) % 16 == 0:
                print(f"{len(observations)} / {count} images", flush=True)
            if len(observations) == count:
                break
    return observations


def read_results(path: Path) -> list[Result]:
    results = []
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        example = row["example"]
        example["head"] = tuple(example["head"])
        example["target"] = tuple(example["target"])
        row["peak"]["point"] = tuple(row["peak"]["point"])
        results.append(Result(Example(**example), Peak(**row["peak"]), row["ms"]))
    return results


def compare_intel(first_path: Path) -> dict:
    """Check operator decisions as well as peak coordinates at reduced precision."""
    cpu_file = CACHE / "development.jsonl"
    if not cpu_file.exists():
        raise SystemExit("Run the development pilot first with --development.")
    cpu = read_results(cpu_file)
    if len(cpu) != 96:
        raise SystemExit("Incomplete pilot. Re-run with --development.")
    gpu = infer(first_path, "oneshot", 96, 2, CACHE / "intel.jsonl", intel=True)
    if [r.example for r in cpu] != [r.example for r in gpu]:
        raise ValueError("Development examples are out of order.")

    def decision(row: Result) -> str:
        return classify(row.peak, row.example.head, layout(row.example.camera, 2, 3))[0]

    pairs = list(zip(cpu, gpu, strict=True))
    return {
        "images": len(pairs),
        "label_agreement": sum(decision(a) == decision(b) for a, b in pairs),
        "peak_agreement": sum(a.peak.point == b.peak.point for a, b in pairs),
        "mean_score_difference": float(np.mean([abs(a.peak.score - b.peak.score) for a, b in pairs])),
        "cpu_median_ms": round(float(np.median([r.ms for r in cpu])), 1),
        "gpu_median_ms": round(float(np.median([r.ms for r in gpu])), 1),
    }


def head_features(example: Example) -> np.ndarray:
    x1, y1, x2, y2 = example.head
    return np.array([(x1 + x2) / 2, (y1 + y2) / 2, x2 - x1, y2 - y1])


def neighbors(development: list[Example], test: list[Result]) -> list[list[Example]]:
    """15-nearest-neighbor control using only the head rectangle and camera."""
    matches = []
    for row in test:
        pool = [x for x in development if x.camera == row.example.camera]
        features = np.stack([head_features(x) for x in pool])
        # Units are standardized using development data only.
        delta = (features - head_features(row.example)) / np.maximum(features.std(axis=0), 1e-7)
        order = np.argsort(np.square(delta).sum(axis=1), kind="stable")
        matches.append([pool[index] for index in order[:15]])
    return matches


def rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 5) if denominator else None


def bootstrap(correct: np.ndarray, answered: np.ndarray, subjects: np.ndarray) -> list[float | None]:
    """Subject-cluster percentile intervals preserve dependence across photos."""
    _, clusters = np.unique(subjects, return_inverse=True)
    counts = np.bincount(clusters, weights=answered)
    hits = np.bincount(clusters, weights=correct)
    if not counts.sum():
        return [None, None]
    indices = np.random.default_rng(2026).integers(len(counts), size=(2000, len(counts)))
    numer = hits[indices].sum(axis=1)
    denom = counts[indices].sum(axis=1)
    keep = denom > 0
    return np.quantile(numer[keep] / denom[keep], (0.025, 0.975)).round(5).tolist()


def measure(
    rows: int,
    cols: int,
    results: list[Result],
    pools: list[list[Example]] | None,
    threshold: float,
) -> dict:
    layouts = {cam: layout(cam, rows, cols) for cam in RIGHT_BAY}

    def target(x: Example) -> str:
        return zone_at(layouts[x.camera], *x.target)

    reference = np.array([target(r.example) for r in results])
    subjects = np.array([r.example.subject for r in results])
    choices = [classify(r.peak, r.example.head, layouts[r.example.camera], threshold) for r in results]
    predictions = np.array([label for label, _ in choices])
    if pools is not None:
        control = np.array([Counter(map(target, pool)).most_common(1)[0][0] for pool in pools])

    labels = [*layouts[0].zones, "off", "unknown"]
    matrix = np.zeros((len(labels), len(labels)), dtype=int)
    for truth, predicted in zip(reference, predictions, strict=True):
        matrix[labels.index(truth), labels.index(predicted)] += 1

    on = reference != "off"
    answered = predictions != "unknown"
    hits = predictions == reference
    false_shelf = (~on) & answered & (predictions != "off")
    metrics = {
        "rows": rows,
        "cols": cols,
        "accuracy": rate(int(hits.sum()), int(answered.sum())),
        "coverage": rate(int(answered.sum()), len(results)),
        "correct": int(hits.sum()),
        "answered": int(answered.sum()),
        "withheld_reasons": dict(Counter(reason for value, reason in choices if value == "unknown")),
        "accuracy_ci": bootstrap(hits, answered, subjects),
        "positive_accuracy": rate(int((hits & on).sum()), int((on & answered).sum())),
        "positive_correct": int((hits & on).sum()),
        "positive_answered": int((answered & on).sum()),
        "positive_count": int(on.sum()),
        "positive_accuracy_ci": bootstrap(hits & on, answered & on, subjects),
        "false_shelf_rate": rate(int(false_shelf.sum()), int((~on).sum())),
        "false_shelf_count": int(false_shelf.sum()),
        "confusion": {"labels": labels, "matrix": matrix.tolist()},
    }
    if pools is not None:
        control_hits = (control == reference) & answered
        metrics["control_accuracy"] = rate(int(control_hits.sum()), int(answered.sum()))
        metrics["control_positive_accuracy"] = rate(
            int((control_hits & on).sum()), int((answered & on).sum())
        )
    return metrics


def summary(development: list[Example], results: list[Result], threads: int) -> dict:
    subjects = {r.example.subject for r in results}
    if subjects.intersection(x.subject for x in development):
        raise ValueError("The development and test participants must be disjoint.")
    pools = neighbors(development, results)
    times = [row.ms for row in results]
    sweep = []
    for threshold in sorted({0.0, 0.1, MIN_SCORE, 0.2, 0.3, 0.4, 0.5}):
        metrics = measure(2, 3, results, pools, threshold)
        sweep.append(
            {
                "threshold": threshold,
                **{
                    k: metrics[k]
                    for k in ("accuracy", "coverage", "positive_accuracy", "false_shelf_rate")
                },
            }
        )
    return {
        "dataset": "GOO-Real",
        "model": "Gaze-LLE",
        "split": "testdense",
        "shard": 3,
        "revision": REVISION,
        "images": len(results),
        "subjects": len(subjects),
        "cameras": len({r.example.camera for r in results}),
        "setup": "Still images with annotated head boxes. The right bay is marked in each camera view.",
        "median_ms": round(float(np.median(times)), 1),
        "p95_ms": round(float(np.percentile(times, 95)), 1),
        "threads": threads,
        "threshold": MIN_SCORE,
        "grids": [measure(r, c, results, pools, MIN_SCORE) for r, c in GRIDS],
        "sweep": sweep,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threads", type=int, choices=range(1, 5), default=3)
    parser.add_argument("--output", type=Path, default=CACHE / "gaze-results.json")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--development", action="store_true", help="Run a 96-photo development pilot only")
    mode.add_argument(
        "--compare-intel", action="store_true", help="Compare Intel GPU against the saved CPU pilot"
    )
    args = parser.parse_args()
    if importlib.util.find_spec("pyarrow") is None:
        parser.error("The benchmark needs the optional bench group. Add --group bench to uv run.")
    if not weights_ready():
        parser.error("Set up the local model first with uv run --extra local scripts/setup_gaze.py.")
    if args.compare_intel:
        from sightline.gaze.intel import setup_error

        if problem := setup_error():
            parser.error(problem)
    first_path = CACHE / "first.parquet"
    test_path = CACHE / "test.parquet"
    DEVELOPMENT.fetch(first_path)
    if args.compare_intel:
        print(json.dumps(compare_intel(first_path), indent=2))
        return
    if args.development:
        pilot = infer(first_path, "oneshot", 96, args.threads, CACHE / "development.jsonl")
        for t in (0, 0.1, MIN_SCORE, 0.2, 0.3, 0.4):
            scores = measure(2, 3, pilot, None, t)
            print(t, {k: scores[k] for k in ("accuracy", "coverage", "positive_accuracy")})
        return
    TEST.fetch(test_path)
    development = [row for row, _ in examples(first_path, "oneshot")]
    test = [row for row, _ in examples(test_path, "testdense")]
    if len(development) != 569 or len(test) != 512:
        raise RuntimeError("Unexpected number of GOO-Real rows.")
    results = infer(test_path, "testdense", len(test), args.threads, CACHE / "test.jsonl")
    if [r.example for r in results] != test:
        raise RuntimeError("Missing or mismatched test rows.")
    report = summary(development, results, args.threads)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
