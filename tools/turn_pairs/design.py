"""Fixed Gaze4HRI cross-pose display order. This module needs only standard Python."""

import random
from collections import Counter
from itertools import product

GROUPS = tuple(f"{n:02}" for n in range(1, 51))
POSES = {"m": "middle", "l": "left", "r": "right"}
# Chronological order. Marker 5 is closer to the camera subject and steeper.
PAIRS = ("ml", "mr", "lr")
EDGES = ("22", "25", "52", "55")
CHANGED = ("25", "52")
SAME = ("22", "55")
MODES = ("visible", "eyes", "lower", "quarter", "eighth")
FORWARD = {"ml": "m", "mr": "r", "lr": "l"}
SEED = 761203
ORDER_SEED = 380533
TRIALS = 984
# (chronological head instructions, H5 later group, H5 earlier group).
# The matching uses only geometry and acquisition times. See match.py.
MATCHED = (
    ("lr", "15", "32"),
    ("lr", "43", "21"),
    ("lr", "44", "06"),
    ("lr", "45", "18"),
    ("ml", "03", "28"),
    ("ml", "29", "17"),
    ("ml", "34", "47"),
    ("ml", "38", "14"),
    ("ml", "42", "46"),
    ("mr", "09", "20"),
    ("mr", "23", "50"),
    ("mr", "25", "40"),
    ("mr", "26", "05"),
    ("mr", "33", "07"),
    ("mr", "36", "48"),
    ("mr", "49", "13"),
)
FLIP = {"A": "B", "B": "A", "U": "U", "X": "X"}


def allocation():
    bank = random.Random(SEED)
    paired = sorted(tuple(sorted((a, b))) for _, a, b in MATCHED)
    unpaired = sorted(set(GROUPS) - {g for pair in paired for g in pair})
    bank.shuffle(paired)
    bank.shuffle(unpaired)
    forward = {g for pair in paired[:8] for g in pair} | set(unpaired[:9])
    audit = {}
    bank = random.Random(SEED + 1)
    for sign in (False, True):
        roster = [g for g in GROUPS if (g in forward) == sign]
        bank.shuffle(roster)
        for i, g in enumerate(roster[:12]):
            audit[g] = PAIRS[i % 3]
    return forward, audit


def plan():
    forward, audit = allocation()
    if (
        len(forward) != 25
        or len(audit) != 24
        or any((a in forward) != (b in forward) for _, a, b in MATCHED)
    ):
        raise ValueError("Unbalanced assignment")
    for group, poses in product(GROUPS, PAIRS):
        a_on_left = (FORWARD[poses] == poses[0]) == (group in forward)
        yield group, poses, a_on_left, audit.get(group) == poses


def side(letter, earlier_left):
    """Map screen side to chronological side, or reverse. A means first in either system."""
    if type(earlier_left) is not bool or letter not in FLIP:
        raise ValueError("Unexpected direction")
    return letter if earlier_left else FLIP[letter]


def sequence(records):
    if len(set(records)) != TRIALS or len(records) != TRIALS:
        raise ValueError("Missing or repeated input")
    result = sorted(records)
    random.Random(ORDER_SEED).shuffle(result)
    return result


def balance():
    pictures = Counter()
    placement = Counter()
    audits = Counter()
    total = 0
    for group, poses, earlier_left, extra in plan():
        for markers in EDGES:
            for i, code in enumerate("AB"):
                pictures[group, poses[i], markers[i], side(code, earlier_left)] += 1
            placement[poses, markers, earlier_left] += 1
            if extra:
                audits[poses, markers, earlier_left] += 1
            total += len(MODES) if extra else 1
    for count, n, frequency in ((pictures, 600, 2), (placement, 24, 25), (audits, 24, 4)):
        if len(count) != n or set(count.values()) != {frequency}:
            raise ValueError("Unbalanced photo appearances")
    if total != TRIALS:
        raise ValueError("Unexpected sample size")
    return total
