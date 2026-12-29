"""Locked factors for the eye, head and reaching-hand stills."""

from hashlib import sha256
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "tools/scene/customer/rig.py").is_file())
SCENE = ROOT / "tools/scene"
CONTROLS = SCENE / "customer"
SCHEMA = "sightline-glance/1"
SAMPLES = 8
NEAR = 61
HANDS = {"N": 0, "A": NEAR - 36, "B": NEAR - 36}
EYES = ("A", "B")
BIASES = {"up": -1, "mid": 0, "down": 1}
WEIGHT = 0.17
LID = 0.52
WIDE = 0.57
YAW_DEG = -2.0
PITCH_DEG = 0.55
VIEWS = {
    "aisle": ((-1.36, 1.77, 1.83), (0.52, 0.07, 1.410), 62.5),
    "side": ((-1.11, 0.80, 1.55), (0.525, 0.085, 1.40), 47.0),
}
POSES = tuple(product(BIASES, HANDS, EYES))
BLOCKS = tuple(product(VIEWS, BIASES, HANDS))
CASES = tuple((*p, k) for p in BLOCKS for k in EYES)
PREVIEW = tuple((v, "mid", "B", k) for v in VIEWS for k in EYES)


def key(parts):
    return "-".join(parts)


def digest(path):
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def source_hashes():
    import json

    # Production source paths are canonical even when working in a scratch checkout.
    published = json.loads((CONTROLS / "audit.json").read_bytes())["spec"]["source"]
    if any(digest(SCENE / path) != h for path, h in published.items()):
        raise ValueError("The shared camera, hand or fixture sources have changed.")
    return {
        **published,
        "customer/audit.py": digest(CONTROLS / "audit.py"),
        "glance/glance_plan.py": digest(HERE / "glance_plan.py"),
        "glance/worker.py": digest(HERE / "worker.py"),
    }
