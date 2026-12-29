"""Recheck measured QR field sizes with OpenCV, without Blender, Vite or image access."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = "2b384c59e30fcdc391b5d5db21bcf670548b5c5ac42f30da22251aa86aab0533"
RECORD = "523f78e71b139802380253baf726d7f7321ceb1afd5d158dd0f7a529e28ab68b"
CARDS = ("TL", "TR", "BR", "BL")
POSITIONS = {
    "front": [0, 2.75, 1.42],
    "left": [1.15, 2.65, 1.75],
    "high": [-0.90, 2.75, 2.40],
}
CONTROLS = ("small", "one-small", "raised")
VARIANTS = {
    "original": (1, 1),
    "larger": (1.05, 1.05),
    "smaller": (0.95, 0.95),
    "wider": (1.05, 1),
    "taller": (1, 1.05),
}
# Source coordinates in mm with image-down +Y. QR codes are allowed to extend outside the shelf.
BOARD = np.array([(0, 0), (1440, 0), (1440, 760), (0, 760)], np.float32)
UNIT = np.array([(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)], np.float64)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def compare(expected, actual):
    # OpenCV fits four correspondences using float32 input coordinates.
    # Accept <= 0.001 mm for lengths and <= 0.001 percentage point for differences.
    require(
        np.allclose(expected, actual, atol=0.001, rtol=0),
        "QR measurement disagrees with the image geometry.",
    )


def locations(quads):
    points = np.asarray(quads, np.float64)
    require(
        points.shape == (4, 4, 2) and (points >= 0).all() and (points <= 1).all(),
        "Invalid ink vertices.",
    )
    homogeneous = np.concatenate([points, np.ones((4, 4, 1))], axis=-1)
    diagonals = np.cross(homogeneous[:, :2], homogeneous[:, 2:])
    intersections = np.cross(diagonals[:, 0], diagonals[:, 1])
    require((np.abs(intersections[:, 2]) > 1e-12).all(), "Degenerate QR projection.")
    return intersections[:, :2] / intersections[:, 2, None]


def rectify(quads):
    points = np.asarray(quads, np.float64)
    centres = locations(points)
    transform = cv2.getPerspectiveTransform(centres.astype(np.float32), BOARD)
    require(np.isfinite(transform).all() and np.linalg.det(transform) != 0, "Singular shelf.")
    return cv2.perspectiveTransform(points, transform)


def quantities(points, ref=126.0):
    edges = np.linalg.norm(points - np.roll(points, 1, axis=1), axis=2)
    # Fit an affine map for each square with least squares, independently from the
    # browser's pairwise edge construction. Translations do not enter the lengths.
    matrices = [np.linalg.lstsq(UNIT, p, rcond=None)[0][:2, :] for p in points]
    axes = np.linalg.norm(matrices, axis=1)
    x, y = np.median(axes, axis=0)
    values = dict(
        min=edges.min(),
        max=edges.max(),
        median=np.median(edges),
        alongWidth=x,
        alongHeight=y,
        widthError=100 * (x / ref - 1),
        heightError=100 * (y / ref - 1),
        worst=np.max(np.abs(100 * (edges / ref - 1))),
    )
    return edges, axes, values


def check_one(row):
    points = rectify(row["quads"])
    edges, axes, _ = quantities(points)
    require(len(row["edges"]) == 4, "Expected all four cards.")
    for i, card in enumerate(row["edges"]):
        require(card["id"] == CARDS[i], "Wrong card order.")
        compare(np.roll(edges[i], -1), card["mm"])
        compare(np.median(edges[i]), card["median"])
        compare(axes[i], [card["alongWidth"], card["alongHeight"]])
    variants = dict(VARIANTS)
    if row["name"] == "small":
        variants["actualPrint"] = (1, 1)
    require(variants.keys() == row["measurement"].keys(), "Expected every scale variant.")
    for name, factors in variants.items():
        values = quantities(points * factors, 119.7 if name == "actualPrint" else 126)[2]
        saved = row["measurement"][name]
        require(values.keys() == saved.keys(), "Incomplete size check.")
        compare(list(values.values()), [saved[k] for k in values])


def summary(rows):
    measured = [row for row in rows if row["measurement"]]
    results = {}
    for name, factors in VARIANTS.items():
        desired = np.array([0 if x == 1 else 5 if x > 1 else -5 for x in factors])
        changed = unchanged = closer = flagged = ties = 0
        for row in measured:
            m = row["measurement"][name]
            for expected, observed in zip(desired, [m["widthError"], m["heightError"]], strict=True):
                if expected:
                    changed += 1
                    closer += int(abs(observed - expected) < abs(observed))
                    ties += int(abs(observed - expected) == abs(observed))
                else:
                    unchanged += 1
                    flagged += int(abs(observed) >= 2.5)
                    ties += int(abs(observed) == 2.5)
        results[name] = dict(
            changed=changed, closer=closer, unchanged=unchanged, flagged=flagged, ties=ties
        )
    return {"cases": len(rows), "measured": len(measured), "axes": results}


def check_render(row):
    name = row["name"]
    render = row["render"]
    require(
        render["camera"] == POSITIONS.get(name, POSITIONS["front"])
        and render["aim"] == [0, 0.015, 1.42],
        "Changed viewpoint.",
    )
    require(render["name"] == name and tuple(render["ink"]) == CARDS, "Unexpected rendered cards.")
    for key, meta in render["ink"].items():
        size = 119.7 if name == "small" else 113.4 if name == "one-small" and key == "TL" else 126
        lift = 40 if name == "raised" and key == "TR" else 0
        require(
            meta["printed_mm"] == size and meta["lift_mm"] == lift, "Wrong print or mounting control."
        )
    if name != "raised":
        actual = quantities(rectify([c["vertices"] for c in render["ink"].values()]))[0]
        for sides, meta in zip(actual, render["ink"].values(), strict=True):
            require(
                np.allclose(sides, meta["printed_mm"], rtol=0, atol=0.01),
                "Nominal projected code is inconsistent.",
            )


def verify(root=ROOT):
    docs = root / "docs"
    data = (docs / "card-scale.json").read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(data).hexdigest() == RECORD, "Changed QR scale evidence.")
    report = json.loads(data)
    plan = (docs / "scale-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    require(
        hashlib.sha256(plan).hexdigest() == PROTOCOL == report["protocol_sha256"],
        "Changed scale test plan.",
    )
    require(
        report["schema"] == "sightline-qr-scale/1"
        and (report["width_m"], report["height_m"], report["reference_mm"]) == (1.44, 0.76, 126),
        "Changed reference dimensions.",
    )
    reference = json.loads((docs / "marker-retry.json").read_bytes())
    require(
        report["scanner_sha256"] == reference["sha256"]
        and report["setup_sha256"] == reference["setup_sha256"],
        "Changed calibration scanner or source.",
    )
    original = reference["records"]
    cases = report["records"]
    require(
        [r["name"] for r in cases] == [r["name"] for r in original] + list(POSITIONS) + list(CONTROLS),
        "Unexpected scale test set.",
    )
    require(len({r["gray_sha256"] for r in cases}) == len(cases), "Duplicated scanner input.")
    ordinary = []
    for i, row in enumerate(cases):
        if i < len(original):
            trial = original[i]
            require(
                all(
                    row[k] == trial[k]
                    for k in ("width", "height", "found", "duplicates", "attempts", "reason")
                ),
                "Mismatched scanner output.",
            )
            if trial["expectation"] == "complete":
                require(("centres_px" in trial) == ("quads" in row), "Missing QR evidence.")
                if "quads" in row:
                    observed = locations(row["quads"]) * [1280, 720]
                    require(
                        np.allclose(observed, trial["centres_px"], rtol=0, atol=1e-5),
                        "Changed QR centres.",
                    )
                ordinary.append(row)
            else:
                require(row["measurement"] is None, "Negative control produced a measurement.")
        else:
            check_render(row)
        if row["measurement"] is None:
            require("edges" not in row and "unavailable" in row, "Incomplete case handling.")
        else:
            require(
                row["reason"] is None and not row["duplicates"] and tuple(row["found"]) == CARDS,
                "Measured a rejected scan.",
            )
            check_one(row)
    return {
        "earlier": summary(ordinary),
        "new": summary([r for r in cases if r["name"] in POSITIONS]),
        "controls": {r["name"]: r["measurement"] for r in cases if r["name"] in CONTROLS},
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
