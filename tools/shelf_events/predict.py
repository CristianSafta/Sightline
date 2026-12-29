"""Freeze timed suggestions before scoring. No annotation read in this step."""

from __future__ import annotations

import argparse
import json
import struct
import subprocess
from dataclasses import asdict
from hashlib import file_digest
from pathlib import Path

import cv2
import numpy as np

from tools.merl import stream_trigger as st
from tools.merl.after import SESSIONS
from tools.merl.baseline import ZIP_SHA, load_reference
from tools.merl.prepare import BASE, digest, require, save, sha
from tools.merl.stream_prepare import CODE, MODEL, WEIGHTS
from tools.shelf_events import picker as pk
from tools.shelf_events.train import EXPECTED, GAP, HOME, validate
from tools.shelf_events.video import frames, luma, source, visit_grid

OUTPUT = HOME / "predictions.json"
HERE = Path(__file__).resolve().parent
BROWSER = HERE / "edge.mjs"
SOURCE = HERE.parents[1]
PROTOCOL = SOURCE / "docs" / "shelf-events-protocol.md"
LOCK = HERE / "inputs.json"
POSITIONS = (36, 41, 46, 51, 56)
BASIC = ("fixed", "median", "paired", "direct", "even", "earlier", "later", "wide")
EDGES = tuple(f"edge{k}" for k in POSITIONS)
ARMS = (*BASIC, "specialist", *EDGES)


def stamp(p):
    return sha(p.read_bytes().replace(b"\r\n", b"\n"))


def pins():
    require(stamp(Path(st.__file__)) == CODE, "Changed detector")
    require(sha(MODEL.read_bytes()) == WEIGHTS, "Changed fit")
    project = Path(st.__file__).resolve().parent
    return dict(
        protocol=stamp(PROTOCOL),
        forward=WEIGHTS,
        backward=EXPECTED,
        specialist=ZIP_SHA,
        gap=GAP,
        code={
            p.name: stamp(p)
            for p in (
                BROWSER,
                SOURCE / "ui/edgeMotion.ts",
                HERE / "picker.py",
                HERE / "train.py",
                HERE / "video.py",
                HERE / "predict.py",
                project / "stream_trigger.py",
                project / "stream_train.py",
                project / "windows.py",
                project / "baseline.py",
            )
        },
    )


def archive_inputs():
    require(json.loads(LOCK.read_bytes()) == pins(), "Changed method or protocol")


def specialist(ref, key, n):
    info = ref.sessions[key]
    require((info.last_thumbnail - 3) % 6 == 0, "Partial output chunk")
    length = (info.last_thumbnail - 3) // 6
    classes = []
    warnings = set()
    for j in range(length):
        frame = 12 * j + 13
        decision = ref.predict(*key, frame, n)
        if decision.length_warning:
            warnings.add(decision.length_warning)
        allowed = (
            decision.all_covered
            and len(decision.possible_rows) == 1
            and not any(v.tied for v in decision.variants)
        )
        if allowed:
            require(decision.row == info.first_row + j, "Unexpected predictor clock")
        classes.append(decision.label if allowed else None)
    return pk.specialist_packets(classes, n), dict(
        chunks=length,
        unknown=classes.count(None),
        warnings=sorted(warnings),
        extra=max(0, n - (2 * info.last_thumbnail + 2)),
    )


def edge(clock, preview):
    require(len(preview) == len(clock) * 160 * 118, "Wrong preview dimensions")
    head = struct.pack("<I", len(clock)) + np.asarray(clock, dtype="<u4").tobytes()
    output = subprocess.run(
        ["node", str(BROWSER)], input=head + preview, capture_output=True, timeout=90
    )
    if output.returncode:
        raise RuntimeError(output.stderr.decode("utf8", errors="replace")[-1800:])
    results = json.loads(output.stdout)
    require(set(results) == set(map(str, POSITIONS)), "Wrong shelf line settings")
    rows = {}
    for k in POSITIONS:
        arm = []
        for v in results[str(k)]:
            require(
                set(v) == {"cue", "picked", "backward", "clipped"}
                and all(t in clock for t in v["picked"]),
                "Unexpected frame",
            )
            require(v["picked"][1] == v["cue"] and v["picked"][3] == v["backward"], "Timing mismatch")
            arm.append(pk.Proposal(v["cue"], tuple(v["picked"]), v["backward"], v["clipped"]))
        rows[f"edge{k}"] = arm
    return rows


def record(movie):
    with source(movie) as (cap, n):
        clock = visit_grid(n)
        want = set(clock)
        gray = np.empty((n // 3, 170, 230), np.uint8)
        preview = bytearray()
        for i, bgr in frames(cap, n, lambda t: t % 3 == 0 or t in want):
            if i % 3 == 0:
                gray[i // 3 - 1] = pk.gray_tick(bgr)
            if i in want:
                preview.extend(luma(bgr).tobytes())
    return n, clock, gray, preview


def find(recording, forward, withdrawal):
    n, clock, gray, preview = recording
    x = pk.features(gray)
    y = pk.features(gray[::-1])
    f, df = pk.triggers(st.votes(forward, x))
    b, db = pk.triggers(st.votes(forward, y), reverse=True)
    d, dd = pk.triggers(st.votes(withdrawal, x))
    paired = pk.bracket(f, b, n)
    proposals = {
        "fixed": pk.bracket(f, [], n),
        "median": pk.bracket(f, [], n, fallback=GAP),
        "paired": paired,
        "direct": pk.bracket(f, d, n),
        "even": [pk.even(a) for a in paired],
        "earlier": [pk.padded(a, n, lead=75) for a in paired],
        "later": [pk.padded(a, n, tail=75) for a in paired],
        "wide": [pk.padded(a, n, lead=75, tail=75) for a in paired],
        **edge(clock, preview),
    }
    counts = dict(forward=len(f), reverse=len(b), withdrawal=len(d), over_cap=[df, db, dd])
    return proposals, counts


def generate():
    cv2.setNumThreads(1)
    archive_inputs()
    path, gap = validate()
    require(gap == GAP, "Different fixed offset")
    forward = cv2.ml.RTrees_load(str(MODEL))
    withdrawal = cv2.ml.RTrees_load(str(path))
    ref = load_reference()
    require(set(ref.sessions) == set(SESSIONS) and len(SESSIONS) == 28, "Different test set")
    results = []
    for ix, key in enumerate(SESSIONS, 1):
        p, s = key
        movie = BASE / f"{p}_{s}_crop.mp4"
        with movie.open("rb") as f:
            source_sha = file_digest(f, "sha256").hexdigest()
        data = record(movie)
        n = data[0]
        methods, counts = find(data, forward, withdrawal)
        methods["specialist"], info = specialist(ref, key, n)
        require(set(methods) == set(ARMS), "Missing picker")
        results.append(
            dict(
                key=key,
                video=source_sha,
                frames=n,
                counts=counts,
                reference=info,
                methods={arm: [asdict(a) for a in methods[arm]] for arm in ARMS},
            )
        )
        print(f"Prepared {ix}/28 complete recordings", flush=True)
    return dict(pins=pins(), recordings=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--prepare", action="store_true", help="Write or exactly compare the private selection."
    )
    args = parser.parse_args()
    data = generate()
    if args.prepare:
        save(OUTPUT, data)
    print("Prediction digest", digest(data))


if __name__ == "__main__":
    main()
