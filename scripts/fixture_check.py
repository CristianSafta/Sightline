"""Recompute the HoloSelecta comparison table offline. Originals are optional."""

import argparse
import hashlib
import json
from pathlib import Path

from tools.fixtures.report import report, require

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "6633987c8f24ee0c8c0f767224264cf466525a7bcad91c63d887507ef909cc0c"
MEASUREMENTS = "aa5d91ef3eb2a74a38e7085945056e426526bd74ee5b79e27f056e8607bf98ef"


def sealed(path, digest):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(raw).hexdigest() == digest, "Changed fixture input " + path.name)
    return json.loads(raw)


def reconstruct(root: Path = ROOT, *, originals: Path | None = None):
    folder = root / "tools/fixtures"
    manifest = sealed(folder / "manifest.json", MANIFEST)
    measurements = sealed(folder / "measurements.json", MEASUREMENTS)
    if originals is not None:
        from tools.fixtures.reproduce import reproduce

        rebuilt = reproduce(originals, manifest)
        require(
            rebuilt == measurements,
            "Recomputed fixture measurements differ. Check the documented OpenCV and NumPy builds.",
        )
        measurements = rebuilt
    return report(manifest, measurements)


def verify(root: Path = ROOT, *, originals: Path | None = None):
    def unique_fields(fields):
        obj = dict(fields)
        require(len(obj) == len(fields), "Duplicate fixture field")
        return obj

    result = reconstruct(root, originals=originals)
    actual = json.loads((root / "docs/fixtures.json").read_bytes(), object_pairs_hook=unique_fields)
    require(
        json.dumps(actual, sort_keys=True, allow_nan=False)
        == json.dumps(result, sort_keys=True, allow_nan=False),
        "Changed fixture report",
    )
    return dict(
        views=len(result["views"]),
        boxes=result["annotation_summary"]["boxes"],
        comparisons=len(result["comparisons"]),
        by_sticker=result["by_sticker"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--originals", type=Path, metavar="FOLDER", help="Also remeasure the 12 original JPG/XML pairs"
    )
    parser.add_argument(
        "--emit",
        action="store_true",
        help="Print the reconstructed report without reading the published copy",
    )
    args = parser.parse_args()
    run = reconstruct if args.emit else verify
    try:
        print(json.dumps(run(originals=args.originals), indent=2, allow_nan=False))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
