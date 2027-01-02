"""Refrigerated display, individual beverage meshes and wire cart, all in metres."""

from functools import lru_cache
from math import cos, sin, tau

import numpy as np

from .director import BASKET, FLAVORS, HEIGHT

PRINTS = (
    [f"fruit{i}_{t}" for i in range(3) for t in range(2)]
    + [f"{key}{i}" for key in ("margin", "carton", "side") for i in range(3)]
    + [f"tag{i}" for i in range(6)]
)
WHITE = "ffffff"
METAL = "a6b4ba"
JUICE = ["80a743", "ed8320", "9c1239"]
LID = ["427434", "ba4817", "971134"]


@lru_cache(None)
def rgb(hex_code):
    return tuple(c / 255.0 for c in bytes.fromhex(hex_code))


class Geometry:
    def __init__(self, mirror):
        self.mirror = mirror
        self.parts = []

    def block(self, where, size, paint, print_name=None, side=None, shine=0.12):
        x, y, z = where
        w, d, h = [v / 2 for v in size]
        bottom = z - h
        top = z + h
        points = [
            (x + u * w, y + v * d, height)
            for height in (bottom, top)
            for u, v in ((1, 1), (-1, 1), (-1, -1), (1, -1))
        ]
        uv = [(1, 0), (0, 0), (0, 1), (1, 1)] if self.mirror else [(0, 0), (1, 0), (1, 1), (0, 1)]
        for j, normal in enumerate(
            ((0, 1, 0), (-1, 0, 0), (0, -1, 0), (1, 0, 0), (0, 0, 1), (0, 0, -1))
        ):
            label = print_name if j in (0, 2) else side if j < 4 else None
            color = rgb(WHITE if label else paint)
            tex = PRINTS.index(label) if label else -1
            abcd = (
                [j, (j + 1) % 4, (j + 1) % 4 + 4, j + 4]
                if j < 4
                else ([4, 5, 6, 7] if j == 4 else [3, 2, 1, 0])
            )
            quad = [(*points[idx], *normal, *uv[i], tex, *color, shine) for i, idx in enumerate(abcd)]
            self.parts.extend(quad[t] for t in (0, 1, 2, 0, 2, 3))

    def lathe(self, at, rings, spin=0, segments=16):
        x, y, z = at
        edges = [
            (cos(tau * i / segments + spin), sin(tau * i / segments + spin)) for i in range(segments + 1)
        ]
        for (h0, r0, *_), (h1, r1, color, label, shine) in zip(rings, rings[1:], strict=False):
            quad = []
            for i, (a, b) in enumerate(edges):
                u = i / segments
                if self.mirror:
                    u = 0.455 - u
                normal = (a * (h1 - h0), b * (h1 - h0), r0 - r1)
                tex = PRINTS.index(label) if label else -1
                pair = [
                    (x + r * a, y + r * b, z + h, *normal, u, v, tex, *rgb(color), shine)
                    for h, r, v in ((h0, r0, 0), (h1, r1, 1))
                ]
                if i:
                    self.parts.extend((quad[0], pair[0], pair[1], quad[0], pair[1], quad[1]))
                quad = pair

    def drink(self, at, index, bottle, spin=0, other=False, hero=False):
        paint = JUICE[index] if bottle else METAL
        wrap = f"margin{index}" if other else f"fruit{index}_{int(not bottle)}"
        rings = [
            (0, 0.0001),
            (0, 0.026, paint, None, 0.5),
            (0.005, 0.0305, paint, None, 0.65),
            (0.113 if bottle else 0.137, 0.0305, WHITE, wrap, 0.25),
        ]
        if bottle:
            rings += [
                (0.122, 0.028, paint, None, 0.75),
                (0.137, 0.016, paint, None, 0.6),
                (0.144, 0.016, paint, None, 0.5),
                (0.145, 0.018, WHITE, None, 0.25),
                (0.16, 0.018, WHITE, None, 0.24),
                (0.163, 0.016, WHITE, None, 0.3),
                (0.163, 0.0001, LID[index], None, 0.3),
            ]
        else:
            rings += [
                (0.144, 0.026, paint, None, 1.0),
                (0.147, 0.028, paint, None, 1.0),
                (0.149, 0.028, "ced5dc", None, 0.8),
                (0.149, 0.025, "e7eaeb", None, 0.9),
                (0.146, 0.024, "79898e", None, 0.5),
                (0.146, 0.0001, "c0cbce", None, 0.7),
            ]
        self.lathe(at, rings, 0.25 + spin, 32 if hero else 12)
        if hero and not bottle:
            self.block((at[0], at[1], at[2] + 0.147), (0.012, 0.024, 0.001), "737e83", shine=0.75)
            self.block((at[0], at[1] + 0.004, at[2] + 0.148), (0.008, 0.008, 0.001), "dbe1df", shine=0.8)

    def data(self):
        return np.asarray(self.parts, dtype="f")


