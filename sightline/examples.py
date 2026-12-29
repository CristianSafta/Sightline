"""A read-only photo comparison, sourced exclusively from the bundled synthetic films."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sightline.demo import fixture_key, read_demo
from sightline.photos import review
from sightline.storage import SAMPLES, Missing, Store

SOURCES = ("demo", "subtle")


def batch_study(root: Path) -> dict:
    """Public synthetic fixtures only. Never read the operator's survey library."""
    folder = root / "docs"
    try:
        choices = json.loads((folder / "batch-results.json").read_bytes())
        replay = json.loads((folder / "batch-replay.json").read_bytes())
    except FileNotFoundError:
        raise Missing("No sample batch in this build.") from None
    return choices | {"replay": replay}


def sample_times(duration_ms: int) -> list[int]:
    return list(range(250, duration_ms, 2500))


def available(folder: Path | None) -> bool:
    return bool(folder and any((folder / "stills" / (sid + ".json")).is_file() for sid in SOURCES))


def picture_path(folder: Path | None, sid: str, at: int) -> Path:
    if (
        folder is None
        or sid not in SOURCES
        or at not in sample_times(20_000 if sid == "demo" else 10_000)
    ):
        raise Missing("That example picture is not part of this build.")
    dest = folder / "stills" / f"{sid}-{at:05}.jpg"
    if not dest.is_file():
        raise Missing("Example picture unavailable.")
    return dest


def rotated_picture(folder: Path | None, at: int) -> Path:
    """Companion pictures for the same instants, outside the main sample count."""
    if folder is None or at not in sample_times(20_000):
        raise Missing("Unknown moved-product picture.")
    path = folder / "stills" / f"rotation-{at:05}.jpg"
    if not path.is_file():
        raise Missing("The moved-product pictures are missing.")
    return path


def visit_study(root: Path, demo: Path | None) -> dict:
    """Bind both survey sets to the exact inputs and one common animation script."""
    if demo is None:
        raise Missing("No sample surveys in this build.")
    record = json.loads((root / "docs" / "visits.json").read_bytes())
    baseline = batch_study(root)["cases"]
    times = sample_times(20_000)
    targets = []
    for key, folder in (("original", demo), ("rotated", demo / "rotation")):
        _, clip, _, labels = read_demo(folder)
        expected = [labels[clip.times_ms().index(t)] for t in times]
        if targets and targets != expected:
            raise ValueError("Survey references differ.")
        targets = expected
        frames = record["inputs"]["images"][key]
        for t, shot, row in zip(times, frames, baseline, strict=True):
            if key == "original":
                path = picture_path(demo, "demo", t)
                if (
                    row["ms"] != t
                    or row["normalized_sha256"] != shot["normalized_sha256"]
                    or row["layout"]["head"] != shot["head"]
                    or row["layout"]["corners"] != record["reports"][0]["report"]["period"]["corners"]
                ):
                    raise ValueError("Row survey used different marks or image.")
            else:
                path = rotated_picture(demo, t)
            if shot["ms"] != t or hashlib.sha256(path.read_bytes()).hexdigest() != shot["image_sha256"]:
                raise ValueError("Sample survey inputs have changed.")
    return {
        "record": record,
        "targets": targets,
        "original_rows": [row["zone"] for row in baseline],
    }


def source_path(root: Path, sid: str) -> Path:
    if sid not in SOURCES:
        raise Missing("Unknown synthetic study.")
    media = next(k for k, v in SAMPLES.items() if v == sid)
    return root if media == "scene" else root / media


def photo_study(store: Store) -> dict:
    root = store.demo
    if not root or not available(root):
        raise Missing("This installation does not include the photo comparison.")
    photos = []
    grid = None
    for sid in SOURCES:
        path = root / "stills" / (sid + ".json")
        if not path.is_file():
            continue
        cases = json.loads(path.read_bytes())
        scene, clip, movie, reference = read_demo(source_path(root, sid))
        if cases["key"] != fixture_key(clip.layout, movie) or cases["schema"] != "sightline-stills-v1":
            raise ValueError("The study photographs belong to a different film.")
        if grid and grid.model_dump(exclude={"head"}) != clip.layout.model_dump(exclude={"head"}):
            raise ValueError("The photographs use different grids.")
        grid = clip.layout
        video = next(
            (
                r
                for r in store.detail(sid)["runs"]
                if r["id"] == sid + "-video" and r["bundled"] and r["status"] == "done"
            ),
            None,
        )
        if not video or video["result"]["metadata"]["source"] != "codex_video_review":
            raise Missing("The corresponding video review is unavailable.")
        for at, entry in zip(sample_times(movie.duration_ms), cases["cases"], strict=True):
            image = picture_path(root, sid, at)
            if (
                entry["ms"] != at
                or hashlib.sha256(image.read_bytes()).hexdigest() != entry["jpeg_sha256"]
            ):
                raise ValueError("Study photo differs from its record.")
            index = clip.times_ms().index(at)
            zone, reason = review.parse(grid, entry["check"], json.dumps(entry["answer"]))
            local = review.Prediction.model_validate(entry["gaze"])
            if local.zone not in {*grid.zones, "off", "unknown"}:
                raise ValueError("The local example uses a different shelf.")
            obs = video["result"]["observations"][index]
            photos.append(
                {
                    "sid": sid,
                    "title": scene["title"],
                    "ms": at,
                    "reference": reference[index],
                    "head": entry["head"],
                    "asset": f"/api/photo-study/{sid}/{at}.jpg",
                    "photo": {"zone": zone, "reason": reason, "choice": entry["answer"]["choice"]},
                    "gaze": local.model_dump(),
                    "video": {"zone": obs["zone"], "reason": obs["reason"]},
                    "jpeg_sha256": entry["jpeg_sha256"],
                    "guide_sha256": entry["guide_sha256"],
                }
            )
    if not grid:
        raise Missing("No completed photo examples.")
    return {
        "schema": "sightline-stills-v1",
        "layout": grid.model_dump(),
        "photos": photos,
        "reader": "GPT-6.3 Astra in Codex",
        "receipt": False,
        "method": "One isolated Codex reader per marked still. Video results from separate Codex reviews.",
        "photo_version": review.VERSION,
    }
