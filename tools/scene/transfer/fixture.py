"""A fixed camera and a can that can be picked up and returned to either opening."""

from __future__ import annotations

from math import atan2, cos, pi, radians, sin, sqrt, tau

import bpy
import hand
import motion
import reach as r
import render
import shelf
from mathutils import Matrix, Quaternion, Vector

CAMERA = Vector((-1.36, 1.77, 1.83))
AIM = Vector((0.52, 0.07, 1.410))
LENS = 62.5
Z = Vector((0, 0, 1))


def initialize():
    scene = render.setup(False)
    camera = scene.camera
    camera.location = CAMERA
    camera.rotation_euler = (AIM - CAMERA).to_track_quat("-Z", "Y").to_euler()
    camera.data.lens = LENS
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    scene.cycles.device = "CPU"
    scene.render.use_persistent_data = True
    scene.cycles.max_bounces = 3
    scene.render.resolution_x, scene.render.resolution_y = motion.SIZE
    scene.render.resolution_percentage = 100
    scene.render.fps = motion.FPS
    scene.render.fps_base = 1
    scene.render.film_transparent = False
    scene.render.use_border = False
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.cycles.samples = motion.SAMPLES
    scene.cycles.seed = motion.SEED
    scene.cycles.use_animated_seed = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    r.update()
    return scene


def marker(text, x, y, z):
    edge = shelf.material("d6d9ca", 0.28, 0.4)
    fill = shelf.material("174b43", 0.46, 0.03, glow=0.025)
    letter = shelf.material("fffae9", 0.40, 0.01, glow=0.10)
    shelf.box((0.074, 0.023, 0.052), (x, y, z), edge, 0.003, name="Marker lip " + text)
    shelf.box((0.070, 0.002, 0.048), (x, y + 0.0115, z), fill, 0.001, name="Marker face " + text)
    data = bpy.data.curves.new("Slot " + text, "FONT")
    data.body = text
    data.font = bpy.data.fonts.load(str(r.sr.WORK / "BarlowCondensed-Bold.ttf"), check_existing=True)
    data.size = 0.052
    data.align_x = "CENTER"
    data.align_y = "CENTER"
    data.materials.append(letter)
    tag = shelf.obj("Bay label " + text, data, (x, y + 0.0127, z))
    tag.rotation_euler = (pi / 2, 0, pi)
    r.update()
    bounds = [tag.matrix_world @ Vector(v) for v in tag.bound_box]
    for axis in (0, 2):
        coordinates = [v[axis] for v in bounds]
        tag.location[axis] += (x if axis == 0 else z) - 0.5 * (min(coordinates) + max(coordinates))
    return tag


def fixture(scene):
    shelf.refrigerator()
    removed = []
    for obj in list(scene.objects):
        x, y, z = obj.location
        if not 0.24 < x < 0.555:
            continue
        kind = obj.name.partition(".")[0]
        active = (
            kind == "Bottle"
            and abs(z - 1.432) < 0.001
            or kind == "Dairy carton"
            and abs(z - 1.3155) < 0.001
            or kind == "Milk cap"
            and abs(z - 1.389) < 0.001
            or kind == "Fitting"
            and 0.016 < y < 0.026
            and min(abs(z - h) for h in (1.42, 1.23)) < 0.001
        )
        if active:
            removed.append(obj.name)
            bpy.data.objects.remove(obj, do_unlink=True)
    if len(removed) != 43:
        raise ValueError(f"Unexpected fixture removal count {len(removed)}: {removed}")
    rear = shelf.material("88958f", 0.48, 0.15)
    tray = shelf.material("cdd1c4", 0.42, 0.15)
    side = shelf.material("455751", 0.38, 0.32)
    front = shelf.material("27403d", 0.35, 0.23)
    for tag, z in zip("AB", motion.BASE_Z, strict=True):
        shelf.box((0.312, 0.252, 0.003), (0.399, -0.118, z - 0.0015), tray, 0.0007, name="Seat " + tag)
        shelf.box((0.312, 0.006, 0.162), (0.399, -0.187, z + 0.081), rear, 0.0015, name="Back " + tag)
        for x in (0.245, 0.553):
            shelf.box((0.004, 0.195, 0.161), (x, -0.091, z + 0.0805), side, 0.001, name="Divider " + tag)
        shelf.box((0.311, 0.004, 0.019), (0.399, 0.022, z - 0.014), front, 0.001, name="Lane " + tag)
        # Keep the card beyond the strip light and outside the view of the
        # can below it. Seat the support against the front of the rail.
        marker(tag, 0.235, 0.034, z - 0.011)
    r.update()


