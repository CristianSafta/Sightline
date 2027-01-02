"""Read normalized video locally. Never transmit the movie, filename, audio or metadata."""

from collections.abc import Iterator
from io import BytesIO
from pathlib import Path

import av
import cv2
import numpy as np

from sightline.contracts import AnalysisError
from sightline.media import FPS, MAX_MS

from .models import TICKS, sample_times

GAZE_EDGE = 1024
SURVEY_EDGE = 384
DETAIL_EDGE = 1280
MAX_PREVIEWS = 36
MAX_DETAILS = 12
_ANCHORS = 24
_PEAKS = MAX_PREVIEWS - _ANCHORS
_BAD_CLIP = "Could not confirm the silent video and its timestamps. Import the clip again."
type MovieSource = Path | bytes


def count_frames(times_ms: list[int]) -> int:
    """The shared clock must refer to actual display frames, including both ends."""
    if len(times_ms) != TICKS or any(type(t) is not int or not 0 <= t < MAX_MS for t in times_ms):
        raise AnalysisError(_BAD_CLIP)
    count = round(times_ms[-1] * FPS / 1000) + 1
    if not TICKS <= count <= MAX_MS * FPS // 1000 or sample_times(round(count * 1000 / FPS)) != times_ms:
        raise AnalysisError(_BAD_CLIP)
    return count


def _frames(path: MovieSource, count: int) -> Iterator[tuple[int, av.VideoFrame]]:
    # Only the app's own normalization format qualifies. A URL, playlist, other
    # stream, discontinuity or extra tail cannot silently change the evidence.
    try:
        with (
            BytesIO(path) if isinstance(path, bytes) else path.open("rb") as file,
            av.open(file, format="mov", container_options={"protocol_whitelist": "pipe"}) as video,
        ):
            if len(video.streams) != 1 or len(video.streams.video) != 1:
                raise AnalysisError(_BAD_CLIP)
            track = video.streams.video[0]
            track.codec_context.thread_count = 2
            size = track.codec_context.width, track.codec_context.height
            if (
                not TICKS <= count <= MAX_MS * FPS // 1000
                or track.codec_context.name != "h264"
                or track.average_rate != FPS
                or min(size) <= 0
                or max(size) > DETAIL_EDGE
            ):
                raise AnalysisError(_BAD_CLIP)
            seen = 0
            for frame in video.decode(track):
                if (
                    seen >= count
                    or (frame.width, frame.height) != size
                    or frame.time is None
                    or round(frame.time * 1000) != round(seen * 1000 / FPS)
                ):
                    raise AnalysisError(_BAD_CLIP)
                yield seen, frame
                seen += 1
            if seen != count:
                raise AnalysisError(_BAD_CLIP)
    except (OSError, av.error.FFmpegError, cv2.error, ValueError, ZeroDivisionError, OverflowError):
        raise AnalysisError(_BAD_CLIP) from None


def _jpeg(frame: av.VideoFrame, edge: int) -> bytes:
    pixels = frame.to_ndarray(format="bgr24")
    scale = min(1, edge / max(frame.width, frame.height))
    if scale < 1:
        size = max(1, round(frame.width * scale)), max(1, round(frame.height * scale))
        pixels = cv2.resize(pixels, size, interpolation=cv2.INTER_AREA)
    quality = 88 if edge == SURVEY_EDGE else 94
    ok, encoded = cv2.imencode(".jpg", pixels, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise AnalysisError(_BAD_CLIP)
    return encoded.tobytes()


def pictures(path: MovieSource, count: int, times_ms: tuple[int, ...], edge: int) -> tuple[bytes, ...]:
    """Decode in presentation order and then apply the requested order in memory."""
    wanted = set(times_ms)
    found = {}
    for index, frame in _frames(path, count):
        ms = round(index * 1000 / FPS)
        if ms in wanted:
            found[ms] = _jpeg(frame, edge)
    if len(found) != len(times_ms):
        raise AnalysisError(_BAD_CLIP)
    return tuple(found[t] for t in times_ms)


def previews(path: MovieSource, count: int) -> tuple[tuple[int, ...], tuple[bytes, ...]]:
    """Guarantee temporal coverage even if the most active region is irrelevant.

    For a longer clip keep 24 evenly spaced frames, including both endpoints.
    Fill one additional slot per twelfth of the clip with a local motion peak.
    Motion is only a sampling cue. It never creates an observation.
    """
    if count <= MAX_PREVIEWS:
        times = tuple(round(i * 1000 / FPS) for i in range(count))
        return times, pictures(path, count, times, SURVEY_EDGE)

    anchors = {round(i * (count - 1) / (_ANCHORS - 1)) for i in range(_ANCHORS)}
    selected: dict[int, bytes] = {}
    peaks: dict[int, tuple[float, int, bytes]] = {}
    previous = None
    for i, frame in _frames(path, count):
        small = cv2.resize(frame.to_ndarray(format="gray"), (128, 96), interpolation=cv2.INTER_AREA)
        if i in anchors:
            selected[i] = _jpeg(frame, SURVEY_EDGE)
        elif previous is not None:
            # Suppress small codec changes. With little motion, spread views
            # apart instead of choosing a near duplicate of a regular anchor.
            delta = cv2.absdiff(previous, small).astype(np.int16)
            change = float(np.clip(delta - 12, 0, 60).mean())
            distance = min(abs(i - anchor) for anchor in anchors)
            score = (change + 0.5) * (0.5 + min(1.0, 2 * distance * (_ANCHORS - 1) / count))
            bucket = i * _PEAKS // count
            if bucket not in peaks or score > peaks[bucket][0]:
                peaks[bucket] = (score, i, _jpeg(frame, SURVEY_EDGE))
        previous = small
    for _, index, image in peaks.values():
        selected[index] = image
    order = sorted(selected)
    return tuple(round(i * 1000 / FPS) for i in order), tuple(selected[i] for i in order)
