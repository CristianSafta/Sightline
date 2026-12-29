"""Audit ordered Retail Gaze JPEGs and test the frozen, single-seed head tracker.

Only aggregate results leave .local/retail. Inference reads an index containing
no gaze fields. Only call targets() after freezing predictions.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from pickletools import genops
from zipfile import ZipFile

import cv2
import numpy as np
from PIL import Image

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.benchmark_gaze import bootstrap, rate
from sightline.contracts import Box, Point
from sightline.gaze.tracking import HeadTrack, grayscale
from sightline.gaze.weights import Resource

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".local" / "retail"
INDEX = CACHE / "heads.json"
INDEX_SHA = "83aa2b13abb9d6a12da60ef3ff1c7f33693142e18ddce24c7705a01e64cc2683"
TRACKER_SHA = "3bb0fbcf20d401831bfaa9a97723fd6d6b882e6cd9e295f4d90e69f5fb434ab5"
REVISION = "08301f87f969d66676b2473ad1f7537513dee2fa"
HF = f"https://huggingface.co/datasets/Voxel51/retail_gaze/resolve/{REVISION}"
KAGGLE = "https://www.kaggle.com/api/v1/datasets/download/dulanim/retailgaze?datasetVersionNumber=1"
ARCHIVE = "retail-v1.zip"
FILES = {
    ARCHIVE: Resource(
        KAGGLE, 779_217_788, "f54f6ca507f58b653680f7bde21217377d17fc2bb03021b302d386c201eea6b1"
    ),
    "frames.json": Resource(
        f"{HF}/frames.json",
        4_906_236,
        "5c323b592330ee4bade063f47602ebee2b95da4f64da01797c77dd798110e6fc",
    ),
    "samples.json": Resource(
        f"{HF}/samples.json", 15_476, "9f2cbdf1b96e55442a4c4cdaaa71378cb6ad2e792733c548bde4b8a374f9d6a1"
    ),
}
VIDEO_CATALOG = Resource(
    f"https://huggingface.co/api/datasets/Voxel51/retail_gaze/tree/{REVISION}/data",
    12_490,
    "40cb89b4813f99e2ae47233d878dd674d562a41b3da8a947d12360c0dfc030f3",
)
ORIGINAL = "RetailGaze_V2_seg/RetailGaze_V3_2.pickle"
PREFIX = "RetailGaze_V2_seg/RetailGaze_V2/"
WIDTH, HEIGHT = 640, 480
FPS = 10
type Key = tuple[int, int]


def _sources(download: bool) -> None:
    for name, resource in FILES.items():
        path = CACHE / name
        if download and not path.exists():
            resource.fetch(path)
        if not resource.verified(path):
            raise ValueError(f"Missing or unexpected source {name}.")


def _records(data: bytes) -> list[dict]:
    """Read the pinned annotation file as primitives. Never unpickle or invoke its code."""
    stack, memo, marks = [], [], []
    for op, arg, pos in genops(data):
        match op.name:
            case "PROTO" | "FRAME":
                pass
            case "EMPTY_LIST":
                stack.append([])
            case "EMPTY_DICT":
                stack.append({})
            case "MEMOIZE":
                memo.append(stack[-1])
            case "BINGET" if type(memo[arg]) is str:
                stack.append(memo[arg])
            case "SHORT_BINUNICODE" | "BININT1" | "BININT2" | "BINFLOAT" | "NONE":
                stack.append(arg)
            case "MARK":
                marks.append(len(stack))
            case "SETITEM":
                value = stack.pop()
                key = stack.pop()
                stack[-1][key] = value
            case "APPENDS" | "SETITEMS":
                start = marks.pop()
                items = stack[start:]
                del stack[start:]
                if op.name == "APPENDS":
                    stack[-1].extend(items)
                else:
                    stack[-1].update(zip(items[::2], items[1::2], strict=True))
            case "STOP" if len(stack) == 1 and not marks and pos == len(data) - 1:
                return stack.pop()
            case _:
                raise ValueError(f"Unsupported annotation opcode {op.name}.")
    raise ValueError("Incomplete annotation stream.")


def _head(row: dict, record: dict) -> Box:
    """Compare normalized XYWH to pixel XYXY before converting to Sightline's units."""
    x, y, width, height = row["head"]["bounding_box"]
    pixels = (x * WIDTH, y * HEIGHT, (x + width) * WIDTH, (y + height) * HEIGHT)
    corners = record["ann"]["hbox"]
    if not all(
        math.isclose(a, b, abs_tol=1e-7, rel_tol=0) for a, b in zip(pixels, corners, strict=True)
    ):
        raise ValueError("Head metadata does not match the original JPEG annotation.")
    x1, y1, x2, y2 = corners
    if (record["width"], record["height"]) != (WIDTH, HEIGHT) or not (
        0 <= x1 < x2 <= WIDTH and 0 <= y1 < y2 <= HEIGHT
    ):
        raise ValueError("Invalid annotation dimensions or head.")
    return x1 / WIDTH, y1 / HEIGHT, x2 / WIDTH, y2 / HEIGHT


