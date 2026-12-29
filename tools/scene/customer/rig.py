"""Two drinks, independent initial fixation and a joint-constrained hand path."""

from math import radians

import fixture
import motion
import numpy as np
import reach as r
import shelf
import timing
from mathutils import Vector


class Shopper(fixture.TransferReader):
    def __init__(self):
        super().__init__()
        self.neck = self.orientation("Neck").inverted()

    def aim(self, cans, slot, weight, blink, drift):
        h = self.neck
        # Use a deterministic initial iterate so the common seam and every
        # reused joint solve are independent of the order of rendered poses.
        self.rotate("Head", h @ r.sr.angle(radians(-48), radians(21)))
        self.keys["AU_45_Blink"].value = blink
        r.update()
        for _ in range(10):
            centre = sum((self.position(k) for k in r.EYES), Vector()) / 2
            point = fixture.gaze_point(centre, cans[slot])
            target = Vector((0.4, 0.025, 1.436)).lerp(point, weight)
            yaw, pitch = r.sr.aim(target, centre)
            self.rotate(
                "Head", h @ r.sr.angle(yaw, pitch + radians(0.42 * drift), radians(0.77 * drift))
            )
            r.update()
        rotation = self.orientation("Head").inverted()
        for eye in r.EYES:
            local = rotation @ (target - self.position(eye))
            self.rotate(eye, self.forward[eye].rotation_difference(local))
        r.update()
        return target


def initialize():
    scene = fixture.initialize()
    fixture.fixture(scene)
    scene.render.threads = 4
    scene.cycles.samples = 6
    actor = Shopper()
    cans = {}
    for slot, wrap in (("A", 2), ("B", 0)):
        can = fixture.make_can()
        can.name = "Test can " + slot
        can.material_slots[1].link = "OBJECT"
        can.material_slots[1].material = shelf.container(wrap, True).materials[1]
        cans[slot] = can
    r.update()
    return scene, actor, cans


def arm_controls(step, slot):
    p = motion.sample(step, slot + slot)
    if step <= 13:
        rest = motion.sample(0, "BB")
        rest["can"] = np.array([0.433, 0.327, 1.122 - motion.GRIP_Z])
        rest["wrist_offset"][:] = 0
        rest["params"][:2] = 0
        rest["params"][9:] *= 1.8
        rest["beta"] = 15
        rest["pole"] = 37
        end = motion.sample(13, slot + slot)
        # Start with one low, bent arm. The first lift interpolates the IK
        # target only. Neither can moves until the fingers are closed.
        w = timing.ease(step / 13)
        for key in ("can", "pole", "beta", "wrist_offset", "params"):
            p[key] = rest[key] * (1 - w) + end[key] * w
        # Arc toward the shelf during elevation. A straight line would fold
        # the knitted sleeve through itself on the inner side of the elbow.
        excursion = np.array([0.039, 0.022]) if slot == "A" else np.array([0.013, 0.010])
        p["wrist_offset"][:2] -= 4 * w * (1 - w) * excursion
    return p


def pose(actor, cans, name, index):
    command = timing.segment(name, index)
    slot, step = command["slot"], command["step"]
    for key, can in cans.items():
        state = motion.sample(step if key == slot else 0, key + key)
        can.location = Vector(state["can"])
        can.rotation_euler.z = radians(state["spin"])
    r.update()
    arm = actor.arm(arm_controls(step, slot))
    target = actor.aim(cans, slot, command["weight"], command["blink"], command["drift"])
    return command, arm, target
