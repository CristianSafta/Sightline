"""Retarget the calibrated grip and solve both arm links and the two eye rays in world space."""

from math import atan2, cos, hypot, pi, radians, sin, sqrt

import numpy as np

from .director import CACHE, FPS

Z = np.array([0.0, 0.0, 1.0])


def unit(a):
    return a / sqrt(a @ a)


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return np.array([y * w - z * v, z * u - x * w, x * v - y * u])


def basis(axis, lateral):
    x = unit(axis)
    z = unit(cross(x, lateral))
    return np.stack((x, cross(z, x), z), 1)


def rx(a):
    c, s = cos(a), sin(a)
    return np.array(((1, 0, 0), (0, c, -s), (0, s, c)))


def ry(a):
    c, s = cos(a), sin(a)
    return np.array(((c, 0, s), (0, 1, 0), (-s, 0, c)))


def rz(a):
    c, s = cos(a), sin(a)
    return np.array(((c, -s, 0), (s, c, 0), (0, 0, 1)))


def aim(d):
    x, y, z = d
    return atan2(x, -y), -atan2(z, hypot(x, y))


def axis(d):
    a, b = aim(d)
    return rz(a) @ rx(b)


class Actor:
    def __init__(self, name):
        self.name = name
        self.mesh = m = dict(np.load(CACHE / "rigs" / (name + ".npz")))
        self.long = name.startswith("Male")
        self.names = m["names"].tolist()
        self.p = dict(zip(self.names, m["pivots"].astype(float), strict=True))
        p = self.p
        self.order = [(n, self.names[j]) for n, j in zip(self.names[1:], m["parent"][1:], strict=True)]
        self.upper = p["R Forearm"] - p["R UpperArm"]
        self.fore = p["R Hand"] - p["R Forearm"]
        self.a, self.b = map(np.linalg.norm, (self.upper, self.fore))
        y = unit(sum(p[f"R Finger{i}"] for i in range(1, 5)) / 4 - p["R Hand"])
        x = unit(cross(y, p["R Finger1"] - p["R Finger4"]))
        self.bind = np.stack((x, y, cross(x, y)), 1)
        self.arm_basis = basis(self.upper, self.fore).T
        self.fore_basis = basis(self.fore, self.bind[:, 2]).T
        self.pupils = {}
        self.axes = {}
        # Pupil centres are vertices at the apices of triangle fans. Avoid
        # relying on the vertex numbering of any single exported character.
        counts = np.bincount(m["faces"].ravel(), minlength=len(m["pos"]))
        for eye in ("REye", "LEye"):
            idx = np.flatnonzero((m["ids"][:, 0] == self.names.index(eye)) & (m["weights"][:, 0] > 0.99))
            apex = idx[counts[idx].argmax()]
            direction = m["pos"][apex] - p[eye]
            if direction[1] > -0.012:
                raise ValueError((name, eye, direction))
            self.pupils[eye] = apex
            self.axes[eye] = axis(direction).T
        self.fingers = [f"R Finger{i}{segment}" for i in range(5) for segment in ("", "1", "2")]
        self.hand_idx = np.flatnonzero(
            np.isin(m["ids"][:, 0], [self.names.index(k) for k in ("R Hand", *self.fingers)])
        )
        self.transforms = np.tile(np.eye(4, dtype="f"), (len(p), 1, 1))

    def solve(self, v, f, pose):
        t = f / FPS
        k = v.phase
        load = pose["effort"]
        p = self.p
        base = radians(-43 + 3 * sin(k))
        twist = radians(-52 + 2.1 * sin(1.19 * t + k) + 2.5 * load)
        lean = radians(v.lean + 0.62 * sin(1.82 * t + k) + 3.8 * load)
        pelvis = np.array(
            [
                0.705 + 0.014 * sin(1.35 * t + k) - 0.025 * load,
                0.258 + 0.01 * cos(1.56 * t + k) - 0.030 * load,
                p["Pelvis"][2] + 0.003 * sin(1.72 * t + k) - 0.006 * load,
            ]
        )
        pos = {"Pelvis": pelvis}
        rot = {"Pelvis": rz(base)}
        for n, w in (("Spine", 0.24), ("Spine1", 0.60), ("Spine2", 1.0)):
            rot[n] = rz(base + (twist - base) * w) @ rx(lean * w) @ ry(0.016 * sin(1.32 * t + k) * w)
        torso = rot["Spine2"]
        for n, parent in self.order:
            if n == "Head":
                break
            pos[n] = pos[parent] + rot[parent] @ (p[n] - p[parent])
        # The torso carries the shoulders; the neck and the head share the
        # slower follow-through. Each eyeball then converges independently.
        head_target = pose["head"]
        lag = 0.30 if v.steady and head_target[0] > 0.2 else 0.84
        yaw, pitch = aim(head_target - pos["Neck"] - [0, -0.035, 0.15])
        yaw = -0.89 + 0.91 * (yaw + 0.89) + 0.015 * sin(1.7 * t + k)
        pitch = 0.43 + lag * (pitch - 0.43) + 0.013 * cos(2.41 * t + k)
        roll = 0.033 * sin(1.14 * t + k) + 0.028 * sin(k) * load
        for _ in range(3):
            rot["Neck"] = rz(0.61 * twist + 0.39 * yaw) @ rx(0.55 * lean + 0.45 * pitch) @ ry(0.4 * roll)
            rot["Head"] = rz(yaw) @ rx(pitch) @ ry(roll)
            pos["Head"] = pos["Neck"] + rot["Neck"] @ (p["Head"] - p["Neck"])
            center = pos["Head"] + rot["Head"] @ ((p["REye"] + p["LEye"]) / 2 - p["Head"])
            a, b = aim(head_target - center)
            yaw = -0.89 + 0.91 * (a + 0.89) + 0.015 * sin(1.7 * t + k)
            pitch = 0.43 + lag * (b - 0.43) + 0.013 * cos(2.41 * t + k)
        for eye in self.axes:
            origin = pos["Head"] + rot["Head"] @ (p[eye] - p["Head"])
            rot[eye] = axis(pose["point"] - origin) @ self.axes[eye]
            pos[eye] = origin
        for side in ("L", "R"):
            clav = side + " Clavicle"
            pos[clav] = pos["Neck"] + torso @ (p[clav] - p["Neck"])
            rot[clav] = torso @ rz(0.15 * load if side == "R" else 0)
        # Relax the far arm with a slight counter-swing.
        left_a = p["L Forearm"] - p["L UpperArm"]
        left_b = p["L Hand"] - p["L Forearm"]
        hanging = np.array([0.18, 0.08 + 0.05 * sin(t * 1.95 + k) + load * 0.045, -1.0])
        bent = np.array([0.02, -0.30 + 0.04 * cos(t * 2 + k), -1.0])
        rot["L UpperArm"] = torso @ basis(hanging, bent) @ basis(left_a, left_b).T
        rot["L Forearm"] = torso @ basis(bent, hanging) @ basis(left_b, left_a).T
        origin = pos["R Clavicle"] + rot["R Clavicle"] @ (p["R UpperArm"] - p["R Clavicle"])
        wrist = pose["wrist"]
        line = wrist - origin
        d = sqrt(line @ line)
        if not abs(self.a - self.b) < d < self.a + self.b:
            raise ValueError((v.id, v.scenario, v.rig, f, origin, wrist, d, self.a + self.b))
        direction = line / d
        out = unit(cross(direction, Z))
        pole = radians(pose["pole"] + 2.5 * sin(k + t * 1.4))
        side = cos(pole) * cross(direction, out) + sin(pole) * out
        step = (self.a**2 - self.b**2 + d * d) / (2 * d)
        upper = direction * step + side * sqrt(self.a**2 - step**2)
        fore = line - upper
        rot["R UpperArm"] = basis(upper, fore) @ self.arm_basis
        rot["R Forearm"] = basis(fore, Z) @ self.fore_basis
        world = rz(pi - radians(pose["angle"]))
        if "extension" in pose:
            pitch, roll, spread = pose["extension"]
            world = world @ rx(radians(pitch)) @ ry(radians(roll))
        rot["R Hand"] = world @ self.bind.T
        q = np.radians(pose["params"])
        turns = [
            rz(q[4]) @ ry(q[3]) @ rx(q[2]),
            rz(q[6]) @ rx(q[5]),
            rz(q[8]) @ rx(q[7]),
            *(rz(x) for x in q[9:]),
        ]
        joint = world
        for i, (finger, turn) in enumerate(zip(self.fingers, turns, strict=True)):
            if i >= 3 and i % 3 == 0 and "extension" in pose:
                turn = rx(radians(spread * (1.0, 0.22, -0.48, -1.2)[i // 3 - 1])) @ turn
            joint = (world if i % 3 == 0 else joint) @ turn
            rot[finger] = joint @ self.bind.T
        for n, parent in self.order:
            if n not in pos:
                pos[n] = pos[parent] + rot[parent] @ (p[n] - p[parent])
            if n not in rot:
                rot[n] = rot[parent]
        transforms = self.transforms
        transforms[:, :3, :3] = [rot[n] for n in self.names]
        transforms[:, :3, 3] = np.array([pos[n] for n in self.names]) - np.einsum(
            "nij,nj->ni", transforms[:, :3, :3], self.mesh["pivots"]
        )
        self.pos = pos
        self.reach = d / (self.a + self.b)
        return transforms

    def skin(self, idx):
        m = self.mesh
        matrix = np.einsum("ni,nijk->njk", m["weights"][idx], self.transforms[m["ids"][idx]])
        return np.einsum("nij,nj->ni", matrix[:, :3, :3], m["pos"][idx]) + matrix[:, :3, 3]
