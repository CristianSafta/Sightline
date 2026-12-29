"""Fixed synthetic inspection cases. A blocked view has no observed occupancy."""

from pathlib import Path

HERE = Path(__file__).resolve().parent
SCENE = HERE.parent
ROOT = SCENE.parents[1]
WORK = ROOT / ".local" / "v13" / "revisit"
ASSETS = ROOT / ".local" / "art-subtle"
SIZE = (720, 540)
SAMPLES = 16
QUALITY = 82
CAMERAS = {
    "front": {"eye_m": [0.21, 1.12, 1.51], "aim_m": [0.39, -0.03, 1.408], "lens_mm": 60},
    "side": {"eye_m": [-0.22, 1.10, 1.66], "aim_m": [0.39, -0.03, 1.408], "lens_mm": 65},
}
CASES = {
    "front-b": ("front", "B"),
    "front-a": ("front", "A"),
    "side-a": ("side", "A"),
    "side-b": ("side", "B"),
    "blocked": ("front", None),
}


def expected(slot):
    if slot is None:
        return {"A": "unknown", "B": "unknown"}
    return {s: "berry" if s == slot else "empty" for s in "AB"}
