"""Shared source pins, read-only reference checks and atomic output publication."""

import hashlib
import json
import struct
from pathlib import Path

import motion

SOURCE = Path(__file__).resolve().parent
SCENE = SOURCE.parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    temporary = path.with_suffix(".pending")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_assets(folder):
    expected = read(SOURCE / "assets.json")
    changed = [
        name
        for name, sha in expected.items()
        if not (folder / name).is_file() or digest(folder / name) != sha
    ]
    if changed:
        raise ValueError(f"Missing or changed scene inputs in {folder}: {', '.join(changed)}")
    return expected


def source_hashes():
    dependencies = (
        "actor.py",
        "design.py",
        "render.py",
        "shelf.py",
        "subtle.py",
        "subtle_rig.py",
        "reach/reach.py",
    )
    paths = [SCENE / name for name in dependencies]
    # Keep the job independent of a machine's checkout path. Include all
    # scripts that can change measured geometry, poses or rendered pixels.
    paths.extend(
        SOURCE / name
        for name in (
            "worker.py",
            "transfer_io.py",
            "motion.py",
            "fixture.py",
            "geometry.py",
            "hand.py",
            "frames.py",
            "validation.py",
        )
    )
    return {path.relative_to(SCENE).as_posix(): digest(path) for path in paths}


def inputs(output):
    return dict(
        source_hashes=source_hashes(),
        asset_hashes=read(SOURCE / "assets.json"),
        measurement_hashes={
            name: digest(output / name)
            for name in ("AB_checks.json", "frame_map.json", "events.json", "ui.json")
        },
    )


def check_png(path):
    with path.open("rb") as stream:
        header = stream.read(24)
        stream.seek(-12, 2)
        end = stream.read(12)
    if header[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", header[16:]) != motion.SIZE:
        raise ValueError(f"Bad header or dimensions for {path}")
    if end != b"\0\0\0\0IEND\xaeB\x60\x82":
        raise ValueError(f"Missing trailer for {path}")
    return digest(path)


def resume(path, entries, key):
    if key not in entries or not path.is_file():
        return False
    try:
        return check_png(path) == entries[key]["sha256"]
    except (OSError, ValueError, struct.error):
        return False
