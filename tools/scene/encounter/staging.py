"""Choreography on the transfer rig, measured at 24 frames per second.

Only the inspection, carry and small gaze transitions require new poses.
All other poses have exact, measured equivalents in the customer scene.
"""

from math import exp

FPS = 24
SIZE = (1280, 720)
N_FRAMES = 288
DURATION_MS = N_FRAMES * 1000 // FPS
FORK = 231  # Both versions share the same grip up through frame 230.
# The uploader retains frames 0, 2, …, 286 at 12 Hz, then samples 12 of them.
PICKS = tuple(2 * round(i * (N_FRAMES // 2 - 1) / 11) for i in range(12))
FILMS = {
    "carry": ("two-drinks.mp4", "script.json"),
    "release": ("two-drinks-control.mp4", "script-secondary.json"),
}

# Each key is frame, can base XYZ (metres), hand yaw, elbow pole and
# a small counter-roll. The original fully withdrawn poses are the joins.
INSPECT = (
    (91, 0.400, 0.094, 1.4385, -1, 48, 0),
    (106, 0.388, 0.160, 1.340, -12.5, 51, 0.58),
    (126, 0.378, 0.144, 1.322, 20, 40, -0.45),
    (139, 0.400, 0.094, 1.4385, -1, 48, 0),
)
CARRY = (
    (252, 0.400, 0.094, 1.2485, 6, 55, 0),
    (271, 0.386, 0.170, 1.225, 5, 48, 0.4),
    (287, 0.397, 0.216, 1.165, 17, 40, -0.4),
)


def move(keys, frame):
    for a, b in zip(keys, keys[1:], strict=False):
        if a[0] <= frame <= b[0]:
            t = (frame - a[0]) / (b[0] - a[0])
            # Quintic ease keeps position, velocity and acceleration continuous.
            w = t**3 * (10 - 15 * t + 6 * t**2)
            return tuple(x + (y - x) * w for x, y in zip(a[1:], b[1:], strict=True))
    raise ValueError(frame)


def command(film, frame):
    if film not in FILMS or not 0 <= frame < N_FRAMES:
        raise ValueError((film, frame))
    if frame < 24:
        return "lookA", frame
    if frame <= 36:
        return "lookA", 23
    if frame <= 91:
        return "reachA", frame - 36
    if frame <= 139:
        return "reachA", 56
    if frame < 195:
        return "reachA", 195 - frame
    step = frame - 195
    if film == "release":
        return "reachB", min(35, step, N_FRAMES - 1 - frame)
    return "reachB", min(56, step)


def new_pose(film, frame):
    # Keep the opening fixation through the first reach. Place blinks
    # before that reach and between the two products, away from sample ticks.
    return (
        29 <= frame <= 35
        or 37 <= frame <= 45
        or 92 <= frame <= 138
        or 192 <= frame <= 198
        or (film == "carry" and frame > 252)
    )


def blink(frame):
    for centre in (32, 195):
        if abs(frame - centre) <= 3:
            return exp(-(((frame - centre) / 1.4) ** 2))
    return 0.0


def key(film, frame):
    section, step = command(film, frame)
    if new_pose(film, frame):
        return f"extra/{frame:04d}.png"
    return f"frames/{section}/{step:04d}.png"


def extras():
    return tuple(i for i in range(N_FRAMES) if new_pose("carry", i))
