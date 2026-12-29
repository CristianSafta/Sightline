"""Blender worker for subtle.py. Only the eye controls receive the target sequence."""

import json
import sys
from math import atan2, cos, degrees, exp, pi, radians, sin
from pathlib import Path

import bpy
from mathutils import Quaternion, Vector

# Blender imports the scene helpers only after binding their private asset directory.
# ruff: noqa: E402
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import design
from design import BAY, FPS, PITCH, TOP
from subtle import COUNT, HOLDS, MIDPOINTS, POINTS, WORK, metadata

design.CACHE = WORK

from actor import Shopper, aim, angle, hand_frame, smoothstep
from render import corners, project, render, setup
from shelf import refrigerator

EYES = ("REye", "LEye")
FORWARD = Vector((0, -1, 0))


def fixation(frame):
    last = Vector(POINTS[HOLDS[0][0]])
    for zone, start, _ in HOLDS[1:]:
        if frame < start:
            # A fast shift in the middle of the unscored interval, then settle.
            return last.lerp(Vector(POINTS[zone]), smoothstep((frame - start + 8) / 4))
        last = Vector(POINTS[zone])
    return last


class Reader(Shopper):
    def __init__(self):
        super().__init__()
        for obj in (*self.phone.children, self.phone):
            bpy.data.objects.remove(obj, do_unlink=True)
        # Relax the original phone grip. Both upper arms already hang at the sides.
        palm = hand_frame((-0.053, -0.035, -0.069), (-0.005, 0.06, -0.01))
        axis = palm @ Vector((0, 0, -1))
        for finger in range(1, 5):
            for segment, bend in zip(("", "1", "2"), (7 + finger * 2, 12 + finger, 7), strict=True):
                self.rotate(f"R Finger{finger}{segment}", Quaternion(axis, radians(bend)))
        bpy.context.view_layer.update()
        # In this pinned FBX the textured pupil centre is the apex of each eye
        # mesh. Calibrate separately because neither rest axis is exactly -Y.
        self.pupil = {"REye": 2391, "LEye": 2886}
        geo = self.geometry()
        self.forward = {}
        for name, index in self.pupil.items():
            group = self.body.vertex_groups["Bip01 " + name].index
            vertex = geo.data.vertices[index]
            if not any(g.group == group and g.weight > 0.999 for g in vertex.groups):
                raise ValueError(f"Missing eye weight on {name} pupil")
            self.forward[name] = (geo.matrix_world @ vertex.co - self.position(name)).normalized()

    def geometry(self):
        return self.body.evaluated_get(bpy.context.evaluated_depsgraph_get())

    def orientation(self, name):
        bone = self.bones["Bip01 " + name]
        return (self.rig.matrix_world @ bone.matrix).to_quaternion() @ self.rest[name].inverted()

    def idle(self, t):
        # Low-amplitude shifts in balance and breathing run independently of fixations.
        self.rig.location = (
            0.725 + 0.005 * sin(1.27 * t + 0.2) + 0.002 * cos(1.91 * t),
            0.415 + 0.004 * cos(1.41 * t - 0.6),
            self.base.translation.z + 0.0018 * sin(1.78 * t),
        )
        base = radians(-42)
        twist = radians(-53 + 0.46 * sin(1.22 * t))
        lean = radians(3 + 0.34 * sin(1.77 * t - 1.2))
        self.rig.rotation_euler.z = -pi / 2 + base
        for name, fraction in (("Spine", 0.24), ("Spine1", 0.36), ("Spine2", 0.40)):
            self.rotate(name, angle((twist - base) * fraction, lean * fraction))
        yaw = radians(-71 + 0.41 * sin(1.31 * t + 0.1) + 0.13 * cos(3.29 * t))
        pitch = radians(12.9 + 0.36 * cos(1.68 * t + 0.7) + 0.10 * sin(3.47 * t))
        roll = radians(0.62 * sin(1.17 * t + 0.2))
        neck = angle((yaw - twist) * 0.4, (pitch - lean) * 0.46, roll * 0.37)
        self.rotate("Neck", neck)
        bpy.context.view_layer.update()
        self.rotate("Head", self.orientation("Neck").inverted() @ angle(yaw, pitch, roll))
        for side in ("R", "L"):
            self.rotate(side + " Clavicle", neck.inverted())
        self.keys["AU_01_InnerBrowRaiser"].value = 0.035 + 0.02 * sin(1.22 * t)
        self.keys["AU_12_LipCornerPuller"].value = 0.05 + 0.025 * cos(1.81 * t)
        bpy.context.view_layer.update()

    def pose_frame(self, frame):
        t = frame / FPS
        self.idle(t)
        target = fixation(frame)
        head = self.orientation("Head")
        for name in EYES:
            local = head.inverted() @ (target - self.position(name))
            self.rotate(name, self.forward[name].rotation_difference(local))
        # Lid shapes leave the eye vertices untouched. Both blinks fall in transitions.
        blink = max(exp(-(((t - b) / 0.060) ** 2)) for b in (1.16, 6.36))
        centre = (self.position("LEye") + self.position("REye")) / 2
        _, dip = aim(head.inverted() @ (target - centre), Vector())
        self.keys["AU_45_Blink"].value = blink
        self.keys["AU_05_UpperLidRaiser"].value = max(0, -dip) * 1.15 * (1 - blink)
        self.keys["AU_41_LidDroop"].value = max(0, dip) * 1.55 * (1 - blink)
        bpy.context.view_layer.update()


