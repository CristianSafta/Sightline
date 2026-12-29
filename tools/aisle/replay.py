"""Recreate anonymous reader packets from the small gallery, without fetching the source."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tools.aisle import cases, gallery, local, score
from tools.packs.cases import keep, need, sha

OUT = cases.OUT / "replay"


def restore(folder: Path, root: Path = cases.ROOT):
    score.verify(root)
    gallery.verify(root)
    order = json.loads((root / "docs/aisle-results.json").read_bytes())["order"]
    manifest = json.loads((root / "docs/aisle-media.json").read_bytes())
    tiles = folder / "tiles"
    gallery.validate(order, manifest, root / gallery.DIR, tiles=tiles)
    prompt = cases.cue(root)
    total = 0
    for r in order["requests"]:
        packet = folder / "images" / r["key"]
        keep(packet / "read.txt", prompt)
        for i, h in enumerate(r["pictures"], 1):
            payload = (tiles / (h + ".png")).read_bytes()
            need(sha(payload) == h, "Changed tile")
            keep(packet / f"{i}.png", payload)
            total += len(payload)
    return order["requests"], total


def compare(deck, folder):
    blob, times = local.evaluate(deck, folder)
    keep(folder / "predictions.json", blob)
    actual = json.loads(blob)
    baseline = json.loads((cases.ROOT / "docs/aisle-results.json").read_bytes())["local"]
    print("Exact score file", sha(blob) == score.PRED, "Elapsed ns", times)
    for name in local.METHODS:
        examples = [(baseline["scores"][r["key"]][name], actual["scores"][r["key"]][name]) for r in deck]
        delta = max(
            abs(a - b)
            for expected, got in examples
            for pair, other in zip(expected, got, strict=True)
            for a, b in zip(pair, other, strict=True)
        )
        decisions = sum(local.decision(a)[:2] != local.decision(b)[:2] for a, b in examples)
        print(name, "Max score difference", delta, "Changed choices or deferrals", decisions)
        need(decisions == 0 and delta <= 1e-5, "Different local predictions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--local", action="store_true", help="Also rerun the local CPU model")
    args = parser.parse_args()
    deck, size = restore(args.output)
    print("Restored", len(deck), "packets", size, "PNG bytes")
    if args.local:
        compare(deck, args.output)
