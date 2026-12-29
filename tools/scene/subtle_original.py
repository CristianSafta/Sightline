"""Read-only comparison of the paired films' nominal axes and textured pupil centres.

Run in Blender after subtle.py --check-rig. The original shelf and its rotated
companion share the same animation. Only product names and artwork change.
"""

import json
import sys
from math import hypot
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

import actor
from design import BAY, DEMO, DURATION, FPS, PITCH, TOP, intervals
from render import setup
from subtle import WORK


def intersection(reader, zone, origin, direction):
    """Return horizontal and vertical offsets from the target centre in its own plane."""
    if zone == "off":
        local = reader.phone.matrix_world.inverted()
        origin = local @ origin
        direction = local.to_quaternion() @ direction
        plane, x, z = actor.SCREEN_Y, 0, 0
    else:
        plane = 0.015
        x = (2 - int(zone[1])) * BAY / 3
        z = TOP - (2 * "AB".index(zone[0]) + 1) * PITCH
    distance = (plane - origin.y) / direction.y
    if distance <= 0:
        raise ValueError("Ray points behind the shopper")
    p = origin + direction * distance
    return Vector((p.x - x, p.z - z))


def outside(zone, point):
    """Euclidean distance outside the physical target rectangle, in millimetres."""
    w, h = (actor.SCREEN_SIZE[0], actor.SCREEN_SIZE[2]) if zone == "off" else (BAY / 3, 2 * PITCH)
    return 1000 * hypot(max(0, abs(point.x) - w / 2), max(0, abs(point.y) - h / 2))


def measure(reader, frame, zone):
    geo = reader.body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    pupils, axes = {}, {}
    for eye, index in (("REye", 2391), ("LEye", 2886)):
        origin = reader.position(eye)
        bone = reader.bones["Bip01 " + eye]
        rotation = (reader.rig.matrix_world @ bone.matrix).to_quaternion() @ reader.rest[eye].inverted()
        axes[eye] = intersection(reader, zone, origin, rotation @ Vector((0, -1, 0)))
        vertex = geo.data.vertices[index]
        group = reader.body.vertex_groups["Bip01 " + eye].index
        if not any(g.group == group and g.weight > 0.999 for g in vertex.groups):
            raise ValueError(f"Pupil vertex {index} is not controlled by {eye}")
        tip = geo.matrix_world @ vertex.co
        pupils[eye] = intersection(reader, zone, origin, (tip - origin).normalized())

    # The average here is the midpoint of two plane hits. It need not correspond
    # to either eye or to a convergence point in three dimensions.
    midpoint = (pupils["REye"] + pupils["LEye"]) / 2
    return {
        "frame": frame,
        "zone": zone,
        "midpoint": frame % (FPS // 2) == FPS // 4,
        "max_axis_miss_mm": max(outside(zone, p) for p in axes.values()),
        "pupil_offset_mm": {eye: list(1000 * p) for eye, p in pupils.items()},
        "pupil_miss_mm": {eye: outside(zone, p) for eye, p in pupils.items()},
        "mean_hit_miss_mm": outside(zone, midpoint),
    }


def summary(rows):
    misses = [list(row["pupil_miss_mm"].values()) for row in rows]
    return {
        "frames": len(rows),
        "axis_misses": sum(row["max_axis_miss_mm"] > 0 for row in rows),
        "frames_with_one_pupil_outside": sum((a > 0) != (b > 0) for a, b in misses),
        "frames_with_both_pupils_outside": sum(a > 0 and b > 0 for a, b in misses),
        "individual_pupil_misses": sum(d > 0 for pair in misses for d in pair),
        "max_pupil_miss_mm": max(max(pair) for pair in misses),
        "mean_hit_misses": sum(row["mean_hit_miss_mm"] > 0 for row in rows),
        "max_mean_hit_miss_mm": max(row["mean_hit_miss_mm"] for row in rows),
    }


def main():
    schedule = intervals()
    for folder in (DEMO, DEMO / "rotation"):
        if json.loads((folder / "scene.json").read_text(encoding="utf-8"))["labels"] != schedule:
            raise ValueError(f"{folder} does not match the original animation")
    actor.CACHE = WORK
    setup(False)
    reader = actor.Shopper()
    rows = []
    for frame in range(round(DURATION * FPS)):
        t = frame / FPS
        reader.pose(t)
        zone = next(s["zone"] for s in schedule if s["start_ms"] <= 1000 * t < s["end_ms"])
        if zone != "unknown":
            rows.append(measure(reader, frame, zone))
    reports = {}
    for group in ("shelf", "phone"):
        holds = [row for row in rows if (row["zone"] == "off") == (group == "phone")]
        reports[group] = summary(holds)
        reports[group + "_midpoints"] = summary([row for row in holds if row["midpoint"]])
    print(json.dumps(reports, indent=2), flush=True)
    (WORK / "original_audit.json").write_text(
        json.dumps({"summary": reports, "frames": rows}, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
