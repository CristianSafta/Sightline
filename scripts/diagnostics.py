"""Recompute paired shelf diagnostics from frozen choices and local predictions.

Run `python -m scripts.diagnostics` from the project root. No images or network
access are needed. Only aggregate counts and participant intervals are exported.
"""

from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import extension, paired
from scripts.benchmark_gaze import CACHE, ROOT, Result, layout, read_results
from sightline.gaze.estimate import classify
from sightline.geometry import zone_at

OUTPUT = ROOT / "docs" / "diagnostics.json"
DRAWS = 10_000
SEED = 712301
# Digest of ordered annotations and both frozen decisions, excluding timing and raw scores.
PANEL_SHA256 = "f3d38efbdffef7e099a982eeb86856276701932453e2ef0d9b1cd16950b26d03"
ZONES = layout(0, 2, 3).zones
ROWS = ["upper", "lower"]
COLUMNS = ["left", "middle", "right"]
LABELS = [*ZONES, "off", "unknown"]


@dataclass(frozen=True)
class Observation:
    subject: int
    camera: int
    truth: str
    astra: str
    gaze: str


def align(rows: list[Result], pilot: dict, followup: dict) -> tuple[list[Observation], int]:
    """Validate the archived first passes before combining the two study phases."""
    if len(rows) != 512 or pilot["seed"] != paired.SEED or followup["seed"] != extension.SEED:
        raise ValueError("Expected the complete 512-row run and the original sampling seeds.")
    examples = [r.example for r in rows]
    indices = [paired.select(examples), *extension.blocks(examples)]
    choices = [pilot["picks"], *followup["groups"]]
    if sorted(i for group in indices for i in group) != list(range(len(rows))):
        raise ValueError("The pilot and extension must partition the test rows.")

    panel, digest_rows = [], []
    for group, answers in zip(indices, choices, strict=True):
        paired.verify_choices(answers, len(group))
        for i, choice in zip(group, answers, strict=True):
            x = examples[i]
            cfg = layout(x.camera, 2, 3)
            truth = zone_at(cfg, *x.target)
            gaze = classify(rows[i].peak, x.head, cfg)[0]
            digest_rows.append([x.subject, x.camera, x.head, x.target, truth, choice, gaze])
            panel.append(Observation(x.subject, x.camera, truth, choice, gaze))
    serialized = json.dumps(digest_rows, separators=(",", ":")).encode("ascii")
    if hashlib.sha256(serialized).hexdigest() != PANEL_SHA256:
        raise ValueError("The row order, labels or predictions differ from the frozen study.")
    return panel, len(indices[0])


class Bootstrap:
    """Reuse identical participant draws for both methods and every slice of a panel."""

    def __init__(self, subjects: list[int], draws: int):
        ids, self.index = np.unique(subjects, return_inverse=True)
        self.size = len(ids)
        sampled = np.random.default_rng(SEED).integers(self.size, size=(draws, self.size))
        # A row of weights is the multiplicity of each participant in one bootstrap sample.
        self.weights = np.zeros_like(sampled)
        np.add.at(self.weights, (np.arange(draws)[:, None], sampled), 1)

    def counts(self, values: np.ndarray) -> np.ndarray:
        return np.bincount(self.index, weights=values, minlength=self.size).astype(np.int64)

    def interval(self, values: np.ndarray, eligible: np.ndarray) -> list[float] | None:
        """Percentile interval for a rate or paired rate difference on eligible images."""
        denom = self.weights @ self.counts(eligible)
        valid = denom > 0
        if not valid.any():
            return None
        numer = self.weights @ self.counts(values * eligible)
        return np.quantile(numer[valid] / denom[valid], [0.025, 0.975]).tolist()


def breakdown(truth: np.ndarray, predictions: dict[str, np.ndarray]) -> tuple[dict, dict]:
    """Collapse fixed six-cell decisions without moving grid lines or rerunning inference."""
    totals, confusion = {}, {}
    for level, zones in [
        ("row", [ROWS[ord(z[0]) - ord("A")] for z in ZONES]),
        ("column", [COLUMNS[int(z[1]) - 1] for z in ZONES]),
        ("zone", list(ZONES)),
    ]:
        names = [*dict.fromkeys(zones), "off", "unknown"]
        codes = dict(zip(LABELS, [names.index(z) for z in [*zones, "off", "unknown"]], strict=True))
        reference = [codes[value] for value in truth]
        totals[level] = {
            "labels": names,
            "reference": np.bincount(reference, minlength=len(names)).tolist(),
        }
        confusion[level] = {"labels": names}
        for method, guesses in predictions.items():
            counts = np.zeros((len(names), len(names)), dtype=int)
            np.add.at(counts, (reference, [codes[value] for value in guesses]), 1)
            totals[level][method] = counts.sum(axis=0).tolist()
            confusion[level][method] = counts.tolist()
    return totals, confusion


