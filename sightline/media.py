"""Turn a short, user-authorized file into the single timebase used everywhere."""

import hashlib
from dataclasses import dataclass
from fractions import Fraction
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

import av
import cv2
import numpy as np

from sightline.contracts import AnalysisError

MAX_BYTES = 80 * 1024 * 1024
MAX_MS = 45_000
FPS = 12


@dataclass(frozen=True)
class Movie:
    width: int
    height: int
    duration_ms: int
    digest: str
    byte_size: int


def movie_bytes(path: Path, digest: str | None) -> bytes:
    """Give every pass the same bounded input. Library jobs supply the import digest."""
    try:
        with path.open("rb") as file:
            raw = file.read(MAX_BYTES + 1)
    except OSError:
        raise AnalysisError("The normalized video is unavailable. Import it again.") from None
    if len(raw) > MAX_BYTES:
        raise AnalysisError("Use a normalized video of 80 MiB or less.")
    if digest is not None and hashlib.sha256(raw).hexdigest() != digest:
        raise AnalysisError("The saved movie changed. Restore the original or import it again.")
    return raw


def first_frame(snapshot: bytes) -> av.VideoFrame:
    """Decode the same verified recording used for playback and review."""
    try:
        with av.open(
            BytesIO(snapshot), format="mov", container_options={"protocol_whitelist": "pipe"}
        ) as video:
            return next(video.decode(video=0))
    except (OSError, av.error.FFmpegError, ValueError, StopIteration):
        raise AnalysisError("The first frame is unreadable. Import the clip again.") from None


def inspect_movie(path: Path) -> Movie:
    with av.open(path) as container:
        stream = container.streams.video[0]
        duration = round(stream.duration * stream.time_base * 1000)
        width, height = stream.codec_context.width, stream.codec_context.height
        first = next(container.decode(video=0))
        first.to_image().save(path.with_suffix(".webp"), quality=91)
    with path.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    return Movie(width, height, duration, digest, path.stat().st_size)


