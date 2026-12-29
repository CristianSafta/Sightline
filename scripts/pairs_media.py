"""Make one silent clock for both sides of each of the two controlled comparisons."""

from __future__ import annotations

import hashlib
import io
import json
import math
from contextlib import ExitStack
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "demo/customer"
WIDTH, HEIGHT = 704, 396
RATE, COUNT = 24, 168
QUADS = ("A-reachA", "A-reachB", "B-reachB", "B-reachA")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    files = json.loads((INPUT / "films.json").read_bytes())
    for item in QUADS:
        name = "visit-" + item + ".mp4"
        data = (INPUT / name).read_bytes()
        check(files[item] == dict(file=name, sha256=digest(data)), "Changed visit " + item)
        yield data


def timeline(movie, width, height):
    check(len(movie.streams) == len(movie.streams.video) == 1, "Expected one silent film")
    stream = movie.streams.video[0]
    check(stream.frames == COUNT and stream.average_rate == RATE, "Changed clock")
    stream.codec_context.thread_count = 1
    seen = 0
    for i, frame in enumerate(movie.decode(stream)):
        check(frame.pts * frame.time_base * RATE == i, "Frame skipped or duplicated")
        check((frame.width, frame.height) == (width, height), "Unexpected frame size")
        seen += 1
        yield frame
    check(seen == COUNT, "Incomplete clock")


def planes(frame):
    # Keep the source range. Each chroma plane has its own two-by-two layout.
    a = frame.to_ndarray(format="yuv420p").reshape(-1)
    size = frame.width * frame.height
    y = a[:size].reshape(frame.height, frame.width)
    u, v = a[size:].reshape(2, frame.height // 2, frame.width // 2)
    return y, u, v


def reference():
    with ExitStack() as stack:
        reels = [stack.enter_context(av.open(io.BytesIO(data))) for data in sources()]
        for frames in zip(*(timeline(m, 1280, 720) for m in reels), strict=True):
            rows = [
                planes(f.reformat(width=WIDTH, height=HEIGHT, format="yuv420p", interpolation="BICUBIC"))
                for f in frames
            ]
            yield tuple(np.block([[a, b], [c, d]]) for a, b, c, d in zip(*rows, strict=True))


def encode(crf=22):
    data = io.BytesIO()
    with av.open(data, mode="w", format="mp4") as movie:
        movie.metadata["title"] = "Sightline | Two pairs of scripted visits"
        stream = movie.add_stream("libx264", rate=RATE)
        c = stream.codec_context
        c.width, c.height = 2 * WIDTH, 2 * HEIGHT
        c.pix_fmt = "yuv420p"
        c.thread_count = 3
        c.options = {
            "crf": str(crf),
            "preset": "medium",
            "x264-params": "keyint=24:min-keyint=24:scenecut=0",
        }
        for i, parts in enumerate(reference()):
            packed = np.concatenate([p.ravel() for p in parts]).reshape(3 * HEIGHT, 2 * WIDTH)
            frame = av.VideoFrame.from_ndarray(packed, format="yuv420p")
            frame.pts = i
            frame.time_base = Fraction(1, RATE)
            for packet in stream.encode(frame):
                movie.mux(packet)
        for packet in stream.encode(None):
            movie.mux(packet)
    return data.getvalue()


def validate(data):
    worst = 0.0
    average = 0.0
    checks = 0
    keys = []
    with av.open(io.BytesIO(data)) as movie:
        actual = timeline(movie, WIDTH * 2, HEIGHT * 2)
        for i, (frame, expected) in enumerate(zip(actual, reference(), strict=True)):
            if frame.key_frame:
                keys.append(i)
            for dst, src in zip(planes(frame), expected, strict=True):
                delta = np.square(dst.astype(np.float32) - src)
                h, w = dst.shape
                mse = delta.reshape(2, h // 2, 2, w // 2).mean(axis=(1, 3), dtype=np.float64)
                worst = max(worst, float(mse.max()))
                average += float(mse.sum())
                checks += 4
    check(keys == list(range(0, COUNT, RATE)), "Unseekable clock")
    check(checks == COUNT * 4 * 3, "Missing component")

    def psnr(mse):
        return 10 * math.log10(255**2 / max(mse, 1e-12))

    check(psnr(worst) >= 30, "Unexpected change in a frame or a channel")
    return {
        "clock_frames": COUNT,
        "frame_components": checks,
        "worst_db": round(psnr(worst), 2),
        "pooled_db": round(psnr(average / checks), 2),
        "bytes": len(data),
        "sha256": digest(data),
    }