def margin(origin, ray, zone):
    """Signed distance in metres from a hit on the calibrated plane to the closest cell edge."""
    if ray.y >= 0:
        raise ValueError("Direction points away from the shelf")
    hit = origin + ray * ((0.015 - origin.y) / ray.y)
    x = BAY / 2 - (int(zone[1]) - 1) * BAY / 3 - hit.x
    z = TOP - "AB".index(zone[0]) * 2 * PITCH - hit.z
    return min(x, BAY / 3 - x, z, 2 * PITCH - z)


def separation(a, b):
    return degrees(atan2(a.cross(b).length, a.dot(b)))


def check(scene, reader):
    heads, gaze, rays = [], [], []
    clearance, errors, eye_angles, head_margin = [], [], [], []
    forward, rotations = [], []
    for frame in range(COUNT):
        reader.pose_frame(frame)
        head = reader.orientation("Head")
        direction = head @ FORWARD
        forward.append(direction)
        centre = (reader.position("REye") + reader.position("LEye")) / 2
        head_margin.append(margin(centre, direction, "B3"))
        if frame == 0 or frame in MIDPOINTS:
            box = reader.head_box(lambda p: project(scene, p))
            if frame == 0:
                initial = metadata(corners(scene), box)
            else:
                heads.append(dict(frame=frame, t_ms=frame * 1000 // FPS, head=box))
        zone = next((name for name, a, b in HOLDS if a <= frame < b), None)
        geo = reader.geometry()
        for name in EYES:
            origin = reader.position(name)
            bone = reader.orientation(name) @ reader.forward[name]
            pupil = geo.matrix_world @ geo.data.vertices[reader.pupil[name]].co
            mesh = (pupil - origin).normalized()
            eye_angles.append(separation(direction, mesh))
            rotations.append(degrees(reader.bones["Bip01 " + name].rotation_quaternion.angle))
            if zone is None:
                continue
            point = Vector(POINTS[zone])
            for ray in (bone, mesh):
                errors.append((point - origin).cross(ray).length)
                clearance.append(margin(origin, ray, zone))
            rays.append((frame, zone, name, origin, mesh))
            if frame in MIDPOINTS:
                gaze.append(dict(frame=frame, zone=zone, eye=name, origin=list(origin), ray=list(mesh)))

    # Cast against the original refrigerator once it is built, from the recorded
    # posed pupil rays. Remove the character from this static sight-line check.
    reader.body.hide_set(True)
    refrigerator()
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    distances = []
    materials = {"A2": "fruit1_0", "B2": "carton1", "A3": "fruit2_0", "B3": "carton2"}
    for frame, zone, name, origin, ray in rays:
        hit, point, _, _, obj, _ = scene.ray_cast(graph, origin, ray, distance=2.0)
        if not hit or materials[zone] not in obj.data.materials:
            raise ValueError(f"Frame {frame}, {name}: expected {zone}, hit {obj}")
        distances.append((point - Vector(POINTS[zone])).length)
    audit = {
        "hold_frames": len(rays) // 2,
        "midpoint_eye_rays": len(gaze),
        "max_axis_miss_mm": 1000 * max(errors),
        "max_surface_miss_mm": 1000 * max(distances),
        "min_cell_margin_mm": 1000 * min(clearance),
        "max_eye_from_head_deg": max(eye_angles),
        "max_eye_bone_rotation_deg": max(rotations),
        "max_head_separation_deg": max(separation(a, b) for a in forward for b in forward),
        "min_head_B3_margin_mm": 1000 * min(head_margin),
    }
    print("Rig audit", json.dumps(audit, indent=2), flush=True)
    if (
        len(rays) != 384
        or len(gaze) != 32
        or max(errors) > 0.00025
        or max(distances) > 0.001
        or min(clearance) < 0.07
        or max(eye_angles) > 20
        or max(rotations) > 25
        or audit["max_head_separation_deg"] > 1.5
        or min(head_margin) <= 0
    ):
        raise ValueError("Rig audit failed")
    for filename, data in (
        ("scene.json", initial),
        ("head_truth.json", heads),
        ("audit.json", {**audit, "rays": gaze}),
    ):
        (WORK / filename).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main():
    mode, *args = sys.argv[sys.argv.index("--") + 1 :]
    scene = setup(False)
    if mode == "plate":
        refrigerator()
        render(scene, WORK / "plate.png")
        return
    reader = Reader()
    if mode == "check":
        check(scene, reader)
        return
    scene.render.film_transparent = True
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    scene.render.border_max_x = 0.35
    scene.cycles.samples = 32
    out = WORK / "frames" / args[0]
    out.mkdir(exist_ok=True, parents=True)
    order = [start + FPS // 4 for _, start, _ in HOLDS[:4]]
    if mode != "preview":
        order = list(dict.fromkeys([0, *order, *MIDPOINTS, *range(COUNT)]))
    for n, frame in enumerate(order, start=1):
        path = out / f"{frame:04d}.png"
        if mode == "resume" and path.is_file():
            continue
        reader.pose_frame(frame)
        temp = out / "progress.png"
        render(scene, temp)
        temp.replace(path)
        print(f"Rendered {n}/{len(order)} through source index {frame}", flush=True)


if __name__ == "__main__":
    main()
