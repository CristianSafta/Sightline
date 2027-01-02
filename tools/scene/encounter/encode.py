"""Encode the two branches with the same decoded prefix, then verify both uploads."""

import hashlib
import json
from fractions import Fraction

import av
import numpy as np
import reference
import staging as s
from PIL import Image
from verify import require


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def encode(paths, target):
    with av.open(target, "w", format="mp4", options={"movflags": "+faststart"}) as out:
        stream = out.add_stream("libx264", rate=s.FPS)
        codec = stream.codec_context
        codec.width, codec.height = s.SIZE
        codec.thread_count = 2
        codec.pix_fmt = "yuv420p"
        # Prevent the two different endings from affecting the compression
        # of earlier frames. Force a closed GOP at the first divergent pose.
        codec.options = {
            "preset": "medium",
            "crf": "23",
            "g": "72",
            "bf": "2",
            "forced-idr": "1",
            "x264-params": "scenecut=0:b-adapt=0:rc-lookahead=0:sync-lookahead=0:mbtree=0",
        }
        for i, path in enumerate(paths):
            with Image.open(path) as image:
                require(image.size == s.SIZE, "Wrong source resolution")
                frame = av.VideoFrame.from_ndarray(np.asarray(image.convert("RGB")), format="rgb24")
            frame.pts = i
            frame.time_base = Fraction(1, s.FPS)
            if i == s.FORK:
                frame.pict_type = av.video.frame.PictureType.I
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)


def check_stock(frame, film, i, gaze):
    """Regression check only for this fixed fixture, independent of the mesh log."""
    rgb = frame.to_ndarray(format="rgb24").astype(np.int16)

    def coverage(crop, slot):
        red, green, blue = crop.transpose(2, 0, 1)
        if slot == "A":
            return np.mean((red - green > 60) & (blue > green - 10))
        return np.mean((green - red > 40) & (green - blue > 10))

    if i in (0, 104, 182, 286):
        upper = coverage(rgb[225:343, 758:811], "A")
        lower = coverage(rgb[382:506, 757:811], "B")
        require(upper < 0.05 if i == 104 else upper > 0.40, "Wrong upper opening")
        require(lower < 0.05 if i == 286 and film == "carry" else lower > 0.30, "Wrong lower opening")
    if gaze["state"] == "target":
        x, y = round(gaze["x"] * s.SIZE[0]), round(gaze["y"] * s.SIZE[1])
        patch = rgb[max(0, y - 20) : y + 20, max(0, x - 20) : x + 20]
        require(coverage(patch, gaze["product"]) > 0.10, f"Target misses the can at {i}")


def decoded(path, film, gaze):
    frames = []
    with av.open(path, format="mov") as movie:
        require(len(movie.streams) == len(movie.streams.video) == 1, "Expected one silent video track")
        track = movie.streams.video[0]
        require(track.average_rate == s.FPS, "Frame rate changed")
        require(track.codec_context.name == "h264", "Expected H.264")
        require(track.duration * track.time_base == Fraction(s.N_FRAMES, s.FPS), "Wrong duration")
        track.codec_context.thread_count = 2
        for i, frame in enumerate(movie.decode(track)):
            require((frame.width, frame.height) == s.SIZE and frame.format.name == "yuv420p", "Format")
            require(frame.pts * frame.time_base == Fraction(i, s.FPS), "Timestamp drift")
            if i == s.FORK:
                require(frame.key_frame, "Missing keyframe at branch")
            if i in s.PICKS:
                check_stock(frame, film, i, gaze[s.PICKS.index(i)])
            frames.append(hashlib.sha256(frame.to_ndarray().tobytes()).digest())
    require(len(frames) == s.N_FRAMES, "Wrong number of frames")
    return frames


def verify(folder):
    registry = {}
    for film, (video, script) in s.FILMS.items():
        path = folder / video
        meta = json.loads((folder / script).read_bytes())
        for k, v in reference.metadata(film, digest(path)).items():
            require(meta[k] == v, f"Unexpected {k} in {script}")
        require(meta["measured"] == reference.evidence(film), "Changed contact intervals")
        gaze = meta["gaze"]
        require([p["ms"] for p in gaze] == [reference.ms(i) for i in s.PICKS], "Changed gaze samples")
        for i, point in zip(s.PICKS, gaze, strict=True):
            if film == "release" and i == s.PICKS[-1]:
                require(
                    point["state"] == "unclear" and point["x"] is point["y"] is point["product"] is None,
                    "Do not score the last transition as a fixation",
                )
            else:
                require(
                    point["state"] == "target" and point["product"] == s.command(film, i)[0][-1], "Look"
                )
                require(0 < point["x"] < 1 and 0 < point["y"] < 1, "Target outside the frame")
        registry[film] = decoded(path, film, gaze)
    a, b = registry["carry"], registry["release"]
    require(a[: s.FORK] == b[: s.FORK], "The shared frames differ")
    require(a[-1] != b[-1] and a[s.FORK] != b[s.FORK], "Missing intervention")
    return {"decoded_frames": len(a) + len(b), "identical_prefix_frames": s.FORK}
