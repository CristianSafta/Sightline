"""Validate image evidence and summarize visibility after checking the 3D geometry."""

from __future__ import annotations

import argparse
import json
import math
from hashlib import sha256
from pathlib import Path

if __package__:
    from . import glance_plan as plan
    from .glance_audit import geometry_checks, hashed, in_frame, need
else:
    import glance_plan as plan
    from glance_audit import geometry_checks, hashed, in_frame, need

PUBLISHED = "2bfa399a7c67bba46918180231aa730e9c3d4ccb14f9db3517b9fb8dd856830d"


def eye_box(a, b):
    """Outward-rounded union of visible pupil projections plus 16 px per side."""
    points = [
        eye["pupil_px"]
        for row in (a, b)
        for eye_name, eye in row["eyes"].items()
        if eye["camera_front"] == eye_name
    ]
    xs, ys = zip(*points, strict=True)
    return [
        math.floor(min(xs)) - 16,
        math.floor(min(ys)) - 16,
        math.ceil(max(xs)) + 16,
        math.ceil(max(ys)) + 16,
    ]


def valid_pair(a, b, info):
    box = info["eye_box_px"]
    need(box == eye_box(a, b) and in_frame(box), "Changed eye region")
    x, y, u, v = box
    width = (u - x) * (v - y)
    total = info["changed_px"]
    eyes = info["eye_changed_px"]
    bright = info["changed_ge12_px"]
    local = info["eye_changed_ge12_px"]
    peak = info["peak_delta"]
    inside = info["eye_peak_delta"]
    outside = info["outside_peak_delta"]
    need(
        all(type(i) is int for i in [*box, total, eyes, bright, local, peak, inside, outside]),
        "Invalid pixel counts",
    )
    need(
        0 < local <= eyes <= width
        and local <= bright <= total <= 1280 * 720
        and 0 <= bright - local <= total - eyes <= 1280 * 720 - width,
        "Inconsistent pixel counts",
    )
    need(
        peak == max(inside, outside)
        and 12 <= inside <= peak <= 255
        and 0 <= outside
        and ((outside >= 12) == (bright > local)),
        "Inconsistent pixel peaks",
    )
    need(set(info["can_mae"]) == set(plan.EYES), "Missing drink statistics")
    inner = info["eye_mae"]
    rest = info["outside_mae"]
    need(
        all(
            isinstance(v, (float, int)) and 0 <= v <= peak
            for v in [rest, inner, info["hand_mae"], *info["can_mae"].values()]
        ),
        "Invalid pixel differences",
    )
    need(inner > rest and inner <= inside and rest <= outside, "Unlocalized eye signal")


def summarize(document):
    result = geometry_checks(document)
    evidence = {k: v for k, v in document.items() if k != "summary"}
    payload = json.dumps(evidence, sort_keys=True, separators=(",", ":"), allow_nan=False)
    result["measurements_sha256"] = sha256(payload.encode("utf-8")).hexdigest()
    rows = document["rows"]
    result["max_bone_error_mm"] = round(
        max(e["bone_error_mm"] for row in rows.values() for e in row["eyes"].values()), 6
    )
    result["max_link_error_mm"] = round(max(row["link_mm"] for row in rows.values()), 6)
    rays = {
        (tuple(e["origin_m"]), tuple(e["ray"])) for row in rows.values() for e in row["eyes"].values()
    }
    need(len(rays) == 12, "Repeated sightlines changed")
    result["distinct_pupil_rays"] = len(rays)
    result["head_pitch_deg"] = {
        bias: round(
            -math.degrees(math.asin(rows[plan.key(("aisle", bias, "N", "A"))]["head_forward"][2])), 3
        )
        for bias in plan.BIASES
    }
    pairs = document["pairs"]
    need(set(pairs) == {plan.key(block) for block in plan.BLOCKS}, "Missing pair")
    for field in ("sha256", "rgb_sha256"):
        values = [rows[name][field] for name in sorted(rows)]
        need(
            len(set(values)) == len(rows) and all(hashed(v) for v in values), "Duplicate or invalid hash"
        )
        key = "ordered_" + field
        result[key] = sha256(b"".join(bytes.fromhex(v) for v in values)).hexdigest()
    for case in plan.BLOCKS:
        a, b = [rows[plan.key((*case, k))] for k in plan.EYES]
        valid_pair(a, b, pairs[plan.key(case)])
    for camera, view in result["views"].items():
        relevant = [v for k, v in pairs.items() if k.startswith(camera + "-")]

        def limits(field, samples=relevant):
            values = [p[field] for p in samples]
            return [min(values), max(values)]

        cans = [
            item for k, v in rows.items() if k.startswith(camera + "-") for item in v["drinks"].values()
        ]

        def near_y(bias, eye, cam=camera):
            return rows[plan.key((cam, bias, "N", eye))]["eyes"]["REye"]["pupil_px"][1]

        vertical = [near_y("up", "B"), near_y("down", "A")]
        need(vertical[0] < vertical[1], "Absolute pupil height cue changed")
        view.update(
            min_sampled_can_fraction=round(min(d["visible"][0] / d["visible"][1] for d in cans), 6),
            min_wordmark_band_fraction=round(min(d["band"][0] / d["band"][1] for d in cans), 6),
            near_pupil_y_px=dict(up_head_B=vertical[0], down_head_A=vertical[1]),
            eye_changed_ge12_px=limits("eye_changed_ge12_px"),
            changed_px=limits("changed_px"),
            eye_mae=limits("eye_mae"),
            outside_mae=limits("outside_mae"),
            total_ge12_px=sum(p["changed_ge12_px"] for p in relevant),
            eye_total_ge12_px=sum(p["eye_changed_ge12_px"] for p in relevant),
            max_hand_mae=max(p["hand_mae"] for p in relevant),
            max_can_mae=max(max(p["can_mae"].values()) for p in relevant),
        )
    return result


def verify(document, frames=None):
    summary = summarize(document)
    need(summary == document["summary"], "Study summary does not match checked pairs")
    if frames is not None:
        if __package__:
            from .glance_pixels import sample
        else:
            from glance_pixels import sample
        files, pairs = sample(frames, document)
        for key, values in files.items():
            need(
                all(document["rows"][key][k] == v for k, v in values.items()),
                "Different picture at " + key,
            )
        need(pairs == document["pairs"], "Different measured pixels")
    return summary


def examine(path, frames=None):
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if path.resolve() == (plan.HERE / "audit.json").resolve():
        need(sha256(data).hexdigest() == PUBLISHED, "Published audit changed")
    return verify(json.loads(data), frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, default=plan.HERE / "audit.json")
    parser.add_argument("--frames", type=Path)
    args = parser.parse_args()
    print(json.dumps(examine(args.record, args.frames), indent=2))


if __name__ == "__main__":
    main()