def make_can():
    # Keep the original printed can and add a recessed lid, crimp and pull
    # tab inside the existing rim. All of these are one rigid moving mesh.
    import bmesh

    mesh = shelf.container(2, True).copy()
    mesh.materials.append(shelf.material("687577", 0.28, 0.73))
    mesh.materials.append(shelf.material("d4d5c9", 0.26, 0.88))
    work = bmesh.new()
    work.from_mesh(mesh)

    def ring(rx, ry, cy, z, lip, slot):
        count = 36
        inner = []
        outer = []
        for j in range(count):
            t = tau * j / count
            outer.append(work.verts.new((rx * cos(t), cy + ry * sin(t), z)))
            inner.append(work.verts.new(((rx - lip) * cos(t), cy + (ry - lip) * sin(t), z + 0.0001)))
        for j in range(count):
            k = (j + 1) % count
            f = work.faces.new((outer[j], outer[k], inner[k], inner[j]))
            f.material_index = slot

    ring(0.022, 0.022, 0, 0.1462, 0.0009, 2)
    ring(0.009, 0.0068, 0.012, 0.14625, 0.0012, 2)
    ring(0.0065, 0.0108, -0.005, 0.14665, 0.0031, 3)
    ring(0.0025, 0.0025, 0.0015, 0.1469, 0.00235, 2)
    work.to_mesh(mesh)
    work.free()
    mesh.update()
    return shelf.place(mesh, (0.4, motion.SEATED, motion.BASE_Z[0]), name="Transfer can")


def hand_world(beta):
    yaw = radians(beta)
    x = Vector((-cos(yaw), sin(yaw), 0))
    y = Vector((-sin(yaw), -cos(yaw), 0))
    return Matrix((x, y, Z)).transposed().to_quaternion()


def gaze_point(origin, can):
    delta = origin - can.location
    theta = atan2(delta.y, delta.x)
    period = tau / 40
    local = (theta - can.rotation_euler.z - 0.25) % period - period / 2
    rho = 0.0305 * cos(period / 2) / cos(local)
    # The upper printed band stays above the thumb and below the rail above
    # the lower slot even during the small lift for insertion.
    return can.location + Vector((rho * cos(theta), rho * sin(theta), 0.107))


class TransferReader(r.ReachReader):
    def __init__(self):
        super().__init__()
        self.rig.location.x, self.rig.location.y = motion.ROOT
        self.hand_bind = hand.hand_frame(self)
        # Keep the far hand behind the doorsill at this closer standing point.
        name = "L UpperArm"
        self.rotate(name, Quaternion((1, 0, 0), radians(16)) @ r.base_delta(self, name))
        r.update()

    def aim_can(self, can):
        neck = self.orientation("Neck")
        for _ in range(10):
            centre = sum((self.position(k) for k in r.EYES), Vector()) / 2
            point = gaze_point(centre, can)
            yaw, pitch = r.sr.aim(point, centre)
            self.rotate("Head", neck.inverted() @ r.sr.angle(yaw, pitch))
            r.update()
        head = self.orientation("Head")
        for eye in r.EYES:
            target = head.inverted() @ (point - self.position(eye))
            self.rotate(eye, self.forward[eye].rotation_difference(target))
        r.update()
        return point

    def arm(self, p):
        local = Vector((*tuple(p["params"][:2] / 1000), -motion.GRIP_Z))
        world = hand_world(p["beta"])
        wrist = Vector(p["can"]) - world @ local + Vector(p["wrist_offset"])
        origin = self.position(r.SHOULDER)
        line = wrist - origin
        d = line.length
        a, b = self.upper.length, self.fore.length
        if not abs(a - b) < d < a + b:
            raise ValueError(f"Unreachable wrist at {p['frame']}: {d} m")
        axis = line.normalized()
        out = axis.cross(Z).normalized()
        down = axis.cross(out).normalized()
        pole = radians(p["pole"])
        side = cos(pole) * down + sin(pole) * out
        step = (a * a - b * b + d * d) / (2 * d)
        upper = axis * step + side * sqrt(a * a - step * step)
        fore = line - upper
        hq = world @ self.hand_bind.inverted()
        uq = r.turn(self.upper, self.fore, upper, fore)
        fq = r.turn(self.fore, self.hand_bind @ Z, fore, Z)
        hinge = (uq @ self.fore).rotation_difference(fore) @ uq
        self.rotate(r.SHOULDER, self.orientation("R Clavicle").inverted() @ uq)
        self.rotate(r.ELBOW, uq.inverted() @ fq)
        self.rotate(r.WRIST, fq.inverted() @ hq)
        hand.control(self, self.hand_bind, hand.rotations(p["params"]))
        r.update()
        return dict(
            wrist_m=r.vec(self.position(r.WRIST)),
            elbow_m=r.vec(self.position(r.ELBOW)),
            shoulder_m=r.vec(origin),
            wrist_from_bind_deg=r.qangle(fq.inverted() @ hq),
            forearm_twist_deg=r.qangle(hinge.inverted() @ fq),
            elbow_flex_deg=r.separation(upper, fore),
            wrist_solve_error_mm=1000 * (self.position(r.WRIST) - wrist).length,
        )

    def place(self, can, p):
        can.location = Vector(p["can"])
        can.rotation_euler.z = radians(p["spin"])
        target = self.aim_can(can)
        arm = self.arm(p)
        return target, arm