def unit_mesh(v, row):
    obj = Geometry(v.mirror)
    p = v.products[row]
    obj.drink((0, 0, 0), FLAVORS.index(p["id"]), p["package"] == "bottle", hero=True)
    return obj.data()


def cart(g):
    x, y, z = BASKET
    paint = "148787"
    g.block((x, y, z - 0.008), (0.367, 0.287, 0.016), paint)
    for sign in (-1, 1):
        for h in (0.015, 0.089, 0.109):
            g.block((x + sign * 0.183, y, z + h), (0.009, 0.29, 0.014), paint)
            g.block((x, y + sign * 0.142, z + h), (0.37, 0.009, 0.014), paint)
        for i in range(-7, 8):
            g.block((x + i * 0.025, y + sign * 0.142, z + 0.056), (0.009, 0.008, 0.10), paint)
        for i in range(-5, 6):
            g.block((x + sign * 0.183, y + i * 0.027, z + 0.056), (0.008, 0.009, 0.10), paint)
        for j in (-1, 1):
            g.block((x + sign * 0.174, y + j * 0.13, z - 0.19), (0.016, 0.016, 0.38), METAL)
        g.block((x, y + sign * 0.13, z - 0.032), (0.37, 0.014, 0.014), METAL)
        g.block((x + sign * 0.176, y, z - 0.032), (0.014, 0.29, 0.014), METAL)


def store(v):
    g = Geometry(v.mirror)
    trim, base, back = [
        ("225b57", "c2d1ca", "788e89"),
        ("455876", "c2c4cf", "939fae"),
        ("633e2b", "dbcab5", "a8927d"),
    ][v.decor]
    g.block((1.05, -0.285, 1.4), (5.6, 0.04, 2.8), back)
    g.block((2.1, -0.24, 1.3), (1.36, 0.04, 2.6), trim)
    # Far wall seen down the aisle on the more oblique cameras.
    g.block((3.7, 0.8, 1.8), (0.02, 4.0, 3.6), "b6b7ad")
    for z in (0.25, 1.0, 1.8, 2.12):
        g.block((3.67, 0.8, z), (0.03, 4.0, 0.14), base)
    for n in range(-3, 5):
        z = HEIGHT[1] + n * 0.212
        g.block((1.0, -0.111, z - 0.009), (5.35, 0.282, 0.018), base)
        g.block((1.0, 0.031, z - 0.014), (5.35, 0.008, 0.027), trim)
        g.block((1.0, 0.035, z - 0.003), (5.35, 0.004, 0.003), "ebf0eb", shine=0.6)
        g.block((1.0, 0.014, z - 0.025), (5.35, 0.014, 0.005), "fffde7", shine=-1.0)
        for col in range(-10, 36):
            x = 0.40 + col * 0.080
            if n in (0, 1) and abs(col) < 2:
                continue
            j = (col // 4 + n + v.decor) % 3
            if col > 11 or (n + v.decor) % 3 == 1 or (col < 0 and n in (0, 1)):
                g.block(
                    (x, -0.055, z + 0.077),
                    (0.073, 0.071, 0.154),
                    ("c0d7d9", "ffd491", "84c8bf")[j],
                    f"carton{j}",
                    f"side{j}",
                )
                g.lathe(
                    (x, -0.055, z),
                    [
                        (0.154, 0.017),
                        (0.171, 0.017, "f5f3e6", None, 0.35),
                        (0.171, 0.0001, "ffffff", None, 0.35),
                    ],
                    segments=6,
                )
            else:
                g.drink((x, -0.056, z), j, (n + v.decor) % 2 == 1, spin=(col % 3) * 0.26, other=True)
            if col % 4 == 2:
                g.block((x, 0.038, z - 0.014), (0.083, 0.004, 0.026), WHITE, f"tag{j + 3}")
        if n in (0, 1):
            g.block((0.4, -0.176, z + 0.089), (0.244, 0.007, 0.178), back)
            for x in (0.28, 0.52):
                g.block((x, -0.082, z + 0.075), (0.004, 0.168, 0.15), base)
            if v.crowded:
                prod = v.products[1 - n]
                g.drink((0.4, -0.134, z), FLAVORS.index(prod["id"]), prod["package"] == "bottle", 0.35)
    for x in (-0.63, 1.36, 2.64):
        g.block((x, 0.019, 1.25), (0.035, 0.067, 2.5), trim)
        g.block((x - 0.012, 0.057, 1.25), (0.008, 0.009, 2.5), "fff9d8", shine=-1.0)
    if v.oblique:
        # A cooler door mullion in the foreground near the hand path.
        x = 0.4 - 0.224 * np.tan(np.radians(v.yaw))
        g.block((x, 0.145, 1.25), (0.034, 0.033, 2.5), "405051", shine=0.4)
        g.block((x - 0.017, 0.154, 1.25), (0.004, 0.012, 2.5), "dce6df", shine=0.6)
    if v.basket:
        cart(g)
    return g.data()
