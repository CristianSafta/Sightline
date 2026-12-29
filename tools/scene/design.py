"""Fixed camera, physical product layout and intended gaze schedule in metres/seconds."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".local" / "art"
DEMO = ROOT / "demo"
FPS = 24
# x runs from right to left on screen, with the aisle in +y.
CAMERA = (-1.32, 2.50, 1.96)
AIM = (0.232, 0.0, 1.375)
LENS_MM = 46.5
BAY = 1.440
TOP = 1.800
PITCH = 0.190
NAMES = {
    "A1": "Green apple",
    "A2": "Blood orange",
    "A3": "Raspberry",
    "B1": "Oat milk",
    "B2": "Almond milk",
    "B3": "Coconut milk",
}
# Each target is (zone, hold end, x, y, z). Head and eyes turn independently
# during the 500 ms separating consecutive holds. The wide turn takes 1 s.
TARGETS = [
    ("A3", 2.0, -0.545, 0.00, 1.690),
    ("A2", 5.0, -0.070, 0.00, 1.505),
    ("B2", 7.0, 0.045, 0.00, 1.145),
    ("B3", 9.0, -0.515, 0.00, 1.330),
    ("off", 11.0, 0.138, 0.555, 1.185),
    ("A2", 14.5, 0.035, 0.00, 1.695),
    ("A1", 16.0, 0.415, 0.00, 1.505),
    ("B1", 17.5, 0.495, 0.00, 1.175),
    ("B2", 20.0, 0.015, 0.00, 1.335),
]
DURATION = TARGETS[-1][1]


def transition(index):
    return 1.0 if index == 5 else 0.5


def intervals():
    labels = []
    start = 0.0
    for index, (zone, end, *_coords) in enumerate(TARGETS):
        if index:
            settle = start + transition(index)
            labels.append(
                dict(start_ms=round(start * 1000), end_ms=round(settle * 1000), zone="unknown")
            )
            start = settle
        labels.append(dict(start_ms=round(start * 1000), end_ms=round(end * 1000), zone=zone))
        start = end
    return labels


def source_col(col, rotated):
    """The alternate bay moves each group one position left with wraparound."""
    return (col + int(rotated)) % 3


def metadata(corners, head, rotated=False):
    names = {
        f"{row}{col + 1}": NAMES[f"{row}{source_col(col, rotated) + 1}"]
        for row in ("A", "B")
        for col in range(3)
    }
    return {
        "title": "Chilled drinks · Rotated stock" if rotated else "Chilled drinks",
        "duration_ms": round(DURATION * 1000),
        "layout": {"corners": corners, "head": head, "rows": 2, "cols": 3, "names": names},
        "labels": intervals(),
    }
