"""Prepare held-out recording segments using only video and the locked clip rule."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tools.merl.prepare import BASE, require, save
from tools.shelf_events.cuts import session
from tools.shelf_events.predict import SOURCE, stamp

HOME = BASE / "triage"
INPUTS = Path(__file__).with_name("inputs.json")
MANIFEST = HOME / "manifest.json"
LOCK = "6697b0d05167994609b7db0db4d2580ebc53bc5f32a58073f6c62989a796cf2b"
PLAN = SOURCE / "docs/triage-protocol.md"
PEOPLE = tuple(range(9, 27))


def inputs():
    files = json.loads(INPUTS.read_bytes())
    require(files["protocol"] == LOCK == stamp(PLAN), "Triage plan changed")
    require([row["person"] for row in files["videos"]] == list(PEOPLE), "Missing camera session")
    return files["videos"]


def prepare():
    HOME.mkdir(exist_ok=True)
    records = []
    count = 0
    for row in inputs():
        key = (row["person"], 2)
        require((BASE / f"{key[0]}_2_crop.mp4").stat().st_size == row["size"], "Movie size changed")
        record = session(key, count, HOME)
        require(record["video"] == row["sha"], "Unexpected video")
        count += len(record["clips"])
        records.append(record)
        print("Checked", len(records), "of 18 recordings", count, "clips", flush=True)
    save(MANIFEST, {"protocol": LOCK, "recordings": records})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true", required=True)
    parser.parse_args()
    prepare()
