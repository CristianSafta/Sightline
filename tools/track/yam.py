"""Frozen CPU test of the original Sightline label matcher on RoboTrack-Bench YAM."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import re
import subprocess
import time
import urllib.request
from pathlib import Path
from zipfile import ZipFile

import av
import cv2
import numpy as np

from tools.track.summary import (
    GAPS,
    MANIFEST,
    METADATA,
    METHODS,
    MOTION,
    NOTICE,
    PROTOCOL,
    REV,
    ROOT,
    SOURCE,
    TRACKER,
    add,
    check_hashes,
    empty,
    encode,
    quantile,
    require,
    sha,
    summarize,
)

WORK = ROOT / ".local/yam"
HERE = Path(__file__).resolve().parent
W, H = 320, 180
MAX_BYTES = 16 * 1024 * 1024


def keep(dest, value):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        require(dest.read_bytes() == value, f"Existing file differs: {dest.name}")
    else:
        with dest.open("xb") as stream:
            stream.write(value)


def acquire(folder, item, fetch, expected=None):
    dest = folder / item
    if dest.exists():
        require(dest.stat().st_size < MAX_BYTES, "Source too large")
        data = dest.read_bytes()
    else:
        require(fetch, f"Missing {item}. Fetch sources first.")
        mode = "raw" if item == "metadata.jsonl" else "resolve"
        url = f"{SOURCE}/{mode}/{REV}/{item}"
        for attempt in range(4):
            try:
                with urllib.request.urlopen(url, timeout=45) as response:
                    data = response.read(MAX_BYTES)
                    require(
                        response.status == 200 and response.url.startswith("https://"),
                        "Source unavailable",
                    )
                break
            except OSError:
                if attempt == 3:
                    raise
                time.sleep(1 + attempt)
        require(0 < len(data) < MAX_BYTES, "Unexpected source size")
        if item.endswith(".mp4"):
            require(data[4:8] == b"ftyp", "Not an MP4")
        if item.endswith(".npz"):
            require(data[:4] == b"PK\x03\x04", "Not an NPZ")
    digest = sha(data)
    if expected:
        require(expected == digest, f"Wrong source digest for {item}")
    if not dest.exists():
        keep(dest, data)
    return dest, digest


def catalog(folder, fetch=False):
    source, _ = acquire(folder, "metadata.jsonl", fetch, METADATA)
    rows = [json.loads(line) for line in source.read_bytes().splitlines()]
    clips = [r for r in rows if r["embodiment"] == "YAM"]
    require(len(clips) == len({r["clip"] for r in clips}) == 24, "Wrong clip count")
    require(
        sum(r["points"] for r in clips) == 263 and sum(r["frames"] for r in clips) == 7188,
        "Bad population",
    )
    for row in clips:
        require(
            row["source"] == "MolmoAct2" and re.fullmatch(r"[a-zA-Z0-9_-]+", row["clip"]), "Bad clip"
        )
        require(row["file_name"] == row["clip"] + "/video.mp4", "Unexpected source")
    return clips


def get_sources(folder, fetch=False):
    files = {}
    official = HERE / "sources.json"
    manifest = json.loads(official.read_bytes())
    for n, row in enumerate(catalog(folder, fetch), 1):
        for file in ("video.mp4", "point_tracks.npz"):
            key = row["clip"] + "/" + file
            path, digest = acquire(folder, key, fetch, manifest[key])
            files[key] = digest
        print(f"Checked {n}/24", row["clip"], path.stat().st_size, flush=True)
    require(files == manifest, "Unexpected sources")
    keep(folder / "sources.json", encode(files))
    print("Source manifest", sha(encode(files)))
    return files


def read_labels(folder, row):
    dims = (row["frames"], row["points"])
    path = folder / row["clip"] / "point_tracks.npz"
    with ZipFile(path) as z:
        require(sum(f.file_size for f in z.infolist()) < MAX_BYTES, "Large label archive")
    with np.load(path, allow_pickle=False) as z:
        names = sorted(z.files)
        xy = z["trajs_2d"].astype(np.float64)
        visible = z["visibility"]
        query = z["query_frames"]
        require(query.dtype.kind in "iu" and query.shape == (dims[1],), "Bad queries")
        require(visible.shape == dims and set(np.unique(visible)) <= {0, 1}, "Bad visibility")
        require(xy.shape == (*dims, 2), "Wrong position dimensions")
        mask = visible == 1
        require(
            np.all(mask.any(axis=0)) and np.array_equal(mask.argmax(axis=0), query),
            "First visibility mismatch",
        )
        require(np.isfinite(xy[mask]).all(), "Bad visible coordinates")
    return xy / 2, mask, query.astype(int), names


def decode(folder, row):
    begin = time.perf_counter()
    rgb = np.empty((row["frames"], H, W, 3), dtype=np.uint8)
    stamps = []
    with av.open(str(folder / row["file_name"])) as media:
        stream = media.streams.video[0]
        stream.cctx.thread_count = 1
        for i, frame in enumerate(media.decode(stream)):
            require((frame.width, frame.height) == (640, 360), "Unexpected RGB dimensions")
            require(frame.pts is not None and frame.time_base is not None, "Missing source clock")
            stamps.append(frame.pts * frame.time_base)
            value = frame.reformat(
                width=W, height=H, format="rgb24", interpolation="BILINEAR", threads=1
            )
            rgb[i] = value.to_ndarray()
    require(len(stamps) == row["frames"], "Wrong number of frames")
    require(all(a < b for a, b in zip(stamps[:-1], stamps[1:], strict=True)), "Bad clock")
    elapsed = (time.perf_counter() - begin) * 1000
    rate = (len(stamps) - 1) / (stamps[-1] - stamps[0])
    return rgb, str(rate), elapsed


def worker(queries, frames):
    return json.loads(
        subprocess.run(
            ["node", str(HERE / "observe.mjs"), encode(queries).decode().strip()],
            input=frames.tobytes(),
            stdout=subprocess.PIPE,
            check=True,
            timeout=600,
        ).stdout
    )


LK = {
    "winSize": (21, 21),
    "maxLevel": 3,
    "criteria": (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 30, 0.01),
    "minEigThreshold": 0.0001,
}


def flow_step(a, b, initial):
    def go(previous, current, start):
        point, good, _ = cv2.calcOpticalFlowPyrLK(previous, current, start, None, **LK)
        if not good[0, 0] or not np.all(np.isfinite(point)):
            return None
        return point

    end = go(a, b, initial)
    if end is None or not (0 <= end[0, 0, 0] < W and 0 <= end[0, 0, 1] < H):
        return None
    back = go(b, a, end)
    if back is None or np.linalg.norm(back - initial) > 1.5:
        return None
    return end


def flow(queries, frames):
    start = time.perf_counter()
    greys = [cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY) for frame in frames]
    grey_ms = (time.perf_counter() - start) * 1000
    answers = []
    start = time.perf_counter()
    for q, x, y in queries:
        point = np.array([[[x, y]]], dtype=np.float32)
        trace = []
        for index in range(q + 2, len(greys), 2):
            if point is not None:
                point = flow_step(greys[index - 2], greys[index], point)
            trace.append(point[0, 0].tolist() if point is not None else None)
        answers.append(trace)
    return answers, grey_ms, (time.perf_counter() - start) * 1000


def observe_clip(folder, row):
    xy, _, q, names = read_labels(folder, row)
    require(names == ["query_frames", "trajs_2d", "visibility"], "Inspect extra metadata before scoring")
    queries = [[int(t), *xy[t, j].tolist()] for j, t in enumerate(q)]
    rgb, rate, decode_ms = decode(folder, row)
    input_hash = hashlib.sha256(encode(queries))
    input_hash.update(memoryview(rgb))
    study = worker(queries, rgb)
    lk, grey, track = flow(queries, rgb)
    costs = study["cost"]
    count = sum(len(range(t + 2, len(rgb), 2)) for t in q)
    require(len(costs) == count, "Observation budget changed")
    timing = dict(
        frames=len(rgb),
        samples=count,
        decoder_ms=decode_ms,
        initial_ms=study["init"],
        tracker_ms=sum(costs),
        greyscale_ms=grey,
        lk_ms=track,
        measurements_ms=costs,
    )
    record = dict(worker=study["results"], flow=lk, rate=rate, input=input_hash.hexdigest())
    return record, timing


def versions():
    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "opencv": cv2.__version__,
        "av": av.__version__,
        "ffmpeg": {key: list(value) for key, value in av.library_versions.items()},
        "node": subprocess.check_output(["node", "--version"], text=True).strip(),
    }


def run(folder, fetch=False, *, repeat=False):
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    check_hashes()
    get_sources(folder, fetch)
    for ordinal, row in enumerate(catalog(folder), 1):
        code = row["clip"]
        dest = folder / "answers" / (code + ".json")
        costs = folder / "times" / (code + ".json")
        if not repeat and dest.exists() and costs.exists():
            continue
        record, timing = observe_clip(folder, row)
        keep(dest, encode(record))
        if not repeat or not costs.exists():
            keep(costs, encode(timing))
        print(f"{ordinal}/24", code, sha(encode(record)), timing["samples"], flush=True)
    keep(folder / "versions.json", encode(versions()))


def score_point(xy, visible, packet, flow):
    require(
        len(xy) == len(visible) == len(packet["observations"]) == len(flow) + 1, "Wrong sample count"
    )
    require(visible[0], "Hidden query")
    status = packet["observations"][0][0]
    require(status in ("observed", "untextured", "ambiguous"), "Invalid initial sample")
    if status == "observed":
        require(packet["observations"][0] == ["observed", 0, 0], "Initial displacement changed")
    else:
        require(all(r == [status] for r in packet["observations"]), "Reacquired rejected query")
    start = xy[0]
    offsets = [math.dist(pos, start) if shown else None for pos, shown in zip(xy, visible, strict=True)]
    peak = max((n for n in offsets[1:] if n is not None), default=None)
    group = "no_visible" if peak is None else "large" if peak >= 16 else "small"
    counts = empty()
    counts["tracks"] = 1
    counts["initial"][status] = 1
    accurate = set()
    terminated = False
    for i in range(1, len(xy)):
        obs = packet["observations"][i]
        if obs[0] == "observed":
            require(len(obs) == 3 and all(type(j) is int for j in obs[1:]), "Invalid displacement")
            tracker = (start[0] + obs[1], start[1] + obs[2])
        else:
            require(len(obs) == 1 and obs[0] in GAPS, "Bad gap status")
            counts["gaps"][obs[0]] += 1
            tracker = None
        prediction = flow[i - 1]
        require(not terminated or prediction is None, "Flow restarted")
        terminated = prediction is None
        shown = bool(visible[i])
        far = shown and offsets[i] >= 16
        counts["visible" if shown else "hidden"] += 1
        counts["far"] += int(far)
        for name, point in zip(METHODS, (tracker, start, prediction), strict=True):
            if point is None:
                continue
            require(len(point) == 2 and all(math.isfinite(j) for j in point), "Bad prediction")
            if not shown:
                kind = "false_visible"
            elif math.dist(point, xy[i]) < 8:
                kind = "correct"
                if name == "tracker":
                    accurate.add(i)
            else:
                kind = "misplaced"
            counts[name][kind] += 1
            if kind != "correct":
                counts[name]["bad_tracks"] = 1
            if far:
                counts[name]["far_" + kind] += 1
    selected = packet["picks"]
    if len(xy) >= 5:
        require(selected == sorted(set(selected)) and len(selected) == 5, "Invalid selector")
        require(selected[0] == 0 and selected[-1] == len(xy) - 1, "Wrong endpoints")
        if group == "large":
            target = {i for i, d in enumerate(offsets) if d is not None and d >= 0.8 * peak}
            even = {(i * (len(xy) - 1) + 2) // 4 for i in range(5)}
            a = bool(target.intersection(selected))
            b = bool(target & even)
            key = "both" if a and b else "selected_only" if a else "even_only" if b else "neither"
            counts["five"][key] = 1
            counts["five"]["tracked_witness"] = int(bool((target & accurate).intersection(selected)))
    else:
        require(selected == [], "Short packet")
    return group, counts


def score_clip(folder, row):
    code = row["clip"]
    xy, visible, query, _ = read_labels(folder, row)
    output = (folder / "answers" / (code + ".json")).read_bytes()
    record = json.loads(output)
    by_motion = {name: empty() for name in MOTION}
    for j, (t, packet, flow) in enumerate(zip(query, record["worker"], record["flow"], strict=True)):
        key, counts = score_point(xy[t::2, j], visible[t::2, j], packet, flow)
        add(by_motion[key], counts)
    return dict(
        source=code,
        frames=row["frames"],
        points=row["points"],
        rate=record["rate"],
        motion=by_motion,
        output=sha(output),
        input=record["input"],
    )


def clocks(folder, clips):
    costs = []
    timing = {key: 0 for key in ("decoder_ms", "initial_ms", "tracker_ms", "greyscale_ms", "lk_ms")}
    for clip in clips:
        values = json.loads((folder / "times" / (clip["source"] + ".json")).read_bytes())
        current = values["measurements_ms"]
        expected = sum(group["visible"] + group["hidden"] for group in clip["motion"].values())
        require(
            len(current) == values["samples"] == expected and values["frames"] == clip["frames"],
            "Clock error",
        )
        require(
            all(value >= 0 for value in current) and abs(sum(current) - values["tracker_ms"]) < 1e-6,
            "Bad durations",
        )
        costs.extend(current)
        for key in timing:
            timing[key] += values[key]
    costs.sort()
    return dict(
        samples=len(costs),
        p50=round(quantile(costs, 0.5), 6),
        p95=round(quantile(costs, 0.95), 6),
        **{key: round(value, 3) for key, value in timing.items()},
    )


def score(folder):
    check_hashes()
    clips = [score_clip(folder, row) for row in catalog(folder)]
    timings = clocks(folder, clips)
    raw = dict(
        schema="sightline-track/1",
        protocol=PROTOCOL,
        tracker=TRACKER,
        metadata=METADATA,
        revision=REV,
        manifest=MANIFEST,
        notice=NOTICE,
        timings=timings,
        versions=json.loads((folder / "versions.json").read_bytes()),
        summary=summarize(clips),
        clips=clips,
    )
    data = encode(raw)
    keep(folder / "results.json", data)
    print("Evidence", sha(data), len(data), "bytes", flush=True)
    return raw


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Download missing, pinned inputs")
    parser.add_argument(
        "--repeat", action="store_true", help="Recompute even if a private answer exists"
    )
    parser.add_argument("--score-only", action="store_true", help="Score existing worker observations")
    args = parser.parse_args()
    if args.score_only:
        check_hashes()
        get_sources(WORK, args.fetch)
    else:
        run(WORK, args.fetch, repeat=args.repeat)
    report = score(WORK)
    print(json.dumps(report["summary"], indent=2))
