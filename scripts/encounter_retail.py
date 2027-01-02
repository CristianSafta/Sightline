"""Evaluate the unassisted local video workflow on the private Retail Gaze cache.

Run predict, then score. Never download, upload to a provider, or export per-person results.
See docs/encounter-local.md for the fixed evaluation protocol.
"""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from uuid import uuid4

import av
import cv2
import numpy as np

from scripts import retail_sequences as retail
from scripts.benchmark_gaze import bootstrap
from scripts.retail_sequences import HEIGHT, WIDTH
from scripts.verify_encounter_local import run, session
from sightline.__main__ import auto_device
from sightline.encounters.models import TICKS, Reading, Sample, sample_times
from sightline.media import FPS

RECORDS = retail.CACHE / "automatic"
CPU_RECORDS = retail.CACHE / "automatic-cpu"
RADII = (40, 80, 120)
VERSION = "sightline.retail-automatic.v1"


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def _make_clip(source: retail.Session, path: Path) -> None:
    # One scene image per indexed tick. No overlays, labels or head crops.
    with av.open(path, mode="w", format="mp4") as movie:
        stream = movie.add_stream("libx264", rate=FPS)
        codec = stream.codec_context
        codec.width, codec.height = WIDTH, HEIGHT
        codec.pix_fmt, codec.thread_count = "yuv420p", 2
        codec.options = {"crf": "15", "preset": "veryfast", "g": str(FPS)}
        for index, item in enumerate(source.frames):
            frame = av.VideoFrame.from_ndarray(item.rgb(), format="rgb24")
            frame.time_base = Fraction(1, FPS)
            frame.pts = index
            movie.mux(stream.encode(frame))
        movie.mux(stream.encode())


def _alignment(source: retail.Session, path: Path) -> float:
    """Compare every processed tick with the expected original, including unlabeled gaps."""
    worst = 0.0
    with av.open(path) as movie:
        require(len(movie.streams) == 1, "Expected one silent video stream.")
        for tick, (original, frame) in enumerate(zip(source.frames, movie.decode(video=0), strict=True)):
            require(frame.pts * frame.time_base == Fraction(tick, FPS), "Unexpected frame clock.")
            rgb = frame.to_ndarray(format="rgb24")
            require(rgb.shape == (HEIGHT, WIDTH, 3), "Unexpected picture geometry.")
            difference = cv2.absdiff(original.rgb(), rgb)
            worst = max(worst, float(np.mean(difference)))
    require(worst < 8.0, "A decoded picture differs substantially from its source.")
    return worst


def _path(folder: Path, source: retail.Session) -> Path:
    return folder / f"{source.index:02d}.json"


def checked_clock(n: int, duration_ms: int) -> None:
    # MP4 edit lists can differ by a millisecond even when every PTS is identical.
    nearest = round(n * 1000 / FPS)
    require(
        abs(duration_ms - nearest) <= 1 and sample_times(duration_ms) == sample_times(nearest),
        "Unexpected duration or sampling clock.",
    )


def predict(folder: Path = RECORDS) -> None:
    """Run only the local worker. A failed run cannot replace a complete older run."""
    auto_device()
    sources = retail.sessions()
    cv2.setNumThreads(1)
    multipart = "video/mp4"
    folder.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="local-check-") as root:
        work = Path(root)
        clip = work / "sequence.mp4"
        predictions = []
        with session(work / "library") as client:
            ready = client.get("/api/catalog").raise_for_status().json()
            require(ready["gaze"] and ready["detector"], "Install both local models.")
            for i, source in enumerate(sources, 1):
                _make_clip(source, clip)
                with clip.open("rb") as stream:
                    files = {"file": ("visit.mp4", stream, multipart)}
                    mid = client.post("/api/uploads", files=files).raise_for_status().json()["id"]
                movie = client.app.state.store.path(mid)
                alignment = _alignment(source, movie)
                report = run(client, str(i), mid)
                checked_clock(len(source.frames), report["duration_ms"])
                predictions.append(
                    {
                        "index": source.index,
                        "frames": len(source.frames),
                        "duration_ms": report["duration_ms"],
                        "max_pixel_mae": alignment,
                        "result": report["lanes"]["local"]["result"],
                    }
                )
                client.delete("/api/encounters/" + report["id"]).raise_for_status()
                print(f"Processed {i}/{len(sources)} sessions locally.", flush=True)
        # Save records privately before the scorer is allowed to load any targets.
        destination = folder / uuid4().hex
        destination.mkdir(parents=True)
        for obj, source in zip(predictions, sources, strict=True):
            _path(destination, source).write_text(json.dumps(obj), encoding="utf-8")
        pointer = folder / (destination.name + ".txt")
        pointer.write_text(destination.name, encoding="ascii")
        pointer.replace(folder / "current.txt")


