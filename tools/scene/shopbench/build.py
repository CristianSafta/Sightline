"""Render complete films and publish matched references. Use python -m tools.scene.shopbench.build."""

import argparse
import hashlib
import json
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

from .director import CACHE, DATA, FPS, ROOT, SIZE, STORIES, ms, visits
from .render import Renderer
from .rig import Actor

HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data, pretty=False):
    temp = path.with_suffix(".tmp")
    temp.write_text(
        json.dumps(
            data,
            indent=2 if pretty else None,
            separators=None if pretty else (",", ":"),
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    temp.replace(path)


def inputs():
    paths = [
        HERE / p
        for p in (
            "build.py",
            "director.py",
            "render.py",
            "store.py",
            "rig.py",
            "assets.txt",
            "export.py",
        )
    ]
    paths += [HERE.parent / "transfer" / p for p in ("motion.py", "assets.json")]
    return {path.relative_to(ROOT).as_posix(): digest(path) for path in paths}


def track_sample(camera, pose, actor, v, f, rgba):
    # Object IDs share the colour pass's depth test. Count only solid pixels
    # in the projected envelope of each unit, excluding antialiased boundaries.
    mask = rgba[:, :, 3]
    items = {}
    for row, (pos, yaw) in pose["objects"].items():
        xy = camera.project(pos + [0, 0, 0.075])
        x, y = [round(a * b) for a, b in zip(xy, SIZE, strict=True)]
        pixels = int(
            np.count_nonzero(mask[max(0, y - 75) : y + 76, max(0, x - 48) : x + 49] == [79, 179][row])
        )
        items[v.key(row)] = {
            "xyz": pos.round(5).tolist(),
            "xy": xy,
            "yaw": round(float(yaw), 3),
            "pixels": pixels,
        }
    state = pose["state"]
    point = camera.project(pose["point"])
    if state == "target" and (items[pose["key"]]["pixels"] < 80 or min(point) < 0 or max(point) > 1):
        state = "ignore"
    if state == "away" and min(point) >= 0 and max(point) <= 1:
        raise ValueError("Away point inside picture")
    gaze = dict(
        ms=ms(f),
        state=state,
        x=point[0] if state == "target" else None,
        y=point[1] if state == "target" else None,
        product=pose["key"] if state == "target" else None,
    )

    def xyz(n):
        return actor.pos[n].round(5).tolist()

    grip = next(
        (v.key(a.row) for a in v.actions if a.kind != "short" and a.close <= f <= a.release), None
    )
    frame = dict(
        ms=ms(f),
        wrist=xyz("R Hand"),
        elbow=xyz("R Forearm"),
        eye=xyz("REye"),
        aim=pose["point"].round(5).tolist(),
        units=items,
        grip=grip,
    )
    return gaze, frame


def shoot(renderer, actor, v, root):
    renderer.setup(actor, v)
    path = root / "videos" / f"{v.id}.mp4"
    ref = root / "truth" / f"{v.id}.json"
    temp = path.with_suffix(".pending")
    gaze = []
    tracks = []
    start = time.perf_counter()
    with av.open(str(temp), "w", format="mp4", options={"movflags": "+faststart"}) as out:
        stream = out.add_stream("libx264", rate=FPS)
        codec = stream.codec_context
        codec.width, codec.height = SIZE
        codec.pix_fmt = "yuv420p"
        codec.thread_count = 2
        # No lookahead or B pictures across a matched decision point.
        codec.options = {
            "preset": "veryfast",
            "qp": "21",
            "g": "72",
            "bf": "0",
            "x264-params": "rc-lookahead=0:mbtree=0:scenecut=0",
        }
        for f in range(v.frames):
            pose = v.pose(f)
            actor.solve(v, f, pose)
            pixels = renderer.draw(pose)
            g, track = track_sample(renderer.camera, pose, actor, v, f, pixels)
            gaze.append(g)
            tracks.append(track)
            frame = av.VideoFrame.from_ndarray(np.ascontiguousarray(pixels), format="rgba")
            frame.pts = f
            frame.time_base = Fraction(1, FPS)
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)
    temp.replace(path)
    products = [p | dict(xy=tracks[0]["units"][p["id"]]["xy"]) for p in v.products.values()]
    reference = dict(
        id=v.id,
        first_look=v.key(v.opening),
        first_reach=v.key(v.first) if v.actions else None,
        products=products,
        events=v.events,
        gaze=gaze,
        tracks=tracks,
        camera=dict(
            matrix=renderer.camera.matrix.round(8).tolist(),
            eye=renderer.camera.eye.round(7).tolist(),
            yaw_deg=round(v.yaw, 3),
            elevation_deg=round(v.elevation, 3),
            mirrored=v.mirror,
        ),
    )
    write(ref, reference)
    print(
        v.id,
        v.shopper,
        v.scenario,
        v.frames,
        Counter(g["state"] for g in gaze),
        round(time.perf_counter() - start, 2),
        "s",
        flush=True,
    )
    return dict(
        id=v.id,
        shopper=v.shopper,
        split=v.split,
        scenario=v.scenario,
        tags=v.tags,
        pair=v.pair,
        shared_frames=v.fork,
        video=path.relative_to(root).as_posix(),
        truth=ref.relative_to(root).as_posix(),
        frames=v.frames,
        duration_ms=ms(v.frames),
        sha256=digest(path),
        truth_sha256=digest(ref),
    )


def batch(root, preview, version, worker, jobs):
    cache = CACHE / ("render-" + hashlib.sha256(str(root.resolve()).encode()).hexdigest()[:12])
    cache.mkdir(exist_ok=True)
    rows = []
    renderer = None
    actor = None
    for v in visits():
        if v.person % jobs != worker:
            continue
        if preview and (v.person * 5) % 24 != list(STORIES).index(v.scenario):
            continue
        receipt = cache / f"{v.id}.json"
        if receipt.exists():
            saved = json.loads(receipt.read_text())
            case = saved["case"]
            if saved["source"] != version:
                raise ValueError("Source changed. Choose a fresh output directory.")
            if all(
                (root / case[k]).is_file() and digest(root / case[k]) == case[h]
                for k, h in (("video", "sha256"), ("truth", "truth_sha256"))
            ):
                rows.append(case)
                continue
        if renderer is None:
            renderer = Renderer()
        if actor is None or v.rig != actor.name:
            actor = Actor(v.rig)
        row = shoot(renderer, actor, v, root)
        write(receipt, dict(source=version, case=row))
        rows.append(row)
    return rows


def build(root, preview=False, jobs=1):
    for subdir in ("videos", "truth"):
        (root / subdir).mkdir(parents=True, exist_ok=True)
    version = inputs()
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        tasks = [pool.submit(batch, root, preview, version, i, jobs) for i in range(jobs)]
        rows = [r for task in tasks for r in task.result()]
    if inputs() != version:
        raise ValueError("Input scripts changed during rendering.")
    # Shuffle by an opaque deterministic key so truncated smoke tests don't
    # run on a single shopper. Full comparisons use all rows in a split.
    rows.sort(key=lambda r: r["id"])
    write(
        root / "manifest.json",
        dict(version=1, fps=FPS, width=SIZE[0], height=SIZE[1], source=version, cases=rows),
        True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    build(args.root or (CACHE / "preview" if args.preview else DATA), args.preview, args.jobs)
