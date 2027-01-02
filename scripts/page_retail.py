"""Evaluate PaGE on the exact GOO-Real inputs used by the two archived readers.

Run python -m scripts.page_retail after scripts.benchmark_gaze and PaGE setup.
Per-picture outputs stay under .local. Only aggregates leave that directory.
"""

import json
import math
import time
from dataclasses import asdict
from itertools import combinations

import cv2
import numpy as np

from scripts import benchmark_gaze as bench
from scripts import diagnostics, extension, paired
from sightline.gaze import page as page_model
from sightline.gaze.estimate import classify, peak_from

OUTPUT = bench.ROOT / "docs" / "page-retail.json"
PREDICTIONS = bench.CACHE / "page-test.jsonl"
METRICS = ["bay", "row", "column", "correct"]


def predict(model, rgb, head):
    heat, inside = model.predict(rgb, head)
    if (
        heat.shape != (64, 64)
        or not np.isfinite(heat).all()
        or not 0 <= heat.min() <= heat.max() <= 1
        or np.ptp(heat) < 1e-6
        or not 0 <= inside <= 1
    ):
        raise ValueError("Invalid PaGE output. Check the local model.")
    return peak_from(heat, float(inside))


def infer(model, path, expected):
    temporary = PREDICTIONS.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as cache:
        pictures = bench.examples(path, "testdense", images=True)
        for i, (previous, (example, encoded)) in enumerate(zip(expected, pictures, strict=True), 1):
            if previous.example != example:
                raise ValueError("Head box or row alignment differs from the original study.")
            rgb = cv2.imdecode(np.frombuffer(encoded, np.uint8), cv2.IMREAD_COLOR_RGB)
            start = time.perf_counter()
            peak = predict(model, rgb, example.head)
            result = bench.Result(example, peak, (time.perf_counter() - start) * 1000)
            cache.write(json.dumps(asdict(result), allow_nan=False) + "\n")
            if i % 32 == 0 or i == 1:
                cache.flush()
                print(f"GOO-Real {i} / 512", flush=True)
    temporary.replace(PREDICTIONS)
    return bench.read_results(PREDICTIONS)


def compare(truth, subjects, methods, draws=diagnostics.DRAWS, *, include_outside=False):
    """Score each method on all inputs and compare on explicitly matched answers."""
    expected = np.asarray(truth)
    if len(subjects) != len(truth) or not set(truth) <= set(diagnostics.LABELS[:-1]):
        raise ValueError("Invalid references.")
    guesses = {key: np.asarray(values) for key, values in methods.items()}
    if any(len(v) != len(truth) or not set(v) <= set(diagnostics.LABELS) for v in guesses.values()):
        raise ValueError("Invalid predictions.")
    boot = diagnostics.Bootstrap(subjects, draws)

    def resolution(keys, eligible):
        mask = np.logical_and.reduce([eligible, *(guesses[k] != "unknown" for k in keys)])
        result = {"answered": int(mask.sum())}
        delta_ci = {}
        for key in keys:
            hits = paired.evaluate(expected[mask].tolist(), guesses[key][mask].tolist())
            result[key] = [hits[name] for name in METRICS]
        for a, b in combinations(keys, 2):
            delta = (guesses[a] == expected).astype(int) - (guesses[b] == expected)
            delta_ci[f"{a}_minus_{b}"] = boot.interval(delta, mask)
        return {**result, "difference_ci": delta_ci}

    groups = {"shared": tuple(guesses)}
    groups.update({f"{a}_{b}": (a, b) for a, b in combinations(guesses, 2)})
    result = {
        "images": len(truth),
        "participants": boot.size,
        "models": {k: paired.evaluate(truth, values) for k, values in methods.items()},
    }
    for name, keys in groups.items():
        result[name] = resolution(keys, np.ones(len(truth), dtype=bool))
        result[name + "_on"] = resolution(keys, expected != "off")
        if include_outside:
            result[name + "_off"] = resolution(keys, expected == "off")
    return result


def summarize(panel, page):
    truth = [r.truth for r in panel]
    methods = {"astra": [r.astra for r in panel], "gaze": [r.gaze for r in panel], "page": page}
    result = compare(truth, [r.subject for r in panel], methods)
    result["cascade"] = paired.evaluate(
        truth, [r.astra if p == "unknown" else p for r, p in zip(panel, page, strict=True)]
    )
    return result


def report(rows, page, development, device, threads):
    items = [r.example for r in rows]
    paired.verify_order(items)
    if [r.example for r in page] != items:
        raise ValueError("PaGE rows must match the same 512 photos in order.")
    panel, split = diagnostics.align(
        rows, json.loads(paired.PICKS.read_bytes()), json.loads(extension.EXTRA.read_bytes())
    )
    order = paired.select(items) + [i for group in extension.blocks(items) for i in group]
    predictions = [
        classify(r.peak, r.example.head, bench.layout(r.example.camera, 2, 3))[0]
        for r in (page[i] for i in order)
    ]
    totals, confusion = diagnostics.breakdown(
        np.array([r.truth for r in panel]), {"page": np.array(predictions)}
    )
    by_camera = []
    for cam in sorted({r.camera for r in panel}):
        other = [
            v for r, v in zip(panel, predictions, strict=True) if r.camera == cam and r.truth == "off"
        ]
        by_camera.append(
            {"camera": cam, "total": len(other), "page": sum(p not in ("unknown", "off") for p in other)}
        )
    return {
        "model": "PaGE ViT-S+ Distill",
        "checkpoint_sha256": page_model.FILES["model.safetensors"].sha256,
        "code_sha256": page_model.CODE.sha256,
        "mean_distance": {
            key: sum(math.dist(r.peak.point, r.example.target) for r in predictions) / len(predictions)
            for key, predictions in (("gaze", rows), ("page", page))
        },
        "device": device,
        "panel_sha256": diagnostics.PANEL_SHA256,
        "metrics": METRICS,
        "bootstrap": {
            "unit": "participant",
            "draws": diagnostics.DRAWS,
            "seed": diagnostics.SEED,
            "metric": "exact accuracy difference",
            "percentiles": [2.5, 97.5],
        },
        "full": summarize(panel, predictions),
        "pilot": summarize(panel[:split], predictions[:split]),
        "extension": summarize(panel[split:], predictions[split:]),
        "bias": {"totals": totals, "confusion": confusion, "false_by_camera": by_camera},
        "local": {**bench.summary(development, page, threads), "model": "PaGE ViT-S+ Distill"},
    }


def main():
    import torch

    test = bench.CACHE / "test.parquet"
    first = bench.CACHE / "first.parquet"
    if not bench.TEST.verified(test) or not bench.DEVELOPMENT.verified(first):
        raise SystemExit("Reproduce the original GOO-Real benchmark to get both verified shards.")
    rows = bench.read_results(bench.CACHE / "test.jsonl")
    paired.verify_order([r.example for r in rows])
    model = page_model.load()
    if (model.device, model.backend) != ("CPU", "PyTorch FP32"):
        raise ValueError("Reproduce the still-photo benchmark with SIGHTLINE_DEVICE=cpu.")
    results = infer(model, test, rows)
    development = [r for r, _ in bench.examples(first, "oneshot")]
    result = report(
        rows, results, development, f"{model.device} · {model.backend}", torch.get_num_threads()
    )
    OUTPUT.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(result["full"])


if __name__ == "__main__":
    main()
