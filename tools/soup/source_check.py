"""Optionally compare the offline record against re-extracted original YCBMultiTrack images."""

from __future__ import annotations

import argparse
import json

from tools.soup.cases import cases, sha
from tools.soup.gallery import verify as gallery
from tools.soup.score import SUBSETS, inputs, read_mask, references, verify
from tools.soup.source import CACHE, ROOT, need


def check_sources(*, local=False):
    verify()
    gallery()
    report = json.loads((ROOT / "docs/recovery-results.json").read_bytes())
    checked = 0
    for subset in SUBSETS:
        current = {pair: (key, sha(query)) for pair, key, _, query in inputs(subset)}
        estimates = None
        if local:
            estimates = json.loads((CACHE / subset / "trial/local.json").read_bytes())
            need(set(estimates) == {a for a, _ in current.values()}, "Local cases differ")
        for pair, ref, row in zip(
            cases(subset), references(subset), report[subset]["cases"], strict=True
        ):
            need(pair == (row["scene"], row["frame"]), "Different sequence or frame")
            need(current[pair] == (row["key"], row["query"]), "Source image differs")
            frozen = row["reference"]
            if ref is None:
                need(frozen is None, "Unexpected reference")
            else:
                for field in ["visible", "in_image", "png"]:
                    need(frozen[field] == ref[field], "Mask or visibility flag changed")
                need(
                    (read_mask(ref["mask"]) == read_mask(frozen["mask"])).all(),
                    "Different target pixels",
                )
            if estimates is not None:
                pred = estimates[row["key"]]
                need(pred["query"] == row["query"], "Local image mismatch")
                for k in ("color", "dino"):
                    need(pred[k]["point"] == row[k]["point"], f"Point changed for {pair} {k}")
                    # Tensor kernels may produce small changes in the final decimals.
                    need(
                        abs(pred[k]["score"] - row[k]["score"]) <= 1e-5, f"Score changed for {pair} {k}"
                    )
            checked += 1
    return checked


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="Compare the two local readers too")
    print("Matched original inputs:", check_sources(local=parser.parse_args().local))
