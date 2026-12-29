"""Decode each original still and localize changes within each fixed-head gaze pair."""

from __future__ import annotations

import json
from hashlib import sha256

import numpy as np
from PIL import Image

if __package__:
    from . import glance_plan as plan
    from . import glance_proof as replay
    from .glance_audit import read
else:
    import glance_plan as plan
    import glance_proof as replay
    from glance_audit import read

need = replay.need


def decode(path):
    with Image.open(path, formats=["PNG"]) as frame:
        need(
            frame.size == (1280, 720) and frame.mode == "RGB" and frame.n_frames == 1,
            "Expected one 1280 by 720 RGB original",
        )
        image = np.asarray(frame)
    need(image.shape == (720, 1280, 3) and image.dtype == np.uint8, "Bad RGB samples")
    return image


def mean(values):
    return round(float(values.mean()), 8)


def pixels(box):
    x0, y0, x1, y1 = np.rint(box).astype(int)
    need(0 <= x0 < x1 <= 1280 and 0 <= y0 < y1 <= 720, "Invalid pixel region")
    return np.s_[y0:y1, x0:x1]


def difference(a, b, images):
    first, second = images
    delta = np.abs(first.astype(np.int16) - second)
    strongest = delta.max(axis=2)
    eye_box = replay.eye_box(a, b)
    area = pixels(eye_box)
    window = strongest[area]
    mask = np.ones(strongest.shape, dtype=bool)
    mask[area] = False
    return dict(
        eye_box_px=eye_box,
        changed_px=int(np.count_nonzero(strongest)),
        eye_changed_px=int(np.count_nonzero(window)),
        changed_ge12_px=int(np.count_nonzero(strongest >= 12)),
        eye_changed_ge12_px=int(np.count_nonzero(window >= 12)),
        peak_delta=int(strongest.max()),
        eye_peak_delta=int(window.max()),
        outside_peak_delta=int(strongest[mask].max()),
        eye_mae=mean(delta[area]),
        outside_mae=mean(delta[mask]),
        hand_mae=mean(delta[pixels(a["hand_box"])]),
        can_mae={k: mean(delta[pixels(d["box"])]) for k, d in a["drinks"].items()},
    )


def one_pair(frames, document, block):
    keys = [plan.key((*block, k)) for k in plan.EYES]
    rows = [document["rows"][k] for k in keys]
    photos = [decode(frames / (k + ".png")) for k in keys]
    hashes = {
        k: dict(
            sha256=sha256((frames / (k + ".png")).read_bytes()).hexdigest(),
            rgb_sha256=sha256(image.tobytes(order="C")).hexdigest(),
        )
        for k, image in zip(keys, photos, strict=True)
    }
    return hashes, difference(*rows, photos)


def sample(frames, document):
    expected = {plan.key(case) + ".png" for case in plan.CASES}
    need({f.name for f in frames.glob("*.png")} == expected, "Unexpected or missing still")
    files = {}
    pairs = {}
    for case in plan.BLOCKS:
        photo, summary = one_pair(frames, document, case)
        files.update(photo)
        pairs[plan.key(case)] = summary
    return files, pairs


def record(output, document):
    """Join checked images to the exact measurements used for rendering."""
    source = output / "geometry.json"
    pin = read(output / "record.json")
    need(
        read(source) == document
        and pin["geometry"] == sha256(source.read_bytes()).hexdigest()
        and pin["spec"] == document["spec"],
        "Different geometry or settings",
    )
    registry = read(output / "files.json")
    files, pairs = sample(output / "frames", document)
    need(set(registry) == set(files), "Incomplete renders")
    rows = {}
    for key, row in document["rows"].items():
        need(
            registry[key] == dict(signature=row["signature"], sha256=files[key]["sha256"]),
            "Wrong pose or PNG at " + key,
        )
        rows[key] = {**row, **files[key]}
    result = {**document, "rows": rows, "pairs": pairs}
    result["summary"] = replay.summarize(result)
    destination = output / "audit.json"
    temporary = destination.with_suffix(".pending")
    # Keep one portable record. Machine-specific scratch paths never enter it.
    temporary.write_text(
        json.dumps(result, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    replay.examine(temporary, output / "frames")
    temporary.replace(destination)
    return result["summary"]