def _metadata(archive: ZipFile):
    samples = json.loads((CACHE / "samples.json").read_bytes())["samples"]
    order = {row["_id"]["$oid"]: (row["subject_id"], row["session_id"]) for row in samples}
    keys = sorted(order.values())
    images = defaultdict(list)
    for member in archive.namelist():
        if member.endswith(".jpg"):
            subject, session, file = member.removeprefix(PREFIX).split("/")
            images[int(subject), session].append(int(file.removesuffix(".jpg")))
    for numbers in images.values():
        numbers.sort()
        if numbers != list(range(0, 4 * len(numbers), 4)):
            raise ValueError("JPEG numbers are missing or duplicated.")
    records = _records(archive.read(ORIGINAL))
    by_name = {record["filename"]: record for record in records}
    if len(by_name) != len(records):
        raise ValueError("Duplicate filename in original annotations.")
    labels = defaultdict(dict)
    for row in json.loads((CACHE / "frames.json").read_bytes())["frames"]:
        key = order[row["_sample_id"]["$oid"]]
        number = row["frame_number"]
        if not 1 <= number <= len(images[key]):
            raise ValueError("Annotation outside JPEG sequence.")
        filename = f"{key[0]}/{key[1]}/{images[key][number - 1]}.jpg"
        if filename not in by_name:
            raise ValueError("Unknown or repeated frame annotation.")
        labels[key][number] = row, by_name.pop(filename)
    if by_name or len(keys) != len(set(keys)) or set(keys) != labels.keys():
        raise ValueError("Incomplete original/JSON annotation match.")
    return keys, images, labels


def prepare() -> None:
    """Download missing sources, verify the join and cache original JPEGs and heads only."""
    _sources(download=True)
    with ZipFile(CACHE / ARCHIVE) as archive:
        keys, images, labels = _metadata(archive)
        for member in archive.namelist():
            if member.endswith(".jpg"):
                with archive.open(member) as source, Image.open(source) as image:
                    if image.size != (WIDTH, HEIGHT) or image.getexif().get(274, 1) != 1:
                        raise ValueError("Unexpected JPEG dimensions or orientation.")
        manifest = {"folders": len(images), "images": sum(map(len, images.values())), "sessions": []}
        for index, key in enumerate(keys, start=1):
            directory = CACHE / "images" / str(index)
            directory.mkdir(parents=True, exist_ok=True)
            frames = []
            for number, stem in enumerate(images[key], start=1):
                encoded = archive.read(f"{PREFIX}{key[0]}/{key[1]}/{stem}.jpg")
                head = _head(*labels[key][number]) if number in labels[key] else None
                frames.append([head, hashlib.sha256(encoded).hexdigest()])
                path = directory / f"{number}.jpg"
                if not path.exists() or path.read_bytes() != encoded:
                    path.write_bytes(encoded)
            manifest["sessions"].append({"subject": key[0], "frames": frames})
    data = json.dumps(manifest, separators=(",", ":")).encode()
    if hashlib.sha256(data).hexdigest() != INDEX_SHA:
        raise ValueError("Unexpected head index.")
    if not INDEX.exists() or INDEX.read_bytes() != data:
        INDEX.write_bytes(data)


@dataclass(frozen=True)
class Frame:
    key: Key
    head: Box | None
    _digest: str = field(repr=False)

    @property
    def number(self) -> int:
        return self.key[1]

    def rgb(self) -> np.ndarray:
        encoded = (CACHE / "images" / str(self.key[0]) / f"{self.number}.jpg").read_bytes()
        if hashlib.sha256(encoded).hexdigest() != self._digest:
            raise ValueError("Cached JPEG differs from the original.")
        image = cv2.imdecode(np.frombuffer(encoded, np.uint8), cv2.IMREAD_COLOR_RGB)
        if image is None or image.shape != (HEIGHT, WIDTH, 3):
            raise ValueError("Unreadable JPEG or unexpected dimensions.")
        return image


@dataclass(frozen=True)
class Session:
    index: int
    subject: int
    frames: tuple[Frame, ...]


