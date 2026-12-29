"""Generate the paired exposures specified in docs/anchor-protocol.md."""

from __future__ import annotations

import json
import subprocess
from hashlib import sha256
from itertools import product
from pathlib import Path

import cv2 as cv
import numpy as np

from scripts.markers import pattern
from tools.domain import audit
from tools.domain.audit import require, transform, unit
from tools.domain.portal import square

EYES = list(product((-0.78, 0.35, 0.72, 1.09, 2.22), (0.42, 1.08), (2.85, 3.35, 4.10)))
SHIFTS = [(0, 0), (0.375, 0.625), (0.75, 0.25)]
SIDES = (80, 160, 240)
A = [0.35, 0.55, 0.04]
B = [1.08, 0.23, 0.26]
SHELF_MARKS = dict(TL=[0, 0.76, 0], TR=[1.44, 0.76, 0], BR=[1.44, 0, 0], BL=[0, 0, 0])
PROTOCOL = "3357a580c0d14f09c9267db2c1fc85c5c2efd752b7ae53e8e86acdeaa805d419"


def protocol(root: Path):
    data = (root / "docs/anchor-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    require(sha256(data).hexdigest() == PROTOCOL, "Anchor protocol changed")


def cv_from_shelf(eye):
    back = unit(np.asarray(eye) - [0.72, 0.38, 0])
    right = unit(np.cross([0.0, 1.0, 0.0], back))
    tilt = {2.85: -4, 3.35: 0, 4.10: 4}[eye[-1]]
    rotation = np.column_stack((right, np.cross(back, right), back))
    roll = cv.Rodrigues(np.array([0, 0, np.deg2rad(tilt)]))[0]
    return audit.CV_FROM_GL @ np.linalg.inv(transform(rotation @ roll, eye))


def draw(frames, camera, name, centre, side):
    """Project one ink square plus quiet zone, reusing samples between phases."""
    modules = pattern(name)
    require(modules.shape == (29, 29), "Unexpected marker version")
    local = camera @ transform(np.eye(3), centre)
    ideal = audit.project(square(side) * (29 / 21), local)
    start = np.floor(ideal.min(axis=0)).astype(int) - 2
    stop = np.ceil(ideal.max(axis=0)).astype(int) + 2
    x0, y0 = np.maximum(start, 0)
    x1, y1 = np.minimum(stop, [1280, 720])
    require(x1 > x0 and y1 > y0, "Marker outside image")
    w, h = x1 - x0, y1 - y0
    x = x0 + (np.arange(-6, w * 8) + 0.5) / 8
    y = y0 + (np.arange(-6, h * 8)[:, None] + 0.5) / 8
    plane = audit.K @ local[:3, [0, 1, 3]]
    u, v, d = (a * x + b * y + c for a, b, c in np.linalg.inv(plane))
    factor = 21000 / (side * d)
    col = np.floor(14.5 + u * factor).astype(int)
    row = np.floor(14.5 - v * factor).astype(int)
    inside = (col >= 0) & (row >= 0) & (col < 29) & (row < 29)
    samples = np.full(row.shape, 128, np.uint8)
    samples[inside] = modules[row[inside], col[inside]]
    for frame, (dx, dy) in zip(frames, SHIFTS, strict=True):
        i, j = 6 - int(dy * 8), 6 - int(dx * 8)
        mask = inside[i : i + 8 * h, j : j + 8 * w].reshape(h, 8, w, 8).any(axis=(1, 3))
        patch = samples[i : i + 8 * h, j : j + 8 * w].reshape(h, 8, w, 8)
        roi = frame[y0:y1, x0:x1]
        require(not (roi[mask] != 128).any(), "Overlapping cards")
        roi[mask] = np.rint(patch.mean(axis=(1, 3))[mask]).astype(np.uint8)
    return [bool(np.any((ideal + s < 0) | (ideal + s > [1280, 720]))) for s in SHIFTS]


def render(eye):
    camera = cv_from_shelf(eye)
    shelf = np.full((len(SHIFTS), 720, 1280), 128, np.uint8)
    clipped = [[] for _ in SHIFTS]
    for label, centre in SHELF_MARKS.items():
        for i, cut in enumerate(draw(shelf, camera, label, centre, 120)):
            if cut:
                clipped[i].append(label)
    blank = np.full_like(shelf, 128)
    cuts_b = draw(blank, camera, "BR", B, 160)
    frames = [shelf]
    pair_clips = []
    for side in SIDES:
        frame = blank.copy()
        cuts_a = draw(frame, camera, "TL", A, side)
        frames.append(frame)
        pair_clips.append(
            [(["TL"] if u else []) + (["BR"] if v else []) for u, v in zip(cuts_a, cuts_b, strict=True)]
        )
    for i, phase in enumerate(SHIFTS):
        for j, group in enumerate(frames):
            cut = clipped[i] if j == 0 else pair_clips[j - 1][i]
            yield dict(shelf=j == 0, shift=phase, clipped=cut), group[i].tobytes()


def capture(root: Path, eyes=EYES):
    protocol(root)
    out = []
    for first in range(0, len(eyes), 3):
        block = eyes[first : first + 3]
        specs, frames = zip(*(f for eye in block for f in render(eye)), strict=True)
        raw = json.dumps(specs, separators=(",", ":")).encode() + b"\n" + b"".join(frames)
        scan = subprocess.run(
            ["node", "tools/domain/anchors.mjs"],
            cwd=root,
            input=raw,
            capture_output=True,
            timeout=120,
            check=True,
        )
        decoded = json.loads(scan.stdout)
        require(sha256(raw).hexdigest() == decoded["sha256"], "Wrong scanner input")
        values = iter(decoded["frames"])
        for eye, phase in product(block, SHIFTS):
            out.append(
                dict(
                    eye_m=list(eye),
                    phase_px=list(phase),
                    shelf=next(values),
                    pairs=[next(values) for _ in SIDES],
                )
            )
        require(next(values, None) is None, "Extra frames")
    return dict(protocol=PROTOCOL, sides_mm=list(SIDES), observations=out)


def encode(data):
    return (json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n").encode()
