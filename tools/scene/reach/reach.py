"""A matched reach fixture on the pinned shopper and original shelf. Blender 5.2."""

from __future__ import annotations

import sys
from math import atan2, cos, degrees, radians, sin, sqrt
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector

sys.dont_write_bytecode = True
SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))

# Import the near-stance worker first. It binds the source helpers to the
# existing cached assets, removes the phone, and calibrates each pupil.
import subtle_rig as sr  # noqa: E402

EYES = sr.EYES
POSES = ("upper", "lower")
ARMS = ("rest", "upper", "lower")
RIGHT = ("R UpperArm", "R Forearm", "R Hand")
Z = Vector((0, 0, 1))
FORWARD = Vector((0, -1, 0))
# Head and arm controls are independent. Points are actual front surfaces of
# the two selected packages on each physical shelf, measured in metres.
GAZE = {
    "upper": ("A1", (0.34725, -0.01555, 1.721), "Sparkling fruit.003"),
    "lower": ("B1", (0.36443, -0.02698, 1.132), "Dairy carton.057"),
}
REACH = {
    "upper": ("A1", (0.48031, -0.01959, 1.659), "Sparkling fruit.009"),
    "lower": ("B1", (0.44041, -0.01500, 1.145), "Dairy carton.060"),
}
ROOT_XY = (0.81, 0.32)
GAP = 0.080
INDEX_VERTEX = 14956
SHOULDER, ELBOW, WRIST = RIGHT


def update():
    bpy.context.view_layer.update()


def vec(x):
    return [round(f, 9) for f in x]


def basis(axis, lateral):
    # Orthonormal frame centred on the long axis of a link. The second
    # direction resolves twist without modifying the length of either link.
    x = axis.normalized()
    z = x.cross(lateral).normalized()
    if z.length < 0.99:
        raise ValueError("Degenerate pose frame")
    return Matrix((x, z.cross(x), z)).transposed().to_quaternion()


def turn(axis0, lateral0, axis1, lateral1):
    return basis(axis1, lateral1) @ basis(axis0, lateral0).inverted()


def separation(a, b):
    return degrees(atan2(a.cross(b).length, a.dot(b)))


def qangle(q):
    return min(degrees(q.angle) % 360, 360 - degrees(q.angle) % 360)


def point_on_plane(origin, ray):
    if ray.y >= 0 or origin.y <= 0.015:
        raise ValueError("Bad sightline")
    return origin + ray * ((0.015 - origin.y) / ray.y)


def cell_at(point):
    return ((0.5 - point.x / sr.BAY) * 3, (sr.TOP - point.z) / (2 * sr.PITCH))


def joint(reader, name):
    return reader.bones["Bip01 " + name]


def base_delta(reader, name):
    return reader.rest[name] @ joint(reader, name).rotation_quaternion @ reader.rest[name].inverted()


