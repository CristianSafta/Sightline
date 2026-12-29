"""Check the two public AiFi comparisons without the original footage or sensor files."""

from __future__ import annotations

import json
from hashlib import sha256
from math import fsum, isfinite
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = "c2b2d60e6093b76076a7d77da1d56e26672f9f4ead5f625117d842aa784b108e"
READINGS = "5cdce8d120d5bfbda3583c5189ae26c3f5338b887670cd693d1f6ba168fff24e"
CASES = {
    "visit": (8000, "k49z", "u7co", [4, 10]),
    "earlier": (2000, "p2ct", "fr5q", [0, 4]),
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def center(samples):
    check(
        len(samples) == 120 and all(type(v) in (int, float) and isfinite(v) for v in samples),
        "Expected 120 finite readings",
    )
    ordered = sorted(samples)
    return (ordered[59] + ordered[60]) / 2


def recount(scale, starts):
    check(scale["starts"] == starts and len(scale["grams"]) == 2, "Sensor windows changed")
    before, after = map(center, scale["grams"])
    delta = round(after - before, 3)
    changes = scale["changes"]
    check(len(changes) == 12 and changes[9] == scale["delta"] == delta, "Plate median change")
    # The original shelf sum and the twelve individual changes were rounded separately.
    check(abs(fsum(changes) - scale["shelf"]) <= 13 * 0.0005, "Shelf sum")
    return delta


def verify(root: Path = ROOT):
    payload = (root / "docs/shelf-scale.json").read_bytes().replace(b"\r\n", b"\n")
    archive = (root / "tools/shelf_scale/readings.json").read_bytes().replace(b"\r\n", b"\n")
    check(sha256(archive).hexdigest() == READINGS, "Archived readings changed")
    report, panel = json.loads(payload), json.loads(archive)
    check(
        report["reader"] == panel["reader"] and report["prompt"] == panel["prompt"], "Reader or prompt"
    )
    prompt = sha256(panel["prompt"].encode()).hexdigest()
    cases = report["cases"]
    check(list(cases) == list(CASES), "Case order")
    media = root / "demo/shelf-scale"
    files = set()
    deltas = {}
    for key, (start, short, full, windows) in CASES.items():
        case = cases[key]
        hashes = panel["readings"][full]["pictures"]
        for offset, digest, image in zip(
            (0, 1100, 1600, 2000, 3900), hashes, case["pictures"], strict=True
        ):
            ms = start + offset
            name = f"snack-{ms:05d}.png"
            check(image == {"ms": ms, "file": name, "sha256": digest}, "Picture order or digest")
            path = media / name
            check(path.is_file() and sha256(path.read_bytes()).hexdigest() == digest, f"Changed {name}")
            files.add(name)
        for packet, field, wanted in (
            (short, "pair", [hashes[0], hashes[-1]]),
            (full, "sequence", hashes),
        ):
            answer = panel["readings"][packet]
            check(answer["prompt"] == prompt and answer["pictures"] == wanted, "Reading inputs")
            check(answer["answer"] == case[field], f"Changed {key} {field} answer")
        deltas[key] = recount(case["scale"], windows)
    check({p.name for p in media.glob("*.png")} == files, "Unexpected shelf pictures")
    check(cases["earlier"]["scale"]["grams"][1] == cases["visit"]["scale"]["grams"][0], "Shared window")
    # Pin all samples, provenance, attribution, clock caveat and the original source digests.
    check(sha256(payload).hexdigest() == REPORT, "Public scale record changed")
    return {"pictures": len(files), "readings": len(panel["readings"]), "plateGrams": deltas}


if __name__ == "__main__":
    print(json.dumps(verify()))
