"""Encode four synthetic shelf trajectories, verify their clocks and preserve the physical checks."""

from __future__ import annotations

import argparse
import json
import tempfile
from fractions import Fraction
from io import BytesIO
from pathlib import Path

import av
import cv2
import numpy as np

from scripts.can_study import ROOT, ROUTES, freeze, require, route, sha

N = 133
FPS = 24


def encode(folder, indices, manifest):
    with tempfile.TemporaryDirectory() as name:
        path = Path(name) / "scene.mp4"
        render(path, folder, indices, manifest)
        return path.read_bytes()


def render(path, folder, indices, manifest):
    with av.open(str(path), mode="w", format="mp4", options={"movflags": "faststart"}) as container:
        stream = container.add_stream(
            "libx264", rate=FPS, options=dict(crf="16", preset="medium", threads="2", g="24")
        )
        stream.cctx.width, stream.cctx.height, stream.cctx.pix_fmt = 1280, 720, "yuv420p"
        for j, i in enumerate(indices):
            raw = (folder / "frames" / f"{i:04}.png").read_bytes()
            require(sha(raw) == manifest[str(i)]["sha256"], "Input image changed")
            bgr = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
            require(bgr.shape == (720, 1280, 3), "Source dimensions changed")
            frame = av.VideoFrame.from_ndarray(bgr, format="bgr24")
            frame.pts = j
            frame.time_base = Fraction(1, FPS)
            container.mux(stream.encode(frame))
        container.mux(stream.encode(None))


def check_video(raw, indices=None, source=None):
    error = []
    with av.open(BytesIO(raw)) as container:
        require(len(container.streams) == len(container.streams.video) == 1, "Expected one silent video")
        stream = container.streams.video[0]
        stream.cctx.thread_count = 2
        require(stream.average_rate == FPS and stream.frames == N, "Frame rate changed")
        require(stream.duration * stream.time_base == Fraction(N, FPS), "Clock mismatch")
        count = 0
        for j, frame in enumerate(container.decode(video=0)):
            require(
                (frame.width, frame.height) == (1280, 720)
                and frame.pts * frame.time_base == Fraction(j, FPS),
                "Presentation timestamp mismatch",
            )
            if source is not None:
                image = cv2.imread(str(source / "frames" / f"{indices[j]:04}.png"))
                error.append(float(cv2.absdiff(frame.to_ndarray(format="bgr24"), image).mean()))
            count += 1
    require(count == N, "Truncated movie")
    if error:
        require(max(error) < 7, "Source alignment check failed")
        return round(max(error), 5)


def load(path):
    return json.loads(path.read_bytes())


def build(folder, root=ROOT):
    cv2.setNumThreads(1)
    manifest = load(folder / "manifest.json")
    mapping = load(folder / "frame_map.json")
    geometry = load(folder / "verification.json")
    checks = load(folder / "render_checks.json")
    require(manifest["complete"] and checks["complete"] and checks["checked"] == N, "Incomplete renders")
    require(
        geometry["frames"] == N
        and not geometry["issues"]
        and geometry["verified_routes"] == list(ROUTES),
        "Incomplete checks",
    )
    report = dict(
        fps=FPS,
        frames=N,
        geometry=geometry,
        anchors=load(folder / "ui.json"),
        events=load(folder / "events.json"),
        source=[manifest["frames"][str(i)]["sha256"] for i in range(N)],
        movies={},
    )
    for name in ROUTES:
        indices = mapping[name]
        require(indices == [route(name, i) for i in range(N)], "Unexpected hold or reversal")
        raw = encode(folder, indices, manifest["frames"])
        error = check_video(raw, indices, folder)
        filename = "route-" + name + ".mp4"
        freeze(root / "demo" / "transfer" / filename, raw)
        report["movies"][name] = dict(
            file=filename, sha256=sha(raw), bytes=len(raw), max_frame_bgr_mae=error
        )
        print(name, len(raw), error, flush=True)
    freeze(
        root / "docs/can-films.json", json.dumps(report, indent=2, ensure_ascii=False).encode() + b"\n"
    )


def verify(root=ROOT):
    info = load(root / "docs/can-films.json")
    require(
        info["fps"] == FPS and info["frames"] == N and set(info["movies"]) == set(ROUTES),
        "Unexpected movie set",
    )
    require(len(info["source"]) == N and len(set(info["source"])) == 119, "Changed holds")
    for name, report in info["movies"].items():
        require(report["file"] == "route-" + name + ".mp4", "Unexpected video path")
        raw = (root / "demo" / "transfer" / report["file"]).read_bytes()
        require(sha(raw) == report["sha256"] and len(raw) == report["bytes"], "Different movie")
        check_video(raw)
    return dict(clips=len(ROUTES), frames=N * len(ROUTES))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--encode", type=Path)
    args = parser.parse_args()
    if args.encode:
        build(args.encode)
    else:
        print(verify())
