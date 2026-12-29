"""Replay a local-first camera policy from published counts with the Python standard library."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = "e292158bacd15d4a86fcfb2d516a9043d4f48c8a665aceff85f34284f246bc03"
JOINT = "411cbb8262fb6b044c8e1b52756c71850878190b71cc3a96c14743155a90e436"
TARGETS = ["A1", "B1", "off"]
CHOICES = [*TARGETS, "unknown"]


def require(ok, part):
    if not ok:
        raise ValueError("Camera fallback mismatch in " + part)


def read(path):
    return json.loads(path.read_bytes())


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def collect(panel: Path, study):
    """Optional author check. Pair the three original logs without reading images or exposing rows."""
    require(read(panel / "results.json") == study, "source study")
    inputs = [read(panel / name)["groups"] for name in ("plan.json", "local.json", "replay.json")]
    cameras = []
    seen = set()
    for camera, *groups in zip(study["cameras"], *inputs, strict=True):
        counts, skips = Counter(), Counter()
        for photo, local, astra in zip(*(g["photos"] for g in groups), strict=True):
            t, g, a = photo["target"], local["zone"], astra["zone"]
            require(
                t in TARGETS
                and photo["id"] not in seen
                and photo["id"] == local["id"] == astra["id"]
                and (local | {"zone": None}) == (astra | {"zone": None}),
                "pairing",
            )
            seen.add(photo["id"])
            if local["head"] is None:
                require(g is None and a is None, "skip")
                skips[t] += 1
            else:
                require(g in CHOICES and a in CHOICES, "choice")
                counts[t, g, a] += 1
        require(skips == Counter(camera["skipped"]), "skipped targets")
        table = {t: [[counts[t, g, a] for a in CHOICES] for g in CHOICES] for t in TARGETS}
        cameras.append({"camera": camera["camera"], "local_by_astra": table})
    return {
        "schema": "sightline-camera-joint-v1",
        "study_sha256": STUDY,
        "panel_sha256": study["panel_sha256"],
        "order": CHOICES,
        "cameras": cameras,
    }


def score(camera, paired):
    require(camera["camera"] == paired["camera"], "camera")
    matrix = Counter()
    for t in TARGETS:
        table = paired["local_by_astra"][t]
        for i, key in enumerate(CHOICES):
            require(sum(table[i]) == camera["gaze"]["matrix"][t][key], "local rows")
            require(sum(row[i] for row in table) == camera["astra"]["matrix"][t][key], "Astra columns")
            for a, count in zip(CHOICES, table[i], strict=True):
                matrix[t, a if key == "unknown" else key] += count

    skipped = camera["skipped"]
    n = camera["selected"]
    require(matrix.total() + sum(skipped.values()) == n, "denominator")
    hits = sum(matrix[t, t] for t in TARGETS)
    held = sum(matrix[t, "unknown"] for t in TARGETS)
    wrong = matrix.total() - hits - held
    local = camera["gaze"]["summary"]
    return {
        "selected": n,
        "consulted": local["withheld"],
        "recovered": hits - local["correct"],
        "additional_errors": wrong - local["wrong"],
        "correct": hits,
        "wrong": wrong,
        "withheld": held,
        "skipped": sum(skipped.values()),
        "outside": skipped["off"] + sum(matrix["off", a] for a in CHOICES),
        "false_shelf": matrix["off", "A1"] + matrix["off", "B1"],
        "lower_intended": skipped["B1"] + sum(matrix["B1", a] for a in CHOICES),
        "lower_assigned": sum(matrix[t, "B1"] for t in TARGETS),
        "lower_matched": matrix["B1", "B1"],
    }


def verify(root=ROOT, panel=None):
    study = read(root / "docs/camera-results.json")
    joint = read(root / "docs/camera-joint.json")
    require(digest(study) == STUDY == joint["study_sha256"], "frozen camera study")
    require(digest(joint) == JOINT and joint["order"] == CHOICES, "frozen pairs")
    require(joint["panel_sha256"] == study["panel_sha256"], "panel")
    if panel is not None:
        require(collect(panel, study) == joint, "original logs")
    cameras = [score(c, j) for c, j in zip(study["cameras"], joint["cameras"], strict=True)]
    totals = {k: sum(c[k] for c in cameras) for k in cameras[0]}
    return {"all": totals, "cameras": cameras}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--panel", type=Path, help="Also reconstruct the paired counts from private logs."
    )
    print(json.dumps(verify(panel=parser.parse_args().panel), indent=2))
