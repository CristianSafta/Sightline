"""Replay post hoc pixel and sampling checks from the public held-out results alone."""

from __future__ import annotations

import base64
import hashlib
import json
import math
import zlib
from itertools import combinations
from pathlib import Path
from statistics import median

import numpy as np

RESULTS = Path(__file__).resolve().parents[2] / "docs/recovery-results.json"
SHA256 = "f8174688aa12fb293527bfa08a5e396cb44633f20d9dd93fa3adee9670c6bde6"
HEIGHT, WIDTH = 480, 640
RADIUS = 5


def decode_mask(text: str) -> np.ndarray:
    """The report stores rows of pixels packed most significant bit first."""
    size = HEIGHT * WIDTH // 8
    reader = zlib.decompressobj()
    raw = reader.decompress(base64.b64decode(text, validate=True), size + 1)
    if len(raw) != size or not reader.eof or reader.unused_data:
        raise ValueError("Expected one packed 640 by 480 mask")
    return np.unpackbits(np.frombuffer(raw, dtype=np.uint8)).reshape(HEIGHT, WIDTH).astype(bool)


def read_point(text: str) -> tuple[int, int] | None:
    # Use the original reply. Neither the recorded point nor its grade enters this replay.
    fields = json.loads(text, object_pairs_hook=tuple)
    if not isinstance(fields, tuple) or len(fields) != 2 or {name for name, _ in fields} != {"x", "y"}:
        raise ValueError("Expected x and y")
    values = dict(fields)
    x, y = values["x"], values["y"]
    if x is None and y is None:
        return None
    if type(x) is not int or type(y) is not int or not (0 <= x < WIDTH and 0 <= y < HEIGHT):
        raise ValueError("Expected one in-frame integer point or two nulls")
    return x, y


def margin_squared(mask: np.ndarray, x: int, y: int) -> int:
    """Exact squared Euclidean distance to a non-target pixel, including beyond the frame."""
    height, width = mask.shape
    yy, xx = np.ogrid[-1 : height + 1, -1 : width + 1]
    distances = (xx - x) ** 2 + (yy - y) ** 2
    return int(distances[~np.pad(mask, 1)].min())


def shift_hits(mask: np.ndarray, x: int, y: int, radius: int = RADIUS) -> int:
    """Count every integer offset in the closed square. Off-image shifts are misses."""
    side = 2 * radius + 1
    return int(np.count_nonzero(np.pad(mask, radius)[y : y + side, x : x + side]))


def overlap_groups(masks: list[np.ndarray]) -> tuple[list[tuple[int, int]], list[list[int]]]:
    """Compare all pairs. Group each mask with the first retained match in input order."""
    sizes = [np.count_nonzero(mask) for mask in masks]
    if not all(sizes):
        raise ValueError("Visible masks must be nonempty")
    pairs = []
    for i, j in combinations(range(len(masks)), 2):
        shared = np.count_nonzero(masks[i] & masks[j])
        union = sizes[i] + sizes[j] - shared
        if 10 * shared >= 9 * union:
            pairs.append((i, j))
    matches = set(pairs)
    groups = []
    for j in range(len(masks)):
        for group in groups:
            if (group[0], j) in matches:
                group.append(j)
                break
        else:
            groups.append([j])
    return pairs, groups


def audit(rows: list[dict]) -> dict:
    """Keep the exclusions, distractors and development data out of the geometry checks."""
    recordings = {}
    masks, locations, hits, margins = [], [], [], []
    shifts = (2 * RADIUS + 1) ** 2
    shifted_hits = stable = 0
    for row in sorted(rows, key=lambda r: (r["scene"], r["frame"])):
        scene, frame = row["scene"], row["frame"]
        counts = recordings.setdefault(
            scene, dict(visible=0, hits=0, excluded=0, distractors=0, withheld=0, representatives=0)
        )
        point = read_point(row["raw"])
        ref = row["reference"]
        if ref is None:
            counts["distractors"] += 1
            counts["withheld"] += int(point is None)
            continue
        if not (ref["in_image"] and ref["visible"]):
            counts["excluded"] += 1
            continue
        mask = decode_mask(ref["mask"])
        masks.append(mask)
        locations.append((scene, frame))
        counts["visible"] += 1
        hit = point is not None and bool(mask[point[1], point[0]])
        hits.append(hit)
        counts["hits"] += int(hit)
        if point is not None:
            successes = shift_hits(mask, *point)
            shifted_hits += successes
            stable += int(successes == shifts)
            if hit:
                margins.append(margin_squared(mask, *point))

    if not margins:
        raise ValueError("No visible hits to measure")
    pairs, groups = overlap_groups(masks)
    for group in groups:
        recordings[locations[group[0]][0]]["representatives"] += 1
    return {
        "analysis": "Exploratory, post hoc. Held-out recordings only.",
        "visible": len(masks),
        "hits": sum(hits),
        "excluded": sum(r["excluded"] for r in recordings.values()),
        "distractors": sum(r["distractors"] for r in recordings.values()),
        "withheld_on_distractors": sum(r["withheld"] for r in recordings.values()),
        "radius": RADIUS,
        "offsets_per_view": shifts,
        "hits_across_offsets": shifted_hits,
        "hits_at_every_offset": stable,
        "minimum_squared_px": min(margins),
        "minimum_px": math.sqrt(min(margins)),
        "median_px": median(map(math.sqrt, margins)),
        "best_fixed_pixel_hits": int(np.sum(masks, axis=0).max()),
        "pairs_iou_at_least_0_90": len(pairs),
        "cross_recording_pairs": sum(locations[i][0] != locations[j][0] for i, j in pairs),
        "views_in_pairs": len({i for pair in pairs for i in pair}),
        "representatives": len(groups),
        "representative_hits": sum(hits[g[0]] for g in groups),
        "repeated_groups": [[locations[i] for i in g] for g in groups if len(g) > 1],
        "by_recording": recordings,
    }


def verify(path: Path = RESULTS) -> dict:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("Public recovery report changed")
    return audit(json.loads(data)["held"]["cases"])


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
