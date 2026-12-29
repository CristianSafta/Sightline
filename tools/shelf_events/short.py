"""Independent picks on cut inputs, sampled on the camera clock without Chrome."""

from __future__ import annotations

import argparse
import json
from hashlib import file_digest

import cv2

from tools.merl.after import SESSIONS
from tools.merl.prepare import digest, require, save
from tools.shelf_events.cuts import FOLDER, MANIFEST, PROTOCOL
from tools.shelf_events.predict import SOURCE, archive_inputs, edge, stamp
from tools.shelf_events.video import frames, luma, visit_grid

REFERENCE = FOLDER / "replay.json"


def read_clips():
    archive_inputs()
    plan = json.loads(MANIFEST.read_bytes())
    require(
        stamp(SOURCE / "docs/edge-browser-protocol.md") == PROTOCOL == plan["protocol"],
        "Changed cut protocol",
    )
    records = plan["recordings"]
    require([tuple(r["key"]) for r in records] == list(SESSIONS), "Unexpected sessions")
    total = number = 0
    for r in records:
        start = 0
        for clip in r["clips"]:
            require(
                clip["file"] == f"part-{number:04d}.mp4"
                and start == clip["start"]
                and 18 <= clip["count"] <= 600,
                "Invalid clip",
            )
            with (FOLDER / clip["file"]).open("rb") as source_file:
                require(file_digest(source_file, "sha256").hexdigest() == clip["sha"], "Changed clip")
            number += 1
            start += clip["count"]
        total += start
    require(total == 115662, "Incomplete input")
    return records


def choose(clip):
    # The last fragment can be shorter than two seconds.
    cap = cv2.VideoCapture(str(FOLDER / clip["file"]), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    try:
        require(cap.isOpened() and [cap.get(i) for i in (3, 4, 5)] == [920, 680, 30], "Wrong fragment")
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        require(n == clip["count"], "Different frame count")
        clock = visit_grid(n)
        want = set(clock)
        preview = bytearray()
        for _, bgr in frames(cap, n, want.__contains__):
            preview.extend(luma(bgr).tobytes())
    finally:
        cap.release()
    picks = edge(clock, preview)["edge46"]
    return dict(
        frames=[t - 1 for t in clock],
        suggestions=[dict(picked=[t - 1 for t in q.picked], clipped=q.clipped) for q in picks],
    )


def run():
    cv2.setNumThreads(1)
    data = {}
    for j, r in enumerate(read_clips(), 1):
        for clip in r["clips"]:
            data[clip["file"]] = choose(clip)
        print(j, "of 28 recordings done", flush=True)
    print("Replay digest", digest(data), flush=True)
    save(REFERENCE, data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true", required=True)
    parser.parse_args()
    run()
