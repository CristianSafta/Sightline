"""Fixed frame map for the matched shelf visits. All indices start at zero."""

from math import exp, pi, sin

FPS = 24
PREFIX = 36
TAIL = 132
SLOTS = ("A", "B")
DRINKS = {"A": "Berry", "B": "Apple"}
SECTIONS = {"lookA": PREFIX, "lookB": PREFIX, "reachA": TAIL, "reachB": TAIL}
FOCUS = (0, 23)
CUTS = {"reach": 56, "grip": 35, "approach": 19}


def segment(name, frame):
    if name not in SECTIONS or not 0 <= frame < SECTIONS[name]:
        raise ValueError((name, frame))
    slot = name[-1]
    if name.startswith("look"):
        # A small counter-roll and nod leave the two pupil targets locked.
        weight = 1 - ease((frame - 23) / 12)
        blink = exp(-(((frame - 29) / 1.45) ** 2)) if 24 <= frame <= 34 else 0.0
        # Settle the nod briefly on an open-eye pose before easing back.
        drift = sin(pi * min(frame, 10, 23 - frame) / 23) ** 2 if frame < 23 else 0.0
        return dict(slot=slot, step=0, weight=weight, blink=blink, drift=drift)
    step = min(frame, TAIL - 1 - frame, CUTS["reach"])
    return dict(slot=slot, step=step, weight=ease(step / 10), blink=0.0, drift=0.0)


def ease(t):
    t = max(0.0, min(1.0, t))
    return t**3 * (10 - 15 * t + 6 * t**2)


def branch(name):
    if name == "idle":
        result = []
        # Neutral -> first drink -> neutral -> second drink -> neutral.
        for slot in SLOTS:
            result.extend(("look" + slot, f) for f in (*range(35, 2, -1), *range(3, 36)))
        return result
    path, slot = name[:-1], name[-1]
    if path not in CUTS or slot not in SLOTS:
        raise ValueError(name)
    return [("reach" + slot, min(i, TAIL - 1 - i, CUTS[path])) for i in range(TAIL)]


def file(name, index):
    if name not in SECTIONS or not 0 <= index < SECTIONS[name]:
        raise ValueError((name, index))
    return f"frames/{name}/{index:04d}.png"


def controls():
    return {s + k: [file(*item) for item in branch(s + k)] for s in CUTS for k in SLOTS} | {
        "idle": [file(*item) for item in branch("idle")]
    }
