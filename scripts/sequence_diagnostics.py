"""Exploratory paired target strata and predictions on unlabelled Retail Gaze frames."""

from __future__ import annotations

import argparse
import json
from collections import Counter

import numpy as np

from scripts.cross_store import CACHE, PICKS, ROOT, observations, ordered, read_runs
from scripts.detector_transfer import CONDITION, RESULTS
from scripts.paired import SEED
from scripts.retail_sequences import targets

REPORT = ROOT / "docs" / "sequence-diagnostics.json"
DRAWS = 10000


def joint(rows, model, scope):
    """Keep every participant in the draw, including those with no shared answers."""
    if scope not in ("all", "on", "off"):
        raise ValueError("Unknown target filter.")
    participants = sorted({r["subject"] for r in rows})
    counts = np.zeros((len(participants), 4), np.int64)
    for r in rows:
        target = r["target"]
        if scope != "all" and (target == "off") != (scope == "off"):
            continue
        a, g = r["astra"], r[model]
        if a in (None, "unknown") or g in (None, "unknown"):
            continue
        # Both correct, Astra alone, local alone, neither.
        counts[participants.index(r["subject"]), 2 * int(a != target) + int(g != target)] += 1
    n = int(counts.sum())
    wins, ac, gc, neither = counts.sum(axis=0).tolist()
    contributors = int((counts.sum(axis=1) > 0).sum())
    result = dict(
        answered=n,
        astra_correct=wins + ac,
        gaze_correct=wins + gc,
        both_correct=wins,
        astra_only=ac,
        gaze_only=gc,
        both_wrong=neither,
        contributing_participants=contributors,
        valid_draws=0,
        difference_ci=None,
    )
    if contributors:
        p = len(participants)
        draws = counts[np.random.default_rng(SEED).integers(0, p, size=(DRAWS, p))].sum(axis=1)
        samples = draws[draws.sum(axis=1) > 0]
        result["valid_draws"] = len(samples)
        if contributors > 1:
            delta = (samples[:, 1] - samples[:, 2]) / samples.sum(axis=1)
            result["difference_ci"] = np.quantile(delta, [0.025, 0.975]).tolist()
    return result


def assignment_counts(all_choices, scored):
    """Compare distributions without inventing targets where the annotation is absent."""
    if Counter(scored) - Counter(all_choices):
        raise ValueError("Scored choices are not a subset of the original decisions.")

    def summarize(counts):
        n = counts.total()
        return dict(
            total=n,
            cell=n - counts["off"] - counts["unknown"],
            off=counts["off"],
            unknown=counts["unknown"],
        )

    source, known = Counter(all_choices), Counter(scored)
    return dict(all=summarize(source), labelled=summarize(known), unlabelled=summarize(source - known))


def calculate():
    sessions = ordered()
    record = json.loads(PICKS.read_bytes())
    reference = targets()
    result = {"bootstrap_seed": SEED, "draws": DRAWS, "strata": {}, "predictions": {}}
    for name, path, condition in (
        ("detector", RESULTS, CONDITION),
        ("flow", CACHE / "local.jsonl", None),
    ):
        local = read_runs(sessions, path, condition)
        count, rows = observations(sessions, record, local, reference)
        if name == "detector":
            astra = [v for block in record["blocks"] for session in block for v in session]
            if len(astra) != count:
                raise ValueError("Incomplete first pass.")
            result["predictions"]["astra"] = assignment_counts(astra, [row["astra"] for row in rows])
            result["strata"]["control"] = {s: joint(rows, "control", s) for s in ("all", "on", "off")}
        result["strata"][name] = {s: joint(rows, "tracked", s) for s in ("all", "on", "off")}
        choices = [entry[1] for records in local.values() for entry in records]
        result["predictions"][name] = assignment_counts(choices, [row["tracked"] for row in rows])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    result = calculate()
    if parser.parse_args().write:
        REPORT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    elif result != json.loads(REPORT.read_bytes()):
        raise SystemExit("Published results differ.")
    for key, study in result["strata"].items():
        print(key, study["off"])
    print(result["predictions"])
