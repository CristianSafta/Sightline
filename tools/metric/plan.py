"""Frozen file selections shared by the optional METRIC download and offline replay."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = "b9145b7df7f70ef7e2f943017b92ccc707069fe92598471108056f628ed1a4bd"
FOLLOWUP = "405b6710e42b44d08c9859a51b465d5324e3a69ef298669266da88989476bd8c"
ARCHIVE = "https://zenodo.org/api/records/7976757/files/METRIC%20dataset.zip/content"
SIZE = 25_944_578_404
INDEX_SHA = "30d3b43b542a2cd0b369975b3a65d83c24751903ef3327984f6294e4998e03ec"
RIGS = ("kinectV2", "LiDARL515", "DepthD455")
DETECTOR = dict(opencv="4.14.0", dictionary="DICT_6X6_250", refinement="CORNER_REFINE_SUBPIX")
PANELS = {
    "small_workcell/camera1": tuple(2 + 5 * i // 2 for i in range(100)),
    "large_workcell/camera2": tuple(range(10, 241, 10)),
}
EXCLUDED = {1}.union(*PANELS.values())
CAMERA2 = tuple(i for i in (*range(65, 96), *range(231, 246)) if i not in EXCLUDED)
VISIBLE = {
    "small_workcell/camera1": tuple(i for i in (*range(3, 17), *range(151, 182)) if i not in EXCLUDED),
    "small_workcell/camera2": CAMERA2,
    "large_workcell/camera2": CAMERA2,
}
SOURCE = {
    "title": "METRIC - Multi-Eye To Robot Indoor Calibration Dataset",
    "authors": ["Davide Allegro", "Matteo Terreran", "Stefano Ghidoni"],
    "doi": "https://doi.org/10.5281/zenodo.7976757",
    "license": "https://creativecommons.org/licenses/by/4.0/",
    "archive": ARCHIVE,
    "archive_bytes": SIZE,
    "published_archive_md5": "a319a7549bc2246bcb97f53b59d7526b",
    "tail_sha256": INDEX_SHA,
    "changes": "Subset, camera parameters, encoder rotations and ArUco detections. No photos included.",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_text_bytes(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def check_plan(root=ROOT, *, visible=False):
    require(
        sha256(read_text_bytes(root / "docs/metric-protocol.md")).hexdigest() == PROTOCOL,
        "METRIC protocol changed",
    )
    if visible:
        require(
            sha256(read_text_bytes(root / "tools/metric/visibility.md")).hexdigest() == FOLLOWUP,
            "METRIC follow-up protocol changed",
        )


def folder(panel, rig):
    return f"METRIC dataset/real_data/{rig}/charuco/{panel}/"


def pairs(indices):
    n = len(indices) // 2
    return [(indices[j], indices[n + ((17 * j + 11) % n)]) for j in range(n)]