def summarize(panel: list[Observation], draws: int = DRAWS) -> dict:
    if not panel or draws < 1:
        raise ValueError("A panel and a positive number of draws are required.")
    if any(r.truth not in LABELS[:-1] or r.astra not in LABELS or r.gaze not in LABELS for r in panel):
        raise ValueError("Unexpected reference or choice.")
    boot = Bootstrap([r.subject for r in panel], draws)
    truth = np.array([r.truth for r in panel])
    camera = np.array([r.camera for r in panel])
    a = np.array([r.astra for r in panel])
    g = np.array([r.gaze for r in panel])
    all_images = np.ones(len(panel), dtype=bool)
    on = truth != "off"
    shared = (a != "unknown") & (g != "unknown")
    agree = shared & (a == g)
    a_hit, g_hit = a == truth, g == truth
    methods = {
        "astra": a,
        "gaze": g,
        "cascade": np.where(g == "unknown", a, g),
        "agreement": np.where(agree, a, "unknown"),
    }

    def contrast(mask, left, right):
        delta = left.astype(int) - right.astype(int)
        return {
            "difference": float(delta[mask].mean()) if mask.any() else None,
            "difference_ci": boot.interval(delta, mask),
        }

    def joint(mask):
        eligible = mask & shared
        return {
            "answered": int(eligible.sum()),
            "astra_correct": int((eligible & a_hit).sum()),
            "gaze_correct": int((eligible & g_hit).sum()),
            "both_correct": int((eligible & a_hit & g_hit).sum()),
            "astra_only": int((eligible & a_hit & ~g_hit).sum()),
            "gaze_only": int((eligible & ~a_hit & g_hit).sum()),
            "both_wrong": int((eligible & ~a_hit & ~g_hit).sum()),
            "agreement": int((eligible & agree).sum()),
            **contrast(eligible, a_hit, g_hit),
        }

    def resolution(mask):
        # A correct "off" call counts at every level. An incorrect "off" counts at none.
        selected = mask & shared
        result = {"answered": int(selected.sum()), "labels": ["bay", "row", "column", "zone"]}
        for key in ("astra", "gaze"):
            correct = paired.evaluate(truth[selected].tolist(), methods[key][selected].tolist())
            result[key] = [correct[name] for name in ("bay", "row", "column", "correct")]
        return result

    def false_shelf(mask):
        # Off-bay references with an abstention remain in the denominator.
        eligible = mask & ~on
        assigned = {key: (pred != "off") & (pred != "unknown") for key, pred in methods.items()}
        result = {"total": int(eligible.sum())}
        for key, called in assigned.items():
            result[key] = int((called & eligible).sum())
            result[f"{key}_ci"] = boot.interval(called, eligible)
        return {**result, **contrast(eligible, assigned["astra"], assigned["gaze"])}

    totals, confusion = breakdown(truth, methods)
    by_camera = []
    for value in np.unique(camera):
        mask = camera == value
        by_camera.append(
            {
                "camera": int(value),
                "images": int(mask.sum()),
                "joint": joint(mask),
                "joint_on": joint(mask & on),
                "false_shelf": false_shelf(mask),
            }
        )
    by_column = []
    for i, column in enumerate(COLUMNS, 1):
        mask = np.isin(truth, [f"A{i}", f"B{i}"])
        by_column.append({"column": column, "images": int(mask.sum()), "joint": joint(mask)})

    per_subject = boot.counts(shared * (a_hit.astype(int) - g_hit.astype(int)))
    answered = boot.counts(shared)
    remainder = answered.sum() - answered
    valid = remainder > 0
    leave_one_out = (per_subject.sum() - per_subject[valid]) / remainder[valid]
    return {
        "images": len(panel),
        "participants": boot.size,
        "joint": joint(all_images),
        "joint_on": joint(on),
        "joint_resolution": resolution(all_images),
        "joint_on_resolution": resolution(on),
        "participant_check": {
            "astra_better": int((per_subject > 0).sum()),
            "gaze_better": int((per_subject < 0).sum()),
            "tied": int(((per_subject == 0) & (answered > 0)).sum()),
            "no_joint_answers": int((answered == 0).sum()),
            "leave_one_out_range": [float(leave_one_out.min()), float(leave_one_out.max())]
            if len(leave_one_out)
            else None,
        },
        "agreement": {
            **paired.evaluate(truth.tolist(), methods["agreement"].tolist()),
            "accuracy_ci": boot.interval(a_hit, agree),
            "on_accuracy_ci": boot.interval(a_hit, agree & on),
            "zone_calls": int((agree & (a != "off")).sum()),
        },
        "false_shelf": false_shelf(all_images),
        "by_camera": by_camera,
        "by_column": by_column,
        "totals": totals,
        "confusion": confusion,
    }


def report() -> dict:
    rows = read_results(CACHE / "test.jsonl")
    paired.verify_order([r.example for r in rows])
    panel, split = align(
        rows,
        json.loads(paired.PICKS.read_text(encoding="utf-8")),
        json.loads(extension.EXTRA.read_text(encoding="utf-8")),
    )
    return {
        "bootstrap": {"unit": "participant", "seed": SEED, "draws": DRAWS, "percentiles": [2.5, 97.5]},
        "difference": "Astra minus Gaze-LLE, in fractions",
        "matrix_axes": ["reference", "prediction"],
        "pilot_seed": paired.SEED,
        "extension_seed": extension.SEED,
        "pilot": summarize(panel[:split]),
        "extension": summarize(panel[split:]),
        "full": summarize(panel),
    }


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(report(), indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT}")