def sessions() -> tuple[Session, ...]:
    """One-based private local keys, all original frames, no gaze annotations."""
    data = INDEX.read_bytes()
    if hashlib.sha256(data).hexdigest() != INDEX_SHA:
        raise ValueError("Unexpected head index.")
    manifest = json.loads(data)
    return tuple(
        Session(
            index,
            row["subject"],
            tuple(
                Frame((index, number), tuple(head) if head else None, digest)
                for number, (head, digest) in enumerate(row["frames"], start=1)
            ),
        )
        for index, row in enumerate(manifest["sessions"], start=1)
    )


def targets() -> dict[Key, Point]:
    """For offline scoring only, after saving predictions. Values are normalized scene XY."""
    _sources(download=False)
    result = {}
    with ZipFile(CACHE / ARCHIVE) as archive:
        keys, _, labels = _metadata(archive)
        for index, key in enumerate(keys, start=1):
            for number, (row, record) in labels[key].items():
                (keypoint,) = row["gaze_target"]["keypoints"]
                ((x, y),) = keypoint["points"]
                if not (0 <= x <= 1 and 0 <= y <= 1):
                    raise ValueError("Target outside image.")
                if not (
                    math.isclose(x * WIDTH, record["gaze_cx"], abs_tol=1e-7)
                    and math.isclose(y * HEIGHT, record["gaze_cy"], abs_tol=1e-7)
                ):
                    raise ValueError("Target disagrees with original annotation.")
                result[index, number] = (x, y)
    return result


def _best_omission(original: np.ndarray, decoded: np.ndarray) -> int | None:
    """Find the single omitted JPEG minimizing total absolute thumbnail error, if unique."""
    if len(original) != len(decoded) + 1:
        raise ValueError("Expected exactly one fewer decoded frame.")
    before = np.abs(decoded - original[:-1]).sum(axis=(1, 2))
    after = np.abs(decoded - original[1:]).sum(axis=(1, 2))
    losses = np.r_[0, before.cumsum()] + np.r_[after[::-1].cumsum()[::-1], 0]
    best = np.flatnonzero(losses == losses.min())
    return int(best[0]) if len(best) == 1 else None


def audit_videos() -> dict:
    """Optional check of the derived videos, entirely separate from the JPEG benchmark."""
    import av

    def thumbnail(rgb: np.ndarray) -> np.ndarray:
        return cv2.resize(grayscale(rgb), (80, 60), interpolation=cv2.INTER_AREA).astype(np.int16)

    cv2.setNumThreads(1)
    _sources(download=False)
    catalog = CACHE / "hf-data.json"
    if not VIDEO_CATALOG.verified(catalog):
        VIDEO_CATALOG.fetch(catalog)
    media = {v["path"]: v["lfs"] for v in json.loads(catalog.read_bytes())}
    samples = json.loads((CACHE / "samples.json").read_bytes())["samples"]
    samples.sort(key=lambda row: (row["subject_id"], row["session_id"]))
    decoded_count = shorter = beyond = final = 0
    for session, sample in zip(sessions(), samples, strict=True):
        name = sample["filepath"]
        resource = Resource(f"{HF}/{name}", media[name]["size"], media[name]["oid"])
        path = CACHE / "video" / f"{session.index}.mp4"
        if not resource.verified(path):
            resource.fetch(path)
        with av.open(path) as video:
            stream = video.streams.video[0]
            stream.codec_context.thread_count = 1
            if stream.average_rate != FPS:
                raise ValueError("Unexpected derived video cadence.")
            decoded = np.stack([thumbnail(f.to_ndarray(format="rgb24")) for f in video.decode(stream)])
        decoded_count += len(decoded)
        if len(session.frames) != len(decoded):
            shorter += 1
            beyond += sum(f.head is not None for f in session.frames[len(decoded) :])
            original = np.stack([thumbnail(frame.rgb()) for frame in session.frames])
            final += _best_omission(original, decoded) == len(session.frames) - 1
    return {
        "videos": len(samples),
        "decoded_frames": decoded_count,
        "one_frame_short": shorter,
        "annotations_beyond_length": beyond,
        "unique_best_omission_at_end": final,
    }


def iou(a: Box, b: Box) -> float:
    """Continuous area of the intersection divided by area of the union."""
    width = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    overlap = width * height
    areas = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1])
    return overlap / (areas - overlap)


@dataclass(frozen=True)
class Score:
    subject: int
    early: bool
    tracked: float | None
    stationary: float


