"""Counterbalanced timed cues shared by the offline operator and import validator.

Keep this module independent of application dependencies so the cue runner can
be generated with a standard Python installation.
"""

import random
from itertools import pairwise, permutations

SCHEMA = "sightline-cues/1"
SEED = 261225
COHORTS = {"practice": 1, "development": 6, "held-out": 30}
CONDITIONS = ("turn", "steady", "occlusion")
ZONES = ("A1", "A2", "A3", "B1", "B2", "B3")


def _sequence(rng, ring, lead, triple, condition, seen):
    # Everyone skips their leader's next neighbour. Opposite pairs can also
    # trade their visits to one another for an extra visit to their own leader.
    offsets = (0, 0, 2, 0 if triple else 3, 4, 5)
    targets = [ring[(lead + i) % 6] for i in offsets] + ["off", "off"]
    while True:
        rng.shuffle(targets)
        if (
            targets[0] != "off"
            and targets[:4].count("off") == 1
            and (condition != "occlusion" or targets[3] != "off")
            and all(a != b for a, b in pairwise(targets))
            and tuple(targets) not in seen
        ):
            seen.add(tuple(targets))
            return targets


def schedule(cohort: str, seed: int = SEED) -> dict[str, list[dict]]:
    """Return ordered clips by code. Balance each condition within each block of six."""
    if cohort not in COHORTS or type(seed) is not int or not 0 <= seed <= 2**31 - 1:
        raise ValueError("Choose a supported cohort and an integer seed from 0 to 2147483647.")
    rng = random.Random(f"{SCHEMA}/{cohort}/{seed}")
    prefix = "d" if cohort == "development" else "p"
    codes = (
        ["practice"]
        if cohort == "practice"
        else [f"{prefix}{n:02d}" for n in range(1, COHORTS[cohort] + 1)]
    )
    people = {}
    seen = set()
    for start in range(0, len(codes), 6):
        orders = list(permutations(CONDITIONS))
        if cohort != "practice":
            rng.shuffle(orders)
        ring = list(ZONES)
        rng.shuffle(ring)
        # Shifts give each person three distinct leaders. With only two possible
        # omitted offsets, no zone can be absent from all three of their clips.
        shifts = dict(zip(CONDITIONS, rng.sample(range(6), 3), strict=True))
        triples = {c: rng.sample(range(3), rng.choice((1, 2))) for c in CONDITIONS}
        for i, code in enumerate(codes[start : start + 6]):
            clips = []
            for condition in orders[i]:
                lead = (i + shifts[condition]) % 6
                targets = _sequence(rng, ring, lead, lead % 3 in triples[condition], condition, seen)
                clips.append({"condition": condition, "targets": targets})
            people[code] = clips
    return people
