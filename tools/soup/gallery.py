"""Cropped WebPs for review only. Inference uses the original RGB PNGs."""

from __future__ import annotations

import json

import cv2
import numpy as np

from tools.soup.cases import ROOT, cases, keep, sha
from tools.soup.score import SUBSETS, dump, inputs
from tools.soup.source import CAN, need

TOP = 96
MANIFEST = "9b46292e3ff8e5ed34c3e076b2fca6bdf987db44bd26416ed3c701c28516500a"


def image(data):
    pic = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    need(pic.shape == (480, 640, 3), "Wrong dimensions")
    success, out = cv2.imencode(".webp", pic[TOP:], [cv2.IMWRITE_WEBP_QUALITY, 82])
    need(success, "Cannot encode preview")
    return out.tobytes()


def create():
    records = {}

    def add(filename, scene, n, src):
        data = image(src)
        records[filename] = dict(scene=scene, frame=n, source=sha(src), webp=sha(data))
        keep(ROOT / "demo/finder" / filename, data)

    for subset in SUBSETS:
        index = cases(subset)
        for pair, _key, reference, query in inputs(subset):
            if not records:
                add("soup-ref.webp", CAN, 0, reference)
            n = index.index(pair) + 1
            add(f"soup-{subset}-{n:02}.webp", *pair, query)
    data = dump(dict(version=1, crop=[0, TOP, 640, 480 - TOP], images=records))
    keep(ROOT / "docs/recovery-media.json", data)
    print(len(records), sha(data))


def verify(root=ROOT):
    raw = (root / "docs/recovery-media.json").read_bytes().replace(b"\r\n", b"\n")
    need(sha(raw) == MANIFEST, "Media list changed")
    info = json.loads(raw)
    rows = info["images"]
    need(len(rows) == 113 and info["crop"] == [0, 96, 640, 384], "Unexpected media count")
    results = json.loads((root / "docs/recovery-results.json").read_bytes())
    need(rows["soup-ref.webp"]["source"] == results["reference"], "Wrong gallery reference")
    for subset in SUBSETS:
        for n, row in enumerate(results[subset]["cases"], 1):
            view = rows[f"soup-{subset}-{n:02}.webp"]
            need(
                (view["scene"], view["frame"], view["source"])
                == (row["scene"], row["frame"], row["query"]),
                "Gallery source changed",
            )
    for name, item in rows.items():
        photo = (root / "demo/finder" / name).read_bytes()
        need(sha(photo) == item["webp"], "Changed preview")
        im = cv2.imdecode(np.frombuffer(photo, np.uint8), cv2.IMREAD_COLOR)
        need(im.shape == (384, 640, 3), "Wrong preview dimensions")
    return len(rows)


if __name__ == "__main__":
    create()
