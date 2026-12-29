"""Sensitivity of the cross-pose reference to a displaced eye midpoint.

The default audit reads only docs/turn-calibration.json and uses standard
Python. Private recomputation requires the original scales.json measurements.
See docs/turn-calibration.md for the derivation and limits.
"""

import argparse
import hashlib
import json
import math
from itertools import combinations, product
from pathlib import Path
from typing import NamedTuple

from tools.turn_pairs.design import EDGES, GROUPS, PAIRS, POSES, SAME

ROOT = Path(__file__).resolve().parents[2]
FILE = Path("docs/turn-calibration.json")
DIGEST = "fa758d254ce44f9ab4880315af3fc6408d8230928bf10c66658d7189a1e4dca1"
RADII = (0, 1, 5, 10, 20)
MODELS = ("independent", "shared")
SAMPLE = dict(people=50, frames=300, blocks=150, changes=300, controls=300)
SOURCE = "Gaze4HRI, Sezer et al., CC BY 4.0, https://gazeforhri.github.io/"
SCHEMA = "sightline-turn-calibration/1"


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _vector(v):
    _require(
        isinstance(v, (list, tuple))
        and len(v) == 3
        and all(type(t) in (float, int) and math.isfinite(t) for t in v),
        "Expected a finite 3-vector",
    )
    return tuple(v)


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def _rotation(rows):
    _require(isinstance(rows, (tuple, list)) and len(rows) == 3, "Expected three rotation rows")
    a, b, c = map(_vector, rows)
    det = _dot(a, (b[1] * c[2] - b[2] * c[1], b[2] * c[0] - b[0] * c[2], b[0] * c[1] - b[1] * c[0]))
    _require(
        det > 0
        and all(
            abs(_dot(u, v) - (i == j)) < 1e-12 for i, u in enumerate(rows) for j, v in enumerate(rows)
        ),
        "Expected a proper rotation",
    )
    return rows


def _local(rotation, vector):
    return tuple(_dot(col, vector) for col in zip(*rotation, strict=True))


def _subtract(a, b):
    return tuple(x - y for x, y in zip(_vector(a), _vector(b), strict=True))


class Projection(NamedTuple):
    angle: float
    distance: float
    horizontal: float
    height: float
    gradient: tuple[float, float, float]


def project(vector, head, camera=None):
    """Down angle in radians and its derivative for head-local eye displacement.

    Vector points from eye to marker in world coordinates in metres.
    The head and optional camera rotations map local axes to world axes.
    """
    v = _vector(vector)
    if camera is not None:
        v = _local(_rotation(camera), v)
    x, y, z = v
    h, r = math.hypot(x, y), math.hypot(*v)
    _require(0 < h <= r and math.isfinite(r), "Undefined marker direction")
    # The eye moves in the opposite direction to the marker-minus-eye ray.
    g = (-x * z / (h * r * r), -y * z / (h * r * r), h / (r * r))
    if camera is not None:
        g = tuple(_dot(row, g) for row in camera)
    return Projection(math.atan2(-z, h), r, h, abs(z), _local(_rotation(head), g))


def error_bounds(a, b, mm):
    """Upper bounds in radians for the error of a pitch difference.

    Independent offsets may differ in every frame. One shared offset stays
    fixed in the participant's head coordinates across the two exposures.
    """
    _require(type(mm) in (float, int) and math.isfinite(mm) and mm >= 0, "Invalid radius")
    e = mm / 1000
    _require(e < min(a.horizontal, b.horizontal), "Offset could reach a vertical ray")
    independent = sum(math.asin(e / p.distance) for p in (a, b))
    curvature = sum(max(1, (p.height + e) / (p.horizontal - e)) / (p.distance - e) ** 2 for p in (a, b))
    shared = e * math.dist(a.gradient, b.gradient) + 0.5 * e**2 * curvature
    return independent, min(independent, shared)


def _frames(scales):
    names = {f"{g}-{p}" for g, p in product(GROUPS, POSES.values())}
    _require(set(scales) == names, "Unexpected selection of participants or poses")
    frames = {}
    for g in GROUPS:
        offsets = []
        for p, marker in product(POSES, "25"):
            record = scales[f"{g}-{POSES[p]}"]["h" + marker]["measurement"]
            eye, head = record["eye_world_m"], record["head_rotation"]
            ray = _subtract(record["target_world_m"], eye)
            frames[g, p, marker] = project(ray, head), project(ray, head, record["camera_rotation"])
            offsets.append(_local(head, _subtract(eye, record["head_world_m"])))
        # This checks the fixed transform in the supplied measurements.
        # It does not estimate the calibration error of a real person's eyes.
        _require(
            max(math.dist(a, b) for a, b in combinations(offsets, 2)) < 1e-9,
            "Inconsistent head-local eye midpoint",
        )
    return frames


