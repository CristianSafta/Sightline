"""Check the decoded lossless RGB sources and quantify incidental lighting changes."""

from hashlib import sha256

import numpy as np
from PIL import Image
from timing import FOCUS, PREFIX, SLOTS, file
from verify_customer import need


def decode(root, key):
    with Image.open(root / key, formats=["PNG"]) as image:
        need(
            image.size == (1280, 720) and image.mode == "RGB" and image.n_frames == 1,
            "Expected one RGB picture",
        )
        image.load()
        return np.asarray(image)


def area(box):
    x0, y0, x1, y1 = np.rint(box).astype(int)
    need(0 <= x0 < x1 <= 1280 and 0 <= y0 < y1 <= 720, "Bad projected region")
    return np.s_[y0:y1, x0:x1]


def difference(root, geometry, i):
    keys = [file("look" + k, i) for k in SLOTS]
    a, b = (geometry["frames"][key] for key in keys)
    need(a["hand_box_px"] == b["hand_box_px"], "Different projected hands")
    view, other = (decode(root, key) for key in keys)
    delta = np.abs(view.astype(np.int16) - other)
    regions = dict(
        head_a=a["head_box_px"],
        head_b=b["head_box_px"],
        hand=a["hand_box_px"],
        berry=a["drinks"]["A"]["projection"]["body_box_px"],
        apple=a["drinks"]["B"]["projection"]["body_box_px"],
    )
    return dict(
        frame=i,
        image=float(delta.mean()),
        **{k: float(delta[area(rect)].mean()) for k, rect in regions.items()},
    )


def grip_differences(root, geometry):
    """Compare fixed rectangles at the first full grip against other poses."""
    result = {}
    for slot in SLOTS:
        section = "reach" + slot
        reference = file(section, 67 - PREFIX)
        roi = area(geometry["frames"][reference]["hand_box_px"])
        grip = decode(root, reference)[roi].astype(np.int16)
        result[slot] = {}
        for frame in (55, 66, 71, 100):
            sample = decode(root, file(section, frame - PREFIX))[roi]
            result[slot][str(frame)] = float(np.abs(grip - sample).mean())
        need(result[slot]["71"] == 0.0, "Grip hold changed")
    return result


def report(root, geometry, groups, *, rgb_hashes=None):
    samples = {}
    for group in groups:
        pixels = decode(root, group[0])
        raw = sha256(pixels).hexdigest()
        for key in group:
            samples[key] = raw
    records = [difference(root, geometry, i) for i in range(FOCUS[0], FOCUS[1] + 1)]
    ranges = {
        k: [min(r[k] for r in records), max(r[k] for r in records)] for k in records[0] if k != "frame"
    }
    digest = sha256(b"".join(bytes.fromhex(samples[k]) for k in sorted(samples))).hexdigest()
    if rgb_hashes is not None:
        rgb_hashes.update(samples)
    return dict(
        frames=len(samples),
        decoded=len(groups),
        unique_rgb=len(set(samples.values())),
        sorted_source_rgb_sha256=digest,
        opening_frame_12_mean_absolute_channel_delta=records[12],
        range_by_opening_frame=ranges,
        grip_box_mean_absolute_channel_delta_from_frame_67=grip_differences(root, geometry),
    )