def track(session: Session) -> list[Score]:
    labelled = [frame for frame in session.frames if frame.head is not None]
    if len(labelled) < 2:
        raise ValueError("Need both a seed and a subsequent annotation.")
    seed, last = labelled[0], labelled[-1]
    tracker = HeadTrack(grayscale(seed.rgb()), seed.head, FPS)
    scores = []
    # The seed's one-based number is the zero-based index of the next image.
    for frame in session.frames[seed.number :]:
        box = tracker.advance(grayscale(frame.rgb()))
        if frame.head is None:
            continue
        scores.append(
            Score(
                session.subject,
                2 * (frame.number - seed.number) <= last.number - seed.number,
                iou(box, frame.head) if box is not None else None,
                iou(seed.head, frame.head),
            )
        )
    return scores


def aggregate(scores: list[Score]) -> dict:
    subjects = np.array([s.subject for s in scores])
    emitted = np.array([s.tracked is not None for s in scores], dtype=bool)
    values = np.array([s.tracked or 0.0 for s in scores])
    hits = values > 0.5
    total, returned, correct = len(scores), int(emitted.sum()), int(hits.sum())
    stationary = sum(s.stationary > 0.5 for s in scores)
    matched = sum(s.stationary > 0.5 for s in scores if s.tracked is not None)
    return {
        "scored": total,
        "returned": returned,
        "withheld": total - returned,
        "coverage": rate(returned, total),
        "mean_iou_returned": round(float(values[emitted].mean()), 5) if returned else None,
        "median_iou_returned": round(float(np.median(values[emitted])), 5) if returned else None,
        "iou_gt_0_5": correct,
        "fraction_returned": rate(correct, returned),
        "fraction_all": rate(correct, total),
        "fraction_all_cluster_ci": bootstrap(hits, np.ones_like(hits), subjects),
        "stationary_iou_gt_0_5": stationary,
        "stationary_fraction_all": rate(stationary, total),
        "stationary_hits_on_returned": matched,
        "stationary_fraction_returned": rate(matched, returned),
    }


def evaluate() -> dict:
    source = (ROOT / "sightline/gaze/tracking.py").read_text(encoding="utf-8")
    if hashlib.sha256(source.encode()).hexdigest() != TRACKER_SHA:
        raise ValueError("This run requires the original frozen tracker.")
    cv2.setNumThreads(1)
    cv2.setRNGSeed(2026)
    sequences = sessions()
    manifest = json.loads(INDEX.read_bytes())
    included = sum(len(s.frames) for s in sequences)
    before = after = gapped = 0
    scores = []
    for session in sequences:
        numbers = [frame.number for frame in session.frames if frame.head is not None]
        before += numbers[0] - 1
        after += len(session.frames) - numbers[-1]
        gapped += numbers[-1] - numbers[0] + 1 > len(numbers)
        scores.extend(track(session))
    return {
        "dataset": "Retail Gaze",
        "kaggle_version": 1,
        "json_revision": REVISION,
        "source_sha256": {name: resource.sha256 for name, resource in FILES.items()},
        "head_index_sha256": INDEX_SHA,
        "tracker_sha256": TRACKER_SHA,
        "runtime": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "opencv": cv2.__version__,
            "opencv_threads": cv2.getNumThreads(),
            "tracker_fps_parameter": FPS,
        },
        "audit": {
            "jpeg_folders": manifest["folders"],
            "jpegs": manifest["images"],
            "folders_without_labels": manifest["folders"] - len(sequences),
            "jpegs_without_labelled_session": manifest["images"] - included,
            "sessions": len(sequences),
            "subjects": len({s.subject for s in sequences}),
            "session_jpegs": included,
            "distinct_session_jpegs": len({f._digest for s in sequences for f in s.frames}),
            "matched_head_annotations": len(scores) + len(sequences),
            "before_seed": before,
            "seeds": len(sequences),
            "advanced": included - before - len(sequences),
            "sessions_with_internal_gaps": gapped,
            "unlabelled_internal": included - before - after - len(sequences) - len(scores),
            "after_last_label": after,
        },
        "all": aggregate(scores),
        "early": aggregate([s for s in scores if s.early]),
        "late": aggregate([s for s in scores if not s.early]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare", action="store_true", help="Fetch, verify and prepare local data only")
    mode.add_argument("--audit-videos", action="store_true", help="Check the optional derived MP4s only")
    parser.add_argument("--output", type=Path, default=CACHE / "retail-sequences.json")
    args = parser.parse_args()
    if args.prepare:
        prepare()
    elif args.audit_videos:
        print(json.dumps(audit_videos(), indent=2))
    else:
        args.output.write_text(json.dumps(evaluate(), indent=2) + "\n", encoding="utf-8", newline="\n")