def samples(source: retail.Session, obj: dict) -> list[tuple[retail.Frame, Sample]]:
    n = len(source.frames)
    require(source.index == obj["index"] and obj["frames"] == n, "Wrong session.")
    require(0 <= obj["max_pixel_mae"] < 8.0, "Unexpected alignment check.")
    duration = obj["duration_ms"]
    checked_clock(n, duration)
    reading = Reading.model_validate_json(json.dumps(obj["result"])).checked(duration, "local")
    require(reading.model == "Gaze-LLE" and reading.frames == TICKS, "Wrong model or sampling plan.")
    result = []
    for instant, point in zip(sample_times(duration), reading.gaze, strict=True):
        index = round(instant * FPS / 1000)
        require(instant == point.ms == round(index * 1000 / FPS), "Off-clock sample.")
        result.append((source.frames[index], point))
    return result


@dataclass(frozen=True)
class Opportunity:
    person: int
    sample: Sample
    reference_head: tuple[float, float, float, float]
    target: tuple[float, float]


def distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    dx = (a[0] - b[0]) * WIDTH
    dy = (a[1] - b[1]) * HEIGHT
    return (dx * dx + dy * dy) ** 0.5


def _summary(distances: list[float]) -> dict:
    return {
        "n": len(distances),
        "median_pixels": round(median(distances), 2) if distances else None,
        "within_pixels": {str(r): sum(d <= r for d in distances) for r in RADII},
    }


def measure(rows: list[Opportunity]) -> dict:
    """Missing readings are misses on labeled frames, excluded from paired distances."""
    require(bool(rows), "No reference labels.")
    predicted, center, paired, mapped_heads, heads, primary = [], [], [], [], [], []
    for row in rows:
        point = row.sample
        center.append(distance((0.5, 0.5), row.target))
        hit = bool(point.head and retail.iou(row.reference_head, point.head) > 0.5)
        heads.append(hit)
        if point.state == "target":
            require(point.x is not None and point.y is not None, "Point missing.")
            error = distance((point.x, point.y), row.target)
            predicted.append(error)
            mapped_heads.append(hit)
            paired.append(center[-1])
            primary.append(error <= 80)
        else:
            primary.append(False)
    return {
        "labeled": len(rows),
        "participants": len({row.person for row in rows}),
        "states": {
            key: sum(r.sample.state == key for r in rows) for key in ("target", "unclear", "away")
        },
        "head_returned": sum(row.sample.head is not None for row in rows),
        "head_iou_above_half": sum(heads),
        "mapped_head_iou_above_half": sum(mapped_heads),
        "model": _summary(predicted),
        "center_all": _summary(center),
        "center_paired": _summary(paired),
        "closer_than_center": sum(a < b for a, b in zip(predicted, paired, strict=True)),
        "tied_with_center": sum(a == b for a, b in zip(predicted, paired, strict=True)),
        "within_80_all_ci95": bootstrap(
            np.array(primary), np.ones(len(rows)), np.array([row.person for row in rows])
        ),
    }


