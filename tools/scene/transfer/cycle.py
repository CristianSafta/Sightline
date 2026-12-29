"""Reproduce the three-reach examples from full rendered frames, with a grey missing interval.

Run at the project root with python -m tools.scene.transfer.cycle.
Use --folder repeat for a fresh encode to compare against the default output.
The MP4 is lossy. The browser checks pixel equality against the independently decoded MP4.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import time
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

from scripts.path_study import FPS, GAP, LAST, LIMIT, sequence

SOURCE = Path("demo/transfer/route-AB.mp4")
OUT = Path(".local/cycle").resolve()
STORIES = ("third", "seated", "gap3")
STEP = Fraction(1, FPS)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Refusing to replace {path}; choose a fresh output folder")
    else:
        path.write_bytes(data)


def originals(width, height):
    frames = {}
    with av.open(str(SOURCE)) as source:
        source.streams.video[0].codec_context.thread_count = 1
        for i, frame in enumerate(source.decode(video=0)):
            assert frame.pts * frame.time_base == i * STEP
            assert (frame.width, frame.height, frame.format.name) == (1280, 720, "yuv420p")
            if i <= LIMIT:
                frames[i] = frame.reformat(width=width, height=height, format="yuv420p").to_ndarray()
        assert i == 132
    grey = np.full_like(frames[0], 128)
    grey[:height] = 126  # studio-range luma of RGB (128,128,128)
    frames[GAP] = grey
    return frames


def encode(frames, seq, width, height, crf, gop, dest):
    with av.open(str(dest), mode="w", format="mp4", options={"movflags": "+faststart"}) as out:
        stream = out.add_stream("libx264", rate=FPS)
        stream.cctx.width, stream.cctx.height, stream.cctx.pix_fmt = width, height, "yuv420p"
        stream.codec_context.thread_count = 1
        stream.codec_context.gop_size = gop
        stream.cctx.options = {
            "crf": str(crf),
            "preset": "medium",
            "x264-params": "threads=1:lookahead-threads=1:scenecut=0",
        }
        for i, k in enumerate(seq):
            frame = av.VideoFrame.from_ndarray(frames[k], format="yuv420p")
            frame.pts = i
            frame.time_base = STEP
            out.mux(stream.encode(frame))
        out.mux(stream.encode(None))


def validate(dest, frames, seq, width, height, gop):
    data = dest.read_bytes()
    assert data.index(b"moov") < data.index(b"mdat")
    errors = []
    with av.open(str(dest)) as movie:
        assert len(movie.streams) == len(movie.streams.video) == 1
        video = movie.streams.video[0]
        video.codec_context.thread_count = 1
        assert video.codec_context.name == "h264"
        assert video.average_rate == FPS and video.duration * video.time_base == len(seq) * STEP
        assert video.frames == len(seq) == LAST + 1 == 397
        for i, (frame, expected) in enumerate(zip(movie.decode(video=0), seq, strict=True)):
            assert frame.pts * frame.time_base == i * STEP
            assert (frame.width, frame.height, frame.format.name) == (width, height, "yuv420p")
            yuv = frame.to_ndarray()
            if expected == GAP:
                assert np.max(abs(yuv.astype(np.int16) - frames[GAP])) <= 1
            diff = np.abs(yuv[:height].astype(np.int16) - frames[expected][:height])
            errors.append(round(float(diff.mean()), 6))
    # Packet offsets for an independent, sequential WebCodecs decode in the browser.
    chunks = []
    with av.open(str(dest)) as movie:
        video = movie.streams.video[0]
        extra = video.codec_context.extradata
        for pkt in movie.demux(video):
            if pkt.pts is None:
                continue
            n = pkt.pts * pkt.time_base * FPS
            assert n.denominator == 1
            assert data[pkt.pos : pkt.pos + pkt.size] == bytes(pkt)
            chunks.append([int(n), pkt.pos, pkt.size, pkt.is_keyframe])
    assert sorted(c[0] for c in chunks) == list(range(len(seq)))
    keys = [n for n, _, _, key in chunks if key]
    assert keys[0] == 0 and max(np.diff(keys + [len(seq)])) <= gop
    return dict(
        bytes=len(data),
        sha256=sha(data),
        frames=len(seq),
        fps=FPS,
        width=width,
        height=height,
        seconds=float(len(seq) * STEP),
        sequence=seq,
        keys=keys,
        luma_mae=errors,
        codec="avc1." + extra[1:4].hex(),
        description=base64.b64encode(extra).decode(),
        chunks=chunks,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--story", choices=STORIES, nargs="+", default=STORIES)
    parser.add_argument("--crf", type=int, default=32)
    parser.add_argument("--gop", type=int, default=67)
    parser.add_argument("--width", type=int, choices=(1280, 960), default=1280)
    parser.add_argument("--folder", default="")
    args = parser.parse_args()
    width, height = args.width, args.width * 9 // 16
    folder = (OUT / (args.folder or f"{width}-crf{args.crf}-gop{args.gop}")).resolve()
    if not folder.is_relative_to(OUT):
        raise ValueError("Output outside cycle folder")
    folder.mkdir(exist_ok=True, parents=True)
    frames = originals(width, height)
    for story in args.story:
        start = time.monotonic()
        seq = sequence("A", story)
        assert [i for i, k in enumerate(seq) if k == GAP] == (
            list(range(300, 361)) if story == "gap3" else []
        )
        name = "A-" + story
        dest = folder / (name + ".mp4")
        if not dest.exists():
            encode(frames, seq, width, height, args.crf, args.gop, dest)
        report = validate(dest, frames, seq, width, height, args.gop)
        report.update(
            story=story,
            source=str(SOURCE),
            source_sha256=sha(SOURCE.read_bytes()),
            crf=args.crf,
            gop=args.gop,
            preset="medium",
            threads=1,
            pyav=av.__version__,
        )
        write(dest.with_suffix(".json"), (json.dumps(report, separators=(",", ":")) + "\n").encode())
        print(
            name,
            dest,
            report["bytes"],
            "bytes",
            len(report["keys"]),
            "keyframes",
            round(time.monotonic() - start, 3),
            "s",
            flush=True,
        )


if __name__ == "__main__":
    main()
