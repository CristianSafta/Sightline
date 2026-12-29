"""Preserve the original animation's intended rays and calibrate both pupil meshes to them."""

import json
import sys
from math import atan2, degrees
from pathlib import Path

import bpy
from mathutils import Vector

# Blender needs the private asset paths bound before loading the original scene helpers.
# ruff: noqa: E402
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import design
from design import BAY, DURATION, FPS, PITCH, TOP, intervals
from revision import ORIGINAL, PLATES, WORK

design.CACHE = WORK

import actor
import render
from shelf import refrigerator

PUPILS = {"REye": 2391, "LEye": 2886}
FORWARD = Vector((0, -1, 0))


class CalibratedShopper(actor.Shopper):
    def __init__(self):
        super().__init__()
        bpy.context.view_layer.update()
        self.rest_axis = self.pupil_rays()

    def orientation(self, name):
        bone = self.bones["Bip01 " + name]
        return (self.rig.matrix_world @ bone.matrix).to_quaternion() @ self.rest[name].inverted()

    def pupil_rays(self):
        geo = self.body.evaluated_get(bpy.context.evaluated_depsgraph_get())
        result = {}
        for name, index in PUPILS.items():
            # Each vertex is at the centre of a pupil on the pinned textured mesh.
            vertex = geo.data.vertices[index]
            group = self.body.vertex_groups["Bip01 " + name].index
            if not any(g.group == group and g.weight > 0.999 for g in vertex.groups):
                raise ValueError(f"Pupil vertex {index} is not controlled by {name}")
            result[name] = (geo.matrix_world @ vertex.co - self.position(name)).normalized()
        return result

    def calibrate(self):
        # Keep the original pose calculation, including its independent hand motion,
        # blinks and small fixation offsets. Change only the two eye rotations.
        desired = {name: self.orientation(name) @ FORWARD for name in PUPILS}
        local = self.orientation("Head").inverted()
        for name, direction in desired.items():
            self.rotate(name, self.rest_axis[name].rotation_difference(local @ direction))
        bpy.context.view_layer.update()
        return desired

    def pose(self, t):
        super().pose(t)
        self.calibrate()


def hit(reader, zone, origin, ray):
    """Return a plane intersection and its signed clearance to the labelled rectangle."""
    if zone == "off":
        local = reader.phone.matrix_world.inverted()
        origin = local @ origin
        ray = local.to_quaternion() @ ray
        plane, x, z = actor.SCREEN_Y, 0, 0
        w, h = actor.SCREEN_SIZE[0], actor.SCREEN_SIZE[2]
    else:
        plane = 0.015
        w, h = BAY / 3, 2 * PITCH
        x = (2 - int(zone[1])) * w
        z = TOP - ("AB".index(zone[0]) + 0.5) * h
    distance = (plane - origin.y) / ray.y
    if distance <= 0:
        raise ValueError(f"Ray points away from {zone}")
    point = origin + ray * distance
    return point, min(w / 2 - abs(point.x - x), h / 2 - abs(point.z - z))


def angle(a, b):
    return degrees(atan2(a.cross(b).length, a.dot(b)))


def compare_boxes(before, after):
    return max(
        abs(a - b) * size for a, b, size in zip(before, after, (1280, 720, 1280, 720), strict=True)
    )


def check(scene, reader):
    schedule = intervals()
    for folder in (ORIGINAL, ORIGINAL / "rotation"):
        source = json.loads((folder / "scene.json").read_text(encoding="utf-8"))
        if (
            source["labels"] != schedule
            or source["layout"]["corners"] != render.corners(scene)
            or source["duration_ms"] != DURATION * 1000
        ):
            raise ValueError(f"Master camera or schedule differs from {folder}")
    groups = {"shelf": [], "phone": [], "transition": []}
    heads, offsets, samples = [], [], []
    for frame in range(round(DURATION * FPS)):
        t = frame / FPS
        zone = next(row["zone"] for row in schedule if row["start_ms"] <= t * 1000 < row["end_ms"])
        group = {"off": "phone", "unknown": "transition"}.get(zone, "shelf")
        midpoint = frame % (FPS // 2) == FPS // 4
        actor.Shopper.pose(reader, t)
        if frame == 0 or midpoint:
            before = reader.head_box(lambda p: render.project(scene, p))
        desired = reader.calibrate()
        if frame == 0 or midpoint:
            after = reader.head_box(lambda p: render.project(scene, p))
            offsets.append(compare_boxes(before, after))
            if frame == 0:
                offsets.append(compare_boxes(source["layout"]["head"], after))
            else:
                heads.append({"frame": frame, "t_ms": round(1000 * t), "head": after})

        head = reader.orientation("Head") @ FORWARD
        for name, pupil in reader.pupil_rays().items():
            origin = reader.position(name)
            actual = reader.orientation(name) @ reader.rest_axis[name]
            control = reader.bones["Bip01 " + name].rotation_quaternion
            record = {
                "axis_error_deg": max(angle(ray, desired[name]) for ray in (actual, pupil)),
                "eye_from_head_deg": angle(pupil, head),
                "bone_rotation_deg": degrees(control.angle),
            }
            if zone != "unknown":
                intended, _ = hit(reader, zone, origin, desired[name])
                contact, margin = hit(reader, zone, origin, pupil)
                record.update(
                    margin_mm=1000 * margin,
                    target_error_mm=1000 * (contact - intended).length,
                )
                if margin <= 0 or record["target_error_mm"] > 0.25:
                    raise ValueError(f"Frame {frame}, {name} missed {zone}: {record}")
                if midpoint:
                    samples.append(
                        dict(
                            frame=frame,
                            zone=zone,
                            eye=name,
                            origin=list(origin),
                            ray=list(pupil),
                            **record,
                        )
                    )
            groups[group].append(record)

    audit = {"max_head_box_change_px": max(offsets), "held_midpoint_rays": len(samples)}
    for group, rows in groups.items():
        report = {"rays": len(rows)}
        for key in rows[0]:
            reduce = min if key == "margin_mm" else max
            report[f"{reduce.__name__}_{key}"] = reduce(row[key] for row in rows)
        audit[group] = report
    print("Pupil calibration", json.dumps(audit, indent=2), flush=True)
    if (
        max(offsets) > 0.05
        or len(heads) != 40
        or len(samples) != 62
        or [len(groups[k]) for k in ("shelf", "phone", "transition")] != [672, 72, 216]
        or any(
            row["axis_error_deg"] > 0.02
            or row["eye_from_head_deg"] > 24
            or row["bone_rotation_deg"] > 30
            for rows in groups.values()
            for row in rows
        )
    ):
        raise ValueError("Original timing, head box or eye-rotation checks failed")
    (WORK / "head_truth.json").write_text(json.dumps(heads, indent=2) + "\n", encoding="utf-8")
    (WORK / "audit.json").write_text(
        json.dumps({"summary": audit, "samples": samples}, indent=2) + "\n", encoding="utf-8"
    )


def main():
    mode, *args = sys.argv[sys.argv.index("--") + 1 :]
    if render.CACHE != WORK or actor.CACHE != WORK:
        raise RuntimeError("Private render cache was not configured")
    scene = render.setup(False)
    if mode == "plate" and args[0] in PLATES:
        refrigerator(rotated=args[0] == "plate_rotation.png")
        render.render(scene, WORK / args[0])
        return
    scene.render.film_transparent = True
    reader = CalibratedShopper()
    if mode == "check":
        check(scene, reader)
    elif mode == "animate":
        render.animate(scene, reader, args)
    else:
        raise ValueError(f"Unexpected mode {mode}")


if __name__ == "__main__":
    main()
