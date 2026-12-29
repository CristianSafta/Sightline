"""Check which observations can distinguish the four matched visits."""

from collections import Counter
from hashlib import sha256
from math import acos, degrees, dist, sqrt

import projection
from timing import FOCUS, PREFIX, SECTIONS, SLOTS, TAIL, controls, file
from verify_customer import need


def angle(a, b):
    x, y = (
        [u - v for u, v in zip(p["target_m"], p["eyes"]["REye"]["origin_m"], strict=True)]
        for p in (a, b)
    )
    dot = sum(u * v for u, v in zip(x, y, strict=True))
    n = sqrt(sum(u * u for u in x) * sum(v * v for v in y))
    return degrees(acos(min(1.0, max(-1.0, dot / n))))


def video_digests(manifest):
    """The hash of each raw image is the same across all four joins that share it."""
    registry = manifest["files"]
    paths = controls()
    films = {}
    for x in SLOTS:
        for y in SLOTS:
            opening = [file("look" + x, k) for k in range(PREFIX)]
            films[x + y] = [registry[key]["sha256"] for key in opening + paths["reach" + y]]
    n = PREFIX + TAIL
    need(all(len(value) == n for value in films.values()), "Missing frames")
    need(
        all(
            films[x + "A"][:PREFIX] == films[x + "B"][:PREFIX]
            and films["A" + x][PREFIX:] == films["B" + x][PREFIX:]
            for x in SLOTS
        ),
        "Segment pairing",
    )
    for t in range(n):
        same = Counter(films[k][t] for k in ("AA", "BB"))
        crossed = Counter(films[k][t] for k in ("AB", "BA"))
        need(same == crossed, "Unequal per-time source frames")
    need(
        len({v[PREFIX - 1] for v in films.values()} | {v[PREFIX] for v in films.values()}) == 1,
        "Join changed",
    )
    need(len({v[-1] for v in films.values()}) == 1, "End changed")
    need(
        films["AA"][12] != films["BB"][12] and films["AA"][100] != films["BB"][100],
        "Missing intervention",
    )
    return {
        variant: sha256(b"".join(bytes.fromhex(h) for h in values)).hexdigest()
        for variant, values in films.items()
    }


def positions(data):
    rows = data["frames"]

    def boxes(slot, frame):
        row = rows[file("reach" + slot, frame - PREFIX)]
        return row["hand_box_px"], row["drinks"][slot]["projection"]["body_box_px"]

    a, b = ([rows[file("look" + k, i)] for i in range(PREFIX)] for k in SLOTS)
    angle_samples = [angle(a[i], b[i]) for i in range(FOCUS[0], FOCUS[1] + 1)]
    minimum_gap = {}
    seated = {}
    withdrawn = {}
    for k in SLOTS:
        rs = [rows[file("reach" + k, i)]["drinks"][k] for i in range(20)]
        minimum_gap[k] = min(min(r["surface_gaps_mm"].values()) for r in rs)
        need(minimum_gap[k] > 0.05, "Ambiguous hand gap")
        seated[k] = rs[0]["projection"]["body_box_px"]
        withdrawn[k] = rows[file("reach" + k, 56)]["drinks"][k]["projection"]["body_box_px"]
    needs = controls()
    all_keys = {file(k, i) for k, n in SECTIONS.items() for i in range(n)}
    need(all(set(path) <= all_keys for path in needs.values()), "Absent branch")
    for k in SLOTS:
        for control, limit in (("grip", 35), ("approach", 19)):
            path = needs[control + k]
            full = needs["reach" + k]
            need(
                full[: limit + 1] == path[: limit + 1] and full[-1 - limit :] == path[-1 - limit :],
                "Unmatched route",
            )
    return dict(
        projected_hand_overlap=projection.samples(boxes),
        eye_ray_separation_degrees=[min(angle_samples), max(angle_samples)],
        hand_gap_mm_through_approach=minimum_gap,
        seated_box_px=seated,
        extended_box_px=withdrawn,
        initial_wrist_max_distance_m=max(
            dist(x["arm"]["wrist_m"], y["arm"]["wrist_m"]) for x, y in zip(a, b, strict=True)
        ),
    )