def timing_control(groups: list[list[Opportunity]]) -> dict:
    """Exploratory only. Pair each point with every other eligible target in its own clip.

    Each plotted moment carries unit weight, even in clips with many alternative times.
    """
    matched, alternate, people = [], [], []
    clips = 0
    for group in groups:
        rows = [row for row in group if row.sample.state == "target"]
        if len(rows) < 2:
            continue
        clips += 1
        for i, row in enumerate(rows):
            point = (row.sample.x, row.sample.y)
            matched.append(distance(point, row.target) <= 80)
            alternate.append(
                sum(distance(point, other.target) <= 80 for j, other in enumerate(rows) if j != i)
                / (len(rows) - 1)
            )
            people.append(row.person)
    return {
        "sessions": clips,
        "participants": len(set(people)),
        "eligible": len(matched),
        "within_80": sum(matched),
        "other_time_rate": round(sum(alternate) / len(matched), 5) if matched else None,
        "rate_difference_ci95": bootstrap(
            np.array(matched, dtype=float) - np.array(alternate), np.ones(len(matched)), np.array(people)
        )
        if matched
        else [None, None],
    }


@dataclass(frozen=True)
class Run:
    sessions: list[tuple[int, list[tuple[retail.Frame, Sample]]]]
    version: str
    device: str
    max_error: float
    frames: int


def _read_run(folder: Path) -> Run:
    identifier = (folder / "current.txt").read_text(encoding="ascii")
    require(len(identifier) == 32 and all(c in "0123456789abcdef" for c in identifier), "Bad run key.")
    sources = retail.sessions()
    frozen = []
    devices = set()
    versions = set()
    errors = []
    for source in sources:
        record = json.loads(_path(folder / identifier, source).read_bytes())
        frozen.append((source.subject, samples(source, record)))
        devices.add(record["result"]["device"])
        versions.add(record["result"]["version"])
        errors.append(record["max_pixel_mae"])
    require(len(versions) == len(devices) == 1, "Do not combine model or device versions.")
    return Run(frozen, versions.pop(), devices.pop(), max(errors), sum(len(s.frames) for s in sources))


def compare() -> dict:
    """Compare clocks, states and plotted coordinates on all samples without reading labels."""
    first = _read_run(RECORDS)
    second = _read_run(CPU_RECORDS)
    require(first.version == second.version, "The two runs must use the same local pipeline.")
    agreed = total = 0
    shifts = []
    for (person, moments), (other, again) in zip(first.sessions, second.sessions, strict=True):
        require(person == other, "Participant mismatch.")
        for (frame, a), (check, b) in zip(moments, again, strict=True):
            require(frame == check and a.ms == b.ms, "The sampled images differ.")
            total += 1
            agreed += a.state == b.state
            if a.state == b.state == "target":
                shifts.append(distance((a.x, a.y), (b.x, b.y)))
    return {
        "devices": [first.device, second.device],
        "samples": total,
        "same_state": agreed,
        "both_mapped": len(shifts),
        "same_point": shifts.count(0.0),
        "largest_shift_pixels": round(max(shifts), 2) if shifts else None,
    }


def score(folder: Path = RECORDS) -> dict:
    saved = _read_run(folder)
    # Do not open full annotations until every prediction and its clock has been checked.
    references = retail.targets()
    groups = []
    for person, moments in saved.sessions:
        group = []
        for frame, prediction in moments:
            require((frame.key in references) == (frame.head is not None), "Annotation mismatch.")
            if frame.key in references:
                group.append(Opportunity(person, prediction, frame.head, references[frame.key]))
        groups.append(group)
    rows = [row for group in groups for row in group]
    total = len(saved.sessions) * TICKS
    return {
        "schema": VERSION,
        "pipeline": saved.version,
        "device": saved.device,
        "sessions": len(saved.sessions),
        "without_sampled_labels": sum(not group for group in groups),
        "source_images": saved.frames,
        "max_rgb_mean_absolute_error": round(saved.max_error, 3),
        "samples": total,
        "unlabeled": total - len(rows),
        "results": measure(rows),
        "exploratory_timing": timing_control(groups),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("predict", "score", "compare"))
    parser.add_argument("--cpu", action="store_true", help="Use a separate CPU replication folder.")
    args = parser.parse_args()
    folder = CPU_RECORDS if args.cpu else RECORDS
    if args.action == "predict":
        if args.cpu:
            os.environ["SIGHTLINE_DEVICE"] = "cpu"
        predict(folder)
    elif args.action == "compare":
        print(json.dumps(compare(), indent=2))
    else:
        print(json.dumps(score(folder), indent=2))


if __name__ == "__main__":
    main()
