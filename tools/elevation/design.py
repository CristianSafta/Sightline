"""Prespecified coded pairs, display positions and chronological controls."""

import random
from itertools import product

PEOPLE = tuple(i for i in range(1, 56) if i not in {10, 17, 20, 21, 28})
POSES = ("left", "middle", "right")
OPPOSITE = {"A": "B", "B": "A", "U": "U"}
MODES = ("visible", "eyes", "lower")
AUDITS = ("swapped", "same")
TASK_COUNT = 550
ASSIGNMENT_SEED = 650209
ORDER_SEED = 670529


def design():
    """50 coded groups. Three answers per person split 2:1. H5 and later use A/B."""
    rng = random.Random(ASSIGNMENT_SEED)
    people = list(PEOPLE)
    rng.shuffle(people)
    row_options = [x for x in product("AB", repeat=3) if len(set(x)) == 2]
    for _ in range(10000):
        sides = [rng.choice(row_options) for _ in range(25)]
        sides += [tuple(OPPOSITE[s] for s in row) for row in sides]
        counts = [sum(row[j] == "A" for row in sides[j::3]) for j in range(3)]
        if sum(counts) == 25 and sorted(counts) == [8, 8, 9] and counts[-1] == 8:
            break
    else:
        raise RuntimeError("No balanced assignment")
    markers = ["h2", "h5"] * 25
    later = ["A", "B"] * 25
    rng.shuffle(markers)
    rng.shuffle(later)
    cases = {}
    for i, person in enumerate(people):
        for j, pose in enumerate(POSES):
            row = dict(group=f"{i + 1:02}", pose=pose, answer=sides[i][j])
            if j == i % 3:
                row["control"] = dict(marker=markers[i], later=later[i])
            cases[person, pose] = row
    return cases


def sequence(records):
    if len(records) != TASK_COUNT:
        raise ValueError("Missing or duplicate comparison")
    order = sorted(records)
    random.Random(ORDER_SEED).shuffle(order)
    return order
