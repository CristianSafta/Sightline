"""Replay labels from packaged RGB pictures and verify the two independent passes."""

from __future__ import annotations

import json

import numpy as np

from sightline.interactions import GLANCE_STILLS
from tools.customer.trial import ROOT, check, load, sha
from tools.glance import align, binning, close, local, packets, repeat, score
from tools.scene.glance import glance_pixels, glance_proof

LOCKS = {
    "glance-pixels": "c0707eddb2a93b45449c25e953ec5acf6e07883c0389800e893623594374ac00",
    "glance-close": "e11479be366241f469fd8c8efc4f036e7aea04bdbb2f63b1c4df715523a3b8f4",
    "glance-alignment": "ecbd3b21a067657c15a284539e2f23c48338e11578e8ed864fed390b383c494d",
    "glance": "5df1dd89393d8ece140158d746ef1ed19bb3e68f23e176a1afeaf7622d270acf",
    "glance-repeat": "ffc6a96bf1495ede4034bd214507116bb05b97c57161df8b8bf778c31d41b54f",
    "glance-local": "d8db4f65ea888424a37eed28c03345bf3075da5f1cde9be72a32deddc137aea6",
}


def locked(root, name):
    data = (root / "docs" / (name + ".json")).read_bytes().replace(b"\r\n", b"\n")
    check(sha(data) == LOCKS[name], "Changed " + name + " results")
    return json.loads(data)


def pixels(root, audit):
    for a, b in score.pairs("eyes"):
        arrays = [
            np.frombuffer(packets.public_rgb(root, k), np.uint8).reshape(720, 1280, 3) for k in (a, b)
        ]
        delta = glance_pixels.difference(audit["rows"][a], audit["rows"][b], arrays)
        check(delta == audit["pairs"][a[:-2]], "Eye change differs from the rig record")


def verify(root=ROOT, full=True):
    path = root / "tools/scene/glance/audit.json"
    check(sha(path.read_bytes().replace(b"\r\n", b"\n")) == glance_proof.PUBLISHED, "Changed rig report")
    audit = load(path)
    glance_proof.verify(audit)
    if full:
        pixels(root, audit)
    data = locked(root, "glance")
    check({f["file"] for f in data["frames"].values()} == set(GLANCE_STILLS), "Wrong public picture set")
    main = score.results(data["frames"], data["readings"], root, full)
    check(json.loads(json.dumps(main)) == data, "First pass changed")
    second = locked(root, "glance-repeat")
    check(repeat.report(second["readings"], root) == second, "Repeat results changed")
    baseline = locked(root, "glance-local")
    check(local.report(baseline["outputs"], root) == baseline, "Local method changed")
    zoom = locked(root, "glance-close")
    compare_close = close.report(zoom["readings"], zoom["templates"], root, full)
    check(json.loads(json.dumps(compare_close)) == zoom, "Close-view assignments changed")
    aligned = locked(root, "glance-alignment")
    check(align.results(aligned["templates"], root) == aligned, "Changed alignment arithmetic")
    block = locked(root, "glance-pixels")
    if full:
        check(binning.measure(root) == block, "Changed eye-pixel result")
        check(zoom["templates"] == close.local(root), "Changed local reference comparison")
        check(align.replay(root) == aligned, "Changed face alignment results")

    return dict(
        images=len(data["frames"]),
        presentations=len(data["readings"]) + len(second["readings"]) + len(zoom["readings"]),
        first=data["summary"]["pairs"]["eyes"],
        second=second["summary"]["pairs"]["eyes"],
        both=second["comparison"]["both"],
        opposite=second["comparison"]["opposite"],
        local_boxes=baseline["summary"]["box"]["pairs"]["eyes"],
        local_point=baseline["summary"]["point"]["pairs"]["eyes"],
    )


if __name__ == "__main__":
    print(verify())
