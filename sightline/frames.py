"""Frame-based alternative to the video handoff. Label-free, bounded and entirely local."""

import hashlib
import io
import json
from collections.abc import Iterator
from contextlib import closing
from zipfile import ZIP_STORED, ZipFile, ZipInfo

import av
import cv2

from .astra.protocol import INSTRUCTIONS, clip_check, task
from .contracts import AnalysisError, Clip
from .geometry import guide_image
from .media import movie_bytes
from .sampling import MAX_SKEW_MS, display_frames

LONG_EDGE = 768
INTERVAL_MS = 250


def requests(clip: Clip) -> list[int]:
    """Include a partial final window's midpoint even if it is off the 4 Hz grid."""
    return sorted(set(range(0, clip.duration_ms, INTERVAL_MS)) | set(clip.times_ms()))


def _jpeg(frame: av.VideoFrame) -> bytes:
    pixels = frame.to_ndarray(format="bgr24")
    ratio = min(1.0, LONG_EDGE / max(frame.width, frame.height))
    if ratio < 1:
        pixels = cv2.resize(pixels, None, fx=ratio, fy=ratio, interpolation=cv2.INTER_AREA)
    ok, encoded = cv2.imencode(".jpg", pixels, [cv2.IMWRITE_JPEG_QUALITY, 94])
    if not ok:
        raise AnalysisError("Could not encode the requested frame.")
    return encoded.tobytes()


def decoded(clip: Clip, *, snapshot: bytes | None = None) -> Iterator[tuple[int, int, bytes]]:
    """Match the closest display timestamp in one forward pass. Prefer earlier frames on ties."""
    if snapshot is None:
        snapshot = movie_bytes(clip.path, clip.digest)
    with closing(display_frames(snapshot, requests(clip))) as steps:
        for step in steps:
            for at in step.requests_ms:
                yield at, step.time_ms, _jpeg(step.frame)


def frame_prompt(clip: Clip, check: str) -> str:
    prefix = f"""This is a {clip.duration_ms} ms silent recording supplied as ordered JPEG frames.
Use guide.png and every image in frames/. Filenames are requested milliseconds from
the start. Actual timestamps appear in frames.json. Full frames were sampled at 4 fps
with a supplementary midpoint for a partial final window when needed. The images replace
the video itself. Use the supplied sequence in time order for all instructions below."""
    return "\n\n".join([INSTRUCTIONS, prefix, task(clip, check)])


def handoff(clip: Clip) -> bytes:
    """Build one reusable package. The clip contract never exposes labels or saved estimates."""
    snapshot = movie_bytes(clip.path, clip.digest)
    check = clip_check(clip, snapshot=snapshot)
    guide = guide_image(clip, snapshot=snapshot)
    prompt = frame_prompt(clip, check).encode()
    out = io.BytesIO()
    rows = []
    with ZipFile(out, "w", compression=ZIP_STORED) as archive:
        # Fixed timestamps prevent archive metadata from revealing a capture or review date.
        archive.writestr(ZipInfo("guide.png"), guide)
        archive.writestr(ZipInfo("prompt.txt"), prompt)
        for requested, actual, image in decoded(clip, snapshot=snapshot):
            if abs(actual - requested) > MAX_SKEW_MS:
                raise AnalysisError("This video has a gap in the requested frame sequence.")
            name = f"frames/{requested:05}.jpg"
            archive.writestr(ZipInfo(name), image)
            rows.append(
                {
                    "file": name,
                    "requested_ms": requested,
                    "actual_ms": actual,
                    "sha256": hashlib.sha256(image).hexdigest(),
                }
            )
        if [r["requested_ms"] for r in rows] != requests(clip):
            raise AnalysisError("Missing frames in the review package.")
        metadata = {
            "check": check,
            "interval_ms": INTERVAL_MS,
            "long_edge_limit": LONG_EDGE,
            "guide_sha256": hashlib.sha256(guide).hexdigest(),
            "prompt_sha256": hashlib.sha256(prompt).hexdigest(),
            "frames": rows,
        }
        archive.writestr(ZipInfo("frames.json"), json.dumps(metadata, indent=2).encode())
    return out.getvalue()
