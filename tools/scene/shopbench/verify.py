"""Audit the published data and optional decoded frames without rendering or running a model."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

from sightline.encounters.models import sample_times

from .director import BASKET, CAST, DATA, FPS, ROWS, SIZE, STORIES, ms, seat, visits
from .inspection import RULE
from .inspection import events as inspection_events


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_motion(truth, v):
    tracks = truth["tracks"]
    require(len(tracks) == v.frames, "wrong pose count")
    clock = sample_times(ms(v.frames), every_frame=True)
    require(
        [r["ms"] for r in tracks] == [r["ms"] for r in truth["gaze"]] == clock,
        "frame timestamp mismatch",
    )
    require(truth["first_look"] == v.key(v.opening), "wrong first look")
    require(truth["first_reach"] == (v.key(v.first) if v.actions else None), "wrong first reach")
    rule = truth.get("inspection_rule")
    require(rule in (None, RULE), "unknown inspection rule")
    expected_events = inspection_events(v, tracks) if rule else v.events
    require(truth["events"] == expected_events, "event list mismatch")
    require([p["id"] for p in truth["products"]] == [v.key(r) for r in v.products], "wrong products")
    matrix = np.asarray(truth["camera"]["matrix"])

    def project(xyz):
        homogeneous = np.column_stack((xyz, np.ones(len(xyz)))) @ matrix.T
        return 0.5 + 0.5 * homogeneous[:, :2] / homogeneous[:, 3:] * [1, -1]

    wrists = np.array([t["wrist"] for t in tracks])
    speed = float(np.linalg.norm(np.diff(wrists, axis=0), axis=1).max() * FPS)
    require(speed < 2.0, "wrist discontinuity")
    aim = np.array([t["aim"] for t in tracks])
    xy = project(aim)
    for i, g in enumerate(truth["gaze"]):
        if g["state"] == "target":
            require(g["product"] in tracks[i]["units"], "unidentified target")
            item = tracks[i]["units"][g["product"]]
            require(item["pixels"] >= 80, "occluded target marked scorable")
            require(max(abs(xy[i] - [g["x"], g["y"]])) < 0.00003, "bad gaze projection")
            require(
                max(abs(aim[i] - item["xyz"] - [0.021, 0.021, 0.096])) < 0.00002, "target left package"
            )
        else:
            require(
                g["state"] in ("away", "ignore") and g["x"] is g["y"] is g["product"] is None,
                "invalid gaze mask",
            )
            if g["state"] == "away":
                require(min(xy[i]) < 0 or max(xy[i]) > 1, "away reference in frame")

    for product in truth["products"]:
        key = product["id"]
        row = ROWS.index(product["initial"])
        require(
            product == v.products[row] | dict(xy=tracks[0]["units"][key]["xy"]), "product label mismatch"
        )
        units = [t["units"][key] for t in tracks]
        xyz = np.array([r["xyz"] for r in units])
        require(np.allclose(xyz[0], seat(row)), "wrong opening stock")
        require(
            np.max(np.abs(project(xyz + [0, 0, 0.075]) - [r["xy"] for r in units])) < 0.00003,
            "bad product projection",
        )
        grip = np.array([t["grip"] == key for t in tracks])
        on_seat = np.max(abs(xyz - seat(row)), axis=1) < 0.00002
        moving = np.max(abs(np.diff(xyz, axis=0)), axis=1) > 0.00002
        require(np.all(grip[1:][moving] & grip[:-1][moving]), "product moved without a grip")
        # Recover the complete departure / reseat history from world coordinates.
        for kind, starts in (
            ("lift", on_seat[:-1] & ~on_seat[1:]),
            ("return", ~on_seat[:-1] & on_seat[1:]),
            ("touch", ~grip[:-1] & grip[1:]),
        ):
            measured = [clock[i + 1] for i in np.flatnonzero(starts)]
            expected = [
                e["start_ms"] for e in truth["events"] if e["product"] == key and e["kind"] == kind
            ]
            require(measured == expected, f"{kind} timing disagrees with product motion")
        if grip.any():
            radii = np.linalg.norm((wrists - xyz)[grip, :2], axis=1)
            require(
                np.ptp(radii) < 0.00006 and np.max(abs((wrists - xyz)[grip, 2] - 0.052)) < 0.00002,
                "wrist detached from product",
            )
        if grip[-1]:
            final = "hand"
            require(units[-1]["pixels"] >= 80, "final hold invisible")
        elif np.allclose(xyz[-1], BASKET):
            final = "basket"
        else:
            final = next((name for j, name in enumerate(ROWS) if np.allclose(xyz[-1], seat(j))), None)
        require(product["final"] == final, "wrong ending")
        # The dedicated turn must still be verified over its original interval.
        for e in v.events:
            if e["product"] != key:
                continue
            first = clock.index(e["start_ms"])
            stop = next((j for j, x in enumerate(clock) if x >= e["end_ms"]), len(clock))
            require(first < stop and 0 <= e["start_ms"] < e["end_ms"] <= ms(v.frames), "bad window")
            if e["kind"] == "attempt":
                require(not grip[first:stop].any() and on_seat[first:stop].all(), "false short reach")
            if e["kind"] == "adjust":
                require(
                    on_seat[first:stop].all() and np.ptp([u["yaw"] for u in units[first:stop]]) > 20,
                    "no seated rotation",
                )
            if e["kind"] == "inspect":
                require(
                    grip[first:stop].all() and np.ptp([u["yaw"] for u in units[first:stop]]) > 20,
                    "no in-hand turn",
                )
            if e["kind"] == "held":
                require(first == len(clock) - 1 and grip[-1], "wrong terminal hold")
    return speed


def check_video(path, v, decode):
    with av.open(str(path)) as movie:
        require(len(movie.streams) == len(movie.streams.video) == 1, "unexpected stream")
        stream = movie.streams.video[0]
        codec = stream.codec_context
        codec.thread_count = 2
        require(
            codec.name == "h264" and (codec.width, codec.height) == SIZE and codec.pix_fmt == "yuv420p",
            "wrong codec or dimensions",
        )
        require(
            stream.average_rate == FPS
            and stream.frames == v.frames
            and stream.duration * stream.time_base == Fraction(v.frames, FPS),
            "wrong frame count or duration",
        )
        if decode:
            n = 0
            for frame in movie.decode(video=0):
                require(
                    frame.pts * frame.time_base == Fraction(n, FPS), "bad decoded presentation timestamp"
                )
                n += 1
            require(n == v.frames, "truncated video")


def check_pair(root, group):
    require(len(group) == 2, "incomplete pair")
    a, b = group
    fork = a["shared_frames"]
    require(
        (a["split"], a["shopper"], a["frames"], fork)
        == (b["split"], b["shopper"], b["frames"], b["shared_frames"]),
        "mismatched pairing",
    )

    def packets(row):
        with av.open(str(root / row["video"])) as movie:
            return [bytes(p) for p in movie.demux(video=0) if p.size]

    x, y = packets(a), packets(b)
    require(
        len(x) == len(y) == a["frames"] and x[:fork] == y[:fork] and x[fork:] != y[fork:],
        f"paired video mismatch for {a['id']} and {b['id']}",
    )


def verify(root=DATA, decode=False):
    raw = (root / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    require(
        (manifest["version"], manifest["fps"], manifest["width"], manifest["height"]) == (1, FPS, *SIZE),
        "unsupported dataset version",
    )
    cases = manifest["cases"]
    expected = {v.id: v for v in visits()}
    require(sorted(expected) == sorted(c["id"] for c in cases), "missing, duplicate or unexpected cases")
    require(len(set(CAST)) == len(CAST), "repeated rig")
    require(len({c["sha256"] for c in cases}) == len(cases), "duplicate video content")
    pairs = defaultdict(list)
    totals = defaultdict(Counter)
    fastest = 0
    for row in cases:
        v = expected[row["id"]]
        try:
            for k in ("split", "shopper", "scenario", "tags", "frames", "pair"):
                require(row[k] == getattr(v, k), f"wrong {k}")
            require(
                row["duration_ms"] == ms(v.frames) and row["shared_frames"] == v.fork, "wrong timing"
            )
            for key, suffix, digest in (("video", "mp4", "sha256"), ("truth", "json", "truth_sha256")):
                require(
                    row[key] == f"{'videos' if key == 'video' else 'truth'}/{v.id}.{suffix}",
                    "unexpected path",
                )
                path = root / row[key]
                with path.open("rb") as fp:
                    require(
                        hashlib.file_digest(fp, "sha256").hexdigest() == row[digest], f"changed {key}"
                    )
            truth = json.loads((root / row["truth"]).read_bytes())
            require(truth["id"] == v.id, "wrong answer key")
            if manifest.get("revision") == "1.2":
                require(
                    truth.get("inspection_rule") == manifest.get("inspection_rule") == RULE,
                    "wrong inspection policy",
                )
            fastest = max(fastest, verify_motion(truth, v))
            check_video(root / row["video"], v, decode)
        except (KeyError, ValueError, OSError) as exc:
            raise ValueError(f"{v.id} ({v.scenario}): {exc}") from exc
        if v.pair:
            pairs[v.pair].append(row)
        totals["splits"][v.split] += 1
        totals["events"].update(e["kind"] for e in truth["events"])
        totals["tags"].update(v.tags)
        totals["gaze"].update(g["state"] for g in truth["gaze"])
        ticks = set(sample_times(ms(v.frames)))
        totals["sparse_gaze"].update(g["state"] for g in truth["gaze"] if g["ms"] in ticks)
        totals["windows_on_12_ticks"].update(
            e["kind"]
            for e in truth["events"]
            if any(e["start_ms"] <= tick < e["end_ms"] for tick in ticks)
        )
    for group in pairs.values():
        check_pair(root, group)
    return dict(
        manifest_sha256=hashlib.sha256(raw).hexdigest(),
        videos=len(cases),
        shoppers=len(CAST),
        scenarios=len(STORIES),
        pairs=len(pairs),
        frames=sum(v.frames for v in expected.values()),
        decoded=decode,
        max_wrist_speed_m_s=round(fastest, 4),
        **totals,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=DATA)
    cli.add_argument(
        "--decode", action="store_true", help="Decode every video and check every timestamp"
    )
    opts = cli.parse_args()
    print(json.dumps(verify(opts.root, opts.decode), indent=2))