def _score(frames, mm):
    margins = {k: [] for k in MODELS}
    histogram = {k: [0, 0, 0] for k in MODELS}
    for g, (p, q) in product(GROUPS, PAIRS):
        count = dict.fromkeys(MODELS, 0)
        for edge in EDGES:
            values = {k: [] for k in MODELS}
            for a, b in zip(frames[g, p, edge[0]], frames[g, q, edge[1]], strict=True):
                delta = b.angle - a.angle
                if edge not in SAME:
                    delta *= 1 if edge == "25" else -1
                    _require(delta > 0, "Unexpected H5 versus H2 order")
                for model, bound in zip(MODELS, error_bounds(a, b, mm), strict=True):
                    value = abs(delta) + bound if edge in SAME else delta - bound
                    values[model].append(math.degrees(value))
            for model in MODELS:
                if edge in SAME:
                    count[model] += max(values[model]) <= 1
                else:
                    margins[model].append(min(values[model]))
        for model in MODELS:
            histogram[model][count[model]] += 1
    result = {"mm": mm}
    for model in MODELS:
        hist, ordered = histogram[model], margins[model]
        result[model] = dict(
            minimumMarginDeg=math.floor(min(ordered) * 1_000_000) / 1_000_000,
            orderedChanges=sum(x > 0 for x in ordered),
            closeControls=hist[1] + 2 * hist[2],
            blocksByCloseControls=hist,
        )
    return result


def calculate(scales):
    """Use six numeric midpoint records per person. Ignore detector outputs."""
    frames = _frames(scales)
    return dict(
        schema=SCHEMA, source=SOURCE, sample=SAMPLE.copy(), rows=[_score(frames, mm) for mm in RADII]
    )


def _counts(row):
    fields = {"minimumMarginDeg", "orderedChanges", "closeControls", "blocksByCloseControls"}
    _require(type(row) is dict and set(row) == fields, "Unexpected bound fields")
    margin, ordered, close, hist = (
        row["minimumMarginDeg"],
        row["orderedChanges"],
        row["closeControls"],
        row["blocksByCloseControls"],
    )
    _require(type(margin) is float and 0 < margin <= 180, "Invalid margin")
    _require(
        type(ordered) is int and ordered == SAMPLE["changes"], "Positive margin requires all changes"
    )
    _require(
        type(hist) is list
        and len(hist) == 3
        and all(type(n) is int and n >= 0 for n in hist)
        and sum(hist) == SAMPLE["blocks"],
        "Invalid block counts",
    )
    _require(type(close) is int and close == hist[1] + 2 * hist[2], "Inconsistent close controls")
    return margin, close, hist[1] + hist[2], hist[2]


def audit(data):
    """Check the public denominators, arithmetic and nesting of the bounds."""
    _require(
        type(data) is dict
        and set(data) == {"schema", "source", "sample", "rows"}
        and data["schema"] == SCHEMA
        and data["source"] == SOURCE,
        "Unexpected calibration summary",
    )
    _require(
        data["sample"] == SAMPLE and all(type(n) is int for n in data["sample"].values()),
        "Invalid sample",
    )
    rows = data["rows"]
    _require(type(rows) is list and len(rows) == len(RADII), "Missing displacement scenario")
    previous = {}
    for mm, row in zip(RADII, rows, strict=True):
        _require(
            type(row) is dict
            and set(row) == {"mm", *MODELS}
            and type(row["mm"]) is int
            and row["mm"] == mm,
            "Invalid displacement scenario",
        )
        now = {k: _counts(row[k]) for k in MODELS}
        if mm == 0:
            _require(
                row["independent"] == row["shared"] and now["shared"][1:] == (242, 135, 107),
                "Baseline differs from the original geometry",
            )
        for key in previous:
            _require(
                all(x <= y for x, y in zip(now[key], previous[key], strict=True)),
                "A larger displacement cannot improve a bound",
            )
        _require(
            all(x <= y for x, y in zip(now["independent"], now["shared"], strict=True)),
            "Shared bound weaker than independent bound",
        )
        previous = now


def verify(root=ROOT):
    """Read only the public JSON. This audit cannot reconstruct private rays."""
    raw = (Path(root) / FILE).read_bytes().replace(b"\r\n", b"\n")
    _require(hashlib.sha256(raw).hexdigest() == DIGEST, "Calibration digest mismatch")
    data = json.loads(raw)
    audit(data)
    return data


def _recompute(work):
    if work is None:
        from tools.elevation.packets import WORK

        work = WORK
    data = calculate(json.loads((Path(work) / "scales.json").read_bytes()))
    audit(data)
    return data


def publish(data, root=ROOT):
    """Create the pinned JSON once. Refuse to overwrite existing results."""
    audit(data)
    raw = (json.dumps(data, indent=2, allow_nan=False) + "\n").encode("utf-8")
    _require(hashlib.sha256(raw).hexdigest() == DIGEST, "Recomputed bounds differ from the pin")
    with (Path(root) / FILE).open("xb") as output:
        output.write(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--replay", action="store_true", help="Compare with the private numeric measurements."
    )
    mode.add_argument("--publish", action="store_true", help="Create the public JSON if absent.")
    parser.add_argument("--work", type=Path, help="Private directory containing scales.json.")
    args = parser.parse_args()
    if args.work is not None and not (args.replay or args.publish):
        parser.error("--work requires --replay or --publish")
    if args.publish:
        publish(_recompute(args.work))
    data = verify()
    if args.replay:
        _require(_recompute(args.work) == data, "Recomputed calibration summary differs")
    print("300 changes, 300 controls, 150 blocks. Minimum margin in degrees and close controls.")
    for row in data["rows"]:
        print(
            f"{row['mm']:2} mm",
            *(f"{k} {row[k]['minimumMarginDeg']:.6f}, {row[k]['closeControls']}" for k in MODELS),
        )


if __name__ == "__main__":
    main()
