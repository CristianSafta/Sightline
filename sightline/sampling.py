"""One video clock for local tracking and the frame-review package."""

from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import av

from .contracts import AnalysisError

MAX_SKEW_MS = 125


@dataclass(frozen=True)
class Step:
    frame: av.VideoFrame
    fps: float
    time_ms: int
    requests_ms: list[int]


def display_frames(path: Path | bytes, requested: list[int]) -> Iterator[Step]:
    """Trackable playback in order, attaching requested times to the nearest PTS.

    Process all intervening frames so tracking does not jump between samples.
    Buffer one future frame to resolve fractional timestamps. On ties use the
    earlier frame. Callers decide how to report missing evidence.
    """
    if not requested or sorted(requested) != requested:
        raise ValueError("Expected nonempty, ordered sample times.")
    with av.open(BytesIO(path) if isinstance(path, bytes) else str(path)) as source:
        stream = source.streams.video[0]
        if not stream.average_rate:
            raise AnalysisError("Analysis needs a video with a known frame rate.")
        fps = float(stream.average_rate)
        stream.codec_context.thread_count = 2
        frames = source.decode(stream)
        previous = next(frames, None)
        if previous is None or previous.time is None:
            raise AnalysisError("Missing initial video timestamp.")
        start = previous.time
        last_ms = index = 0
        for frame in frames:
            if frame.time is None:
                raise AnalysisError("Missing video timestamps.")
            now = round(1000 * (frame.time - start))
            if now < last_ms:
                raise AnalysisError("Out of order frames.")
            begin = index
            while index < len(requested) and 2 * requested[index] <= now + last_ms:
                index += 1
            yield Step(previous, fps, last_ms, requested[begin:index])
            if index == len(requested):
                return
            previous, last_ms = frame, now
        yield Step(previous, fps, last_ms, requested[index:])