class ReachReader(sr.Reader):
    def __init__(self):
        super().__init__()
        # FBX import can leave sub-millimetre offsets in pose channels.
        # Compare against the imported values before any reach controls.
        self.original_channels = {
            b.name[6:]: (b.location.copy(), b.scale.copy()) for b in self.bones
        }
        bind = {name: self.base @ joint(self, name).bone.head_local for name in self.rest}
        self.upper = bind[ELBOW] - bind[SHOULDER]
        self.fore = bind[WRIST] - bind[ELBOW]
        self.radial = bind["R Finger1"] - bind["R Finger4"]
        self.radial.normalize()
        for side, sign in (("R", -1), ("L", 1)):
            # The original idle fingers clip the dress. Relax both arms a
            # little away from the hip, once, before saving control values.
            name = side + " UpperArm"
            self.rotate(name, Quaternion((0, -sign, 0), radians(9)) @ base_delta(self, name))
        self.arm_names = (*RIGHT, *(name for name in self.rest if name.startswith("R Finger")))
        self.idle_arm = {name: joint(self, name).rotation_quaternion.copy() for name in self.arm_names}
        self.freeze()
        self.open_hand()
        update()
        geo = self.geometry()
        tip = geo.data.vertices[INDEX_VERTEX]
        group = self.body.vertex_groups["Bip01 R Finger12"].index
        if not any(g.group == group and g.weight > 0.999 for g in tip.groups):
            raise ValueError("Index pad landmark is no longer attached to the distal phalanx")
        self.tip = self.orientation(WRIST).inverted() @ (
            geo.matrix_world @ tip.co - self.position(WRIST)
        )
        self.restore_arm()

    def freeze(self):
        # One fixed breathing phase, independent of the crossed conditions.
        self.idle(0.25)
        self.rig.location.x, self.rig.location.y = ROOT_XY
        self.keys["AU_45_Blink"].value = 0
        self.keys["AU_05_UpperLidRaiser"].value = 0
        self.keys["AU_41_LidDroop"].value = 0
        update()

    def restore_arm(self):
        for name, q in self.idle_arm.items():
            joint(self, name).rotation_quaternion = q
        update()

    def open_hand(self):
        # The rest mesh already curls naturally. Leave the index nearly
        # straight and flex successive fingers toward the palm.
        fingers = ((-5, -4, -3), (7, 12, 6), (10, 15, 7), (12, 17, 8))
        for i, bends in enumerate(fingers, 1):
            for suffix, bend in zip(("", "1", "2"), bends, strict=True):
                self.rotate(f"R Finger{i}{suffix}", Quaternion(self.radial, radians(bend)))

    def look(self, height):
        target = Vector(GAZE[height][1])
        neck = self.orientation("Neck")
        # Rotation moves the eye centres too. Re-aim from the new midpoint
        # until the head-forward ray also intersects the scripted product.
        for _ in range(10):
            centre = sum((self.position(k) for k in EYES), Vector()) / 2
            yaw, pitch = sr.aim(target, centre)
            self.rotate("Head", neck.inverted() @ sr.angle(yaw, pitch))
            update()
        h = self.orientation("Head")
        for eye in EYES:
            local = h.inverted() @ (target - self.position(eye))
            self.rotate(eye, self.forward[eye].rotation_difference(local))
        update()

    def reach(self, height, *, pole=(-0.86, 0.5, -1.0), roll=57, bend=-14, gap=GAP):
        self.restore_arm()
        if height == "rest":
            # A small bend keeps all five fingertips inside the frame.
            upper = base_delta(self, SHOULDER)
            curl = Quaternion((-1, 0, 0), radians(8))
            self.rotate(ELBOW, upper.inverted() @ curl @ upper @ base_delta(self, ELBOW))
            update()
            return None
        self.open_hand()
        # Include the measured fingertip in the distal link. With a fixed
        # wrist bend the elbow-to-tip distance follows from the cosine rule.
        target = Vector(REACH[height][1]) + Vector((0, gap, 0))
        origin = self.position(SHOULDER)
        line = target - origin
        d = line.length
        direction = line.normalized()
        a, b, c = self.upper.length, self.fore.length, self.tip.length
        delta = radians(bend)
        distal = sqrt(b * b + c * c + 2 * b * c * cos(delta))
        if not abs(a - distal) < d < a + distal:
            raise ValueError(f"{height} is unreachable, d={d}, max={a + distal}")
        advance = (a * a - distal * distal + d * d) / (2 * d)
        lateral = Vector(pole)
        side = (lateral - direction * lateral.dot(direction)).normalized()
        upper = advance * direction + sqrt(a * a - advance * advance) * side
        combined = line - upper
        normal = upper.cross(combined).normalized()
        fore = Quaternion(normal, -atan2(c * sin(delta), b + c * cos(delta))) @ combined.normalized()
        distal_dir = Quaternion(normal, delta) @ fore
        # Use a down/out elbow pole. Keep the thumb obliquely up, with the
        # rest of the twist distributed through the forearm, not the wrist.
        across = Z.cross(distal_dir).normalized()
        hand_q = turn(self.tip, self.radial, distal_dir, Quaternion(distal_dir, radians(roll)) @ across)
        upper_q = turn(self.upper, self.fore, upper, fore)
        fore_q = turn(self.fore, self.radial, fore, hand_q @ self.radial)
        hinge = (upper_q @ self.fore).rotation_difference(fore) @ upper_q
        self.rotate(SHOULDER, self.orientation("R Clavicle").inverted() @ upper_q)
        self.rotate(ELBOW, upper_q.inverted() @ fore_q)
        self.rotate(WRIST, fore_q.inverted() @ hand_q)
        update()
        return {
            "target_m": vec(target),
            "elbow_flex_deg": separation(upper, fore),
            "arm_elevation_deg": separation(upper, -Z),
            "forearm_twist_deg": qangle(hinge.inverted() @ fore_q),
            "wrist_from_bind_deg": qangle(fore_q.inverted() @ hand_q),
            "reach_m": d,
            "maximum_m": a + distal,
        }