def _render(frame: av.VideoFrame, rotation: int, size: tuple[int, int]) -> np.ndarray:
    pixels = frame.to_ndarray(format="bgr24")
    if rotation:
        pixels = np.rot90(pixels, rotation // 90)
    return cv2.resize(pixels, size, interpolation=cv2.INTER_AREA)


def _encode(source: av.container.InputContainer, path: Path) -> None:
    if not source.streams.video:
        raise AnalysisError("Choose a video with a picture track.")
    stream = source.streams.video[0]
    if stream.duration and stream.duration * stream.time_base * 1000 > MAX_MS + 40:
        raise AnalysisError("Trim this recording to 45 seconds or less.")
    if stream.codec_context.name not in {"h264", "hevc", "vp8", "vp9", "av1", "mpeg4", "prores"}:
        raise AnalysisError("Unsupported video codec. Try an H.264 MP4.")
    w, h = stream.codec_context.width, stream.codec_context.height
    if min(w, h) < 96 or w * h > 4096 * 2304 or max(w, h) > 4096:
        raise AnalysisError("Choose a clip between 96 pixels and 4K per side.")
    stream.codec_context.thread_count = 2
    frames = iter(source.decode(video=0))
    first = next(frames)
    rotation = first.rotation
    if rotation not in (-180, -90, 0, 90, 180):
        raise AnalysisError("Unsupported video rotation. Export this clip upright.")
    if rotation % 180:
        w, h = h, w
    scale = min(1280 / max(w, h), 1)
    size = (int(w * scale / 2) * 2, int(h * scale / 2) * 2)
    # Resample timestamps, rather than assuming phone footage is constant-rate.
    if first.pts is None or first.time_base is None:
        raise AnalysisError("The clip has no timestamps. Try an exported MP4.")
    t0 = first.pts * first.time_base
    with av.open(path, mode="w", format="mp4", options={"movflags": "+faststart"}) as output:
        track = output.add_stream("libx264", rate=FPS)
        track.codec_context.width, track.codec_context.height = size
        track.codec_context.pix_fmt = "yuv420p"
        track.codec_context.thread_count = 2
        track.codec_context.options = {"crf": "18", "preset": "veryfast", "g": "12"}
        index = 0
        prev, prev_time = first, Fraction(0)
        pending = None

        def emit_until(last: Fraction) -> None:
            # Preserve the picture visible at the tick start. Only commit the tick
            # once its midpoint is covered. This keeps length independent of the
            # final input frame rate and resolves exact half-tick ties downward.
            nonlocal index, pending
            while index < last * FPS and index < MAX_MS * FPS // 1000:
                if pending is None:
                    pending = prev
                if 2 * index + 1 >= 2 * last * FPS:
                    return
                clean = av.VideoFrame.from_ndarray(_render(pending, rotation, size), format="bgr24")
                pending = None
                clean.time_base = Fraction(1, FPS)
                clean.pts = index
                for packet in track.encode(clean):
                    output.mux(packet)
                index += 1

        for number, frame in enumerate(frames, 2):
            if frame.pts is None or frame.time_base is None:
                raise AnalysisError("The clip has missing timestamps. Try an exported MP4.")
            current = frame.pts * frame.time_base - t0
            if current < prev_time:
                raise AnalysisError("Timestamps go backwards. Please export a fresh MP4.")
            if current * 1000 >= MAX_MS + 40 or number > 5400:
                raise AnalysisError("Choose up to 45 seconds of video at 120 fps or less.")
            if current - prev_time > 0.5:
                raise AnalysisError("The video has missing frames. Trim it to a continuous segment.")
            if (frame.width, frame.height) != (first.width, first.height):
                raise AnalysisError("The video changes size. Use a constant-resolution clip.")
            emit_until(current)
            prev, prev_time = frame, current
        tail = (
            prev.duration * prev.time_base
            if prev.duration
            else Fraction(1) / (stream.average_rate or FPS)
        )
        if not 0 < tail <= Fraction(1, 2):
            raise AnalysisError("Invalid final frame length. Try an exported MP4.")
        end = prev_time + tail
        if end * 1000 > MAX_MS + 40:
            raise AnalysisError("Trim this recording to 45 seconds or less.")
        if end * 1000 < 998:
            raise AnalysisError("Choose at least one second of video.")
        emit_until(end)
        for packet in track.encode(None):
            output.mux(packet)


def normalize(file: BinaryIO, path: Path) -> Movie:
    """No filenames, audio, source metadata or other streams leave the decoder."""
    file.seek(0, 2)
    length = file.tell()
    if length > MAX_BYTES:
        raise AnalysisError("The clip exceeds 80 MiB. Trim or compress it first.")
    file.seek(0)
    header = file.read(16)
    if header[4:8] == b"ftyp":
        container_type = "mov"
    elif header[:4] == bytes.fromhex("1a45dfa3"):
        container_type = "matroska"
    else:
        raise AnalysisError("Select an MP4, MOV or WebM video.")
    file.seek(0)
    try:
        # A small SpooledTemporaryFile on Windows has name=None, which some
        # PyAV builds interpret as a null media input. Only copy in-memory uploads.
        if getattr(file, "name", "") is None:
            file = BytesIO(file.read())
        # A file object with an explicit demuxer prevents playlist/URL inputs.
        with av.open(
            file, format=container_type, container_options={"protocol_whitelist": "pipe"}
        ) as source:
            _encode(source, path)
        if path.stat().st_size > MAX_BYTES:
            raise AnalysisError("Processed file exceeds 80 MiB. Use a shorter clip.")
        return inspect_movie(path)
    except (av.error.FFmpegError, ValueError, ZeroDivisionError, StopIteration, cv2.error) as exc:
        raise AnalysisError("This file could not be decoded. Try an H.264 MP4.") from exc
