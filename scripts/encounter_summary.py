"""Summarize private development checks without packaging the real video or images."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from sightline.encounters.models import Reading

SOURCES = (
    ("f01", "Bookshelf", "Library-shelf"),
    ("f02", "Snack display", "AiFi-shelf-visit"),
    ("f03", "Folded clothing", "Side-view-shelf-visit"),
    ("f04", "Aisle pointing", "Retail-Gaze-aisle"),
)


def summarize(root: Path, cache: Path):
    rows = []
    for case, label, stem in SOURCES:
        directory = root / case
        receipt = json.loads((directory / "receipts.json").read_bytes())
        digest = hashlib.sha256((directory / "visit.mp4").read_bytes()).hexdigest()
        local_manifest = json.loads((cache / "summary.json").read_bytes())
        source = next(item for item in local_manifest if item["id"] == stem)
        if not digest == receipt["movie_sha256"] == source["digest"]:
            raise ValueError("Both methods must use the same normalized movie.")
        duration = receipt["duration_ms"]
        astra = Reading.model_validate_json((directory / "astra.json").read_bytes()).checked(
            duration, "astra"
        )
        local = Reading.model_validate_json((cache / (stem + ".reading.json")).read_bytes()).checked(
            duration, "local"
        )
        row = {"scene": label, "duration_ms": duration}
        for name, reading in (("local", local), ("astra", astra)):
            counts = Counter(s.state for s in reading.gaze)
            row[name] = {k: counts[k] for k in ("target", "unclear", "away")}
        row["events"] = [{"kind": e.kind, "ms": e.ms} for e in astra.events or []]
        rows.append(row)
    return {"source": "codex", "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(
        json.dumps(summarize(args.root, args.cache), indent=2) + "\n", encoding="utf-8"
    )
