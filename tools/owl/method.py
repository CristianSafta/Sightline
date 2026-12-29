"""OWLv2 rules shared between the optional reader and the offline numerical replay."""

from __future__ import annotations

import math
from pathlib import Path

from tools.soup.cases import REF_SHA, sha
from tools.soup.score import dump
from tools.soup.source import ROOT, need

PHRASE = "red and cream tomato soup can"
CROP = (304, 279, 360, 368)
CROP_SHA = "3e47ac91ca66ffd71baeee5eed3974032fadbe6e488f41048ce08c0917b2ef03"
CUTOFF = {"text": 0.10, "image": 0.90}
THREADS = 3
PATCHES = 60 * 60
WIDTH, HEIGHT = 640, 480
FROZEN = (
    "docs/owl-protocol.md",
    "tools/owl/method.py",
    "tools/owl/run.py",
    "tools/owl/weights.py",
    "tools/owl/requirements.txt",
)


def fingerprint(root: Path = ROOT) -> dict:
    return {p: sha((root / p).read_bytes().replace(b"\r\n", b"\n")) for p in FROZEN}


def fingerprint_sha(root: Path = ROOT) -> str:
    return sha(dump(fingerprint(root)))


def crop(reference: bytes):
    import io

    from PIL import Image

    need(sha(reference) == REF_SHA, "Wrong first frame")
    with Image.open(io.BytesIO(reference)) as source:
        exemplar = source.convert("RGB").crop(CROP)
    need(sha(exemplar.tobytes()) == CROP_SHA, "Wrong product crop")
    return exemplar


def finite(value) -> bool:
    return type(value) in (float, int) and math.isfinite(value)


def center(box: list[float]) -> list[int] | None:
    """Map the winning continuous center in the padded square to its containing source pixel."""
    need(isinstance(box, list) and len(box) == 4, "Box format")
    need(all(finite(t) and 0 <= t <= 1 for t in box), "Box outside unit square")
    cx, cy, w, h = box
    need(w > 0 and h > 0, "Empty box")
    side = max(WIDTH, HEIGHT)
    x, y = math.floor(cx * side), math.floor(cy * side)
    return [x, y] if x < WIDTH and y < HEIGHT else None


def decision(mode: str, raw: dict) -> dict:
    need(mode in CUTOFF, "Unknown query")
    need(set(raw) == {"box", "logit", "patch"}, "Wrong observation fields")
    need(type(raw["patch"]) is int and 0 <= raw["patch"] < PATCHES, "Patch index")
    logit = raw["logit"]
    need(finite(logit), "Nonfinite detection")
    z = math.exp(-abs(logit))
    score = (1 if logit >= 0 else z) / (1 + z)
    pixel = center(raw["box"])
    # Keep the stored display value portable across platforms. Threshold the unrounded score.
    point = pixel if score >= CUTOFF[mode] else None
    return {"center": pixel, "score": round(score, 10), "point": point}
