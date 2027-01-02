"""Run PaGE on the 672 Retail Gaze frames selected for the matched detector study.

Run python -m scripts.page_transfer predict, then python -m scripts.page_transfer score.
Prediction only opens images, grid geometry, frozen detector boxes and the model.
Per-frame estimates and cache keys stay under .local. Scoring exports aggregates.
"""

import argparse
import hashlib
import json
from dataclasses import asdict

from scripts import check_detector, cross_store, detector_transfer, retail_sequences
from scripts.page_retail import compare, predict
from scripts.sequence_diagnostics import assignment_counts, joint
from sightline.gaze import page
from sightline.gaze.estimate import Peak, classify

CACHE = cross_store.CACHE / "page"
OUTPUT = cross_store.ROOT / "docs" / "page-transfer.json"


def frames():
    """Replay the frozen CPU detector and tracker once for the exact sampled positions."""
    groups = cross_store.ordered()
    cross_store.verify_selection(groups)
    for session in retail_sequences.sessions():
        sid = session.index
        view = groups[sid][1]
        grid = cross_store.layout(sid, view[0].head)
        selected = cross_store.positions(len(view))
        for i, (frame, head, _) in enumerate(check_detector.replay(session)):
            if frame.key != view[i].key:
                raise ValueError("Detector and image sequences differ.")
            if i in selected:
                yield sid, i, frame, head, grid


def run(model):
    if (model.device, model.backend) != ("Intel GPU", "OpenVINO FP16"):
        raise ValueError("Reproduce the moving shopper benchmark with SIGHTLINE_DEVICE=intel-gpu.")
    CACHE.mkdir(parents=True, exist_ok=True)
    profile = {
        "version": page.VERSION,
        "detector": detector_transfer.CONDITION,
        "inputs": cross_store.fingerprint(),
        "selection": cross_store.SAMPLE_SHA256,
        "runtime": f"{model.device} · {model.backend}",
    }
    previous = CACHE / "profile.json"
    if previous.exists() and json.loads(previous.read_bytes()) != profile:
        raise ValueError("Use a separate cache for a different inference configuration.")
    previous.write_text(json.dumps(profile), encoding="utf-8")
    for n, (sid, index, frame, head, _) in enumerate(frames(), 1):
        path = CACHE / f"{sid}-{index}.json"
        rgb = frame.rgb()
        signature = hashlib.sha256(rgb).hexdigest()
        key = [sid, index, list(head) if head is not None else None, signature]
        if path.exists():
            if json.loads(path.read_bytes())["input"] != key:
                raise ValueError("Cached PaGE results have different inputs.")
            continue
        peak = asdict(predict(model, rgb, head)) if head is not None else None
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps({"input": key, "peak": peak}, allow_nan=False), encoding="utf-8")
        temp.replace(path)
        if n % 32 == 0 or n == 1:
            print(f"Retail Gaze {n} / 672", flush=True)


def score():
    profile = json.loads((CACHE / "profile.json").read_bytes())
    if (
        profile["version"] != page.VERSION
        or profile["runtime"] != "Intel GPU · OpenVINO FP16"
        or profile["detector"] != detector_transfer.CONDITION
        or profile["inputs"] != cross_store.fingerprint()
        or profile["selection"] != cross_store.SAMPLE_SHA256
    ):
        raise ValueError("Cached PaGE inputs differ from the detector study.")
    groups = cross_store.ordered()
    archived = cross_store.read_runs(groups, detector_transfer.RESULTS, detector_transfer.CONDITION)
    selected = {sid: [] for sid in groups}
    choices = []
    for sid, index, frame, head, grid in frames():
        data = json.loads((CACHE / f"{sid}-{index}.json").read_bytes())
        signature = hashlib.sha256(frame.rgb()).hexdigest()
        original = archived[sid][len(selected[sid])]
        if (
            data["input"] != [sid, index, list(head) if head is not None else None, signature]
            or (data["peak"] is None) != (head is None)
            or original[0] != index
            or original[3] != (head is not None)
        ):
            raise ValueError("PaGE and the original detector run must use the same inputs.")
        choice = classify(Peak(**data["peak"]), head, grid)[0] if head is not None else "unknown"
        selected[sid].append((index, choice, None, head is not None))
        choices.append(choice)
    labels = json.loads(cross_store.PICKS.read_bytes())
    refs = retail_sequences.targets()
    n, rows = cross_store.observations(groups, labels, selected, refs)
    _, previous = cross_store.observations(groups, labels, archived, refs)
    if n != 672 or len(rows) != 579:
        raise ValueError("The matched Retail Gaze study requires 579 labelled and 93 unlabelled images.")
    for r, old in zip(rows, previous, strict=True):
        if any(r[k] != old[k] for k in ("target", "view", "ordinal", "subject", "astra")):
            raise ValueError("Scored rows are out of order.")
        r["gaze"] = old["tracked"]
    page_labels = [r["tracked"] for r in rows]
    matched = compare(
        [r["target"] for r in rows],
        [r["subject"] for r in rows],
        {"astra": [r["astra"] for r in rows], "gaze": [r["gaze"] for r in rows], "page": page_labels},
        include_outside=True,
    )
    return {
        "profile": profile,
        "sampled": n,
        "matched": matched,
        "share_error": cross_store.share_error(rows, "tracked"),
        "predictions": assignment_counts(choices, page_labels),
        "strata": {s: joint(rows, "tracked", s) for s in ("all", "on", "off")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["predict", "score"])
    if parser.parse_args().step == "predict":
        run(page.load())
    else:
        result = score()
        OUTPUT.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print(result["matched"]["models"])
