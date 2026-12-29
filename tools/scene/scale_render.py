"""Six additional test views of the empty setup bay. Run in Blender from the root."""

import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / "tools" / "scene"))

from marker_render import CARDS, FRONT, mount, recess
from render import project, render, setup
from shelf import refrigerator

OUT = PROJECT / ".local" / "scale-views"
TARGET = (0, FRONT, 1.42)
CENTRE = (0, 2.75, 1.42)
VIEWS = [
    ("front", CENTRE, {}, {}),
    ("left", (1.15, 2.65, 1.75), {}, {}),
    ("high", (-0.90, 2.75, 2.40), {}, {}),
    ("small", CENTRE, dict.fromkeys(CARDS, 0.95), {}),
    ("one-small", CENTRE, {"TL": 0.90}, {}),
    ("raised", CENTRE, {}, {"TR": 0.04}),
]


def build():
    scene = setup(False)
    refrigerator()
    bpy.context.view_layer.update()
    rails = [
        (fitting, [fitting.matrix_world @ Vector(v) for v in fitting.bound_box])
        for fitting in scene.objects
        if fitting.type == "MESH" and fitting.name.startswith("Fitting")
    ]
    hardware = {}
    inks = {}
    for key, (x, z) in CARDS.items():
        recess(rails, x, z)
        previous = set(scene.objects)
        mount(key, x, z)
        hardware[key] = [(item, item.location.copy()) for item in scene.objects if item not in previous]
        face = scene.objects["Registration " + key]
        inks[key] = [(p, p.uv.copy()) for p in face.data.uv_layers.active.data]
        assert len(inks[key]) == 4
    scene.camera.data.lens = 44.0
    scene.camera.data.sensor_fit = "HORIZONTAL"
    scene.camera.data.sensor_width = 36.0
    scene.cycles.samples = 24
    scene.cycles.filter_width = 0.85
    scene.render.image_settings.color_mode = "RGB"
    return scene, hardware, inks


def view(scene, hardware, inks, name, position, prints, offsets):
    scene.camera.location = position
    scene.camera.rotation_euler = (Vector(TARGET) - Vector(position)).to_track_quat("-Z", "Y").to_euler()
    for key in CARDS:
        for part, origin in hardware[key]:
            part.location = origin + Vector((0, offsets.get(key, 0.0), 0))
        # The white paper and its frame stay fixed in the print controls.
        for point, uv in inks[key]:
            point.uv = tuple(0.5 + (v - 0.5) / prints.get(key, 1.0) for v in uv)
        scene.objects["Registration " + key].data.update()
    bpy.context.view_layer.update()
    record = {"name": name, "camera": position, "aim": TARGET, "ink": {}}
    for key, (x, z) in CARDS.items():
        d = FRONT + offsets.get(key, 0.0)
        r = 0.063 * prints.get(key, 1.0)
        record["ink"][key] = {
            "printed_mm": round(2000 * r, 6),
            "lift_mm": round(1000 * (d - FRONT), 6),
            "centre": project(scene, (x, d, z)),
            "vertices": [
                project(scene, (x + dx * r, d, z + dz * r))
                for dx, dz in ((1, 1), (-1, 1), (-1, -1), (1, -1))
            ],
        }
    return record


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    inputs = build()
    inspect = "inspect" in sys.argv
    only = set(sys.argv[sys.argv.index("--") + 1 :]) if "--" in sys.argv else set()
    for params in VIEWS:
        name = params[0]
        if only and not inspect and "all" not in only and name not in only:
            continue
        result = view(*inputs, *params)
        points = [p for m in result["ink"].values() for p in m["vertices"]]
        bounds = [(min(axis), max(axis)) for axis in zip(*points, strict=True)]
        print(name, "ink bounds", bounds, flush=True)
        if not all(0 < a < b < 1 for a, b in bounds):
            raise ValueError("Card beyond the frame.")
        if inspect:
            continue
        path = OUT / f"{name}.png"
        if path.exists():
            raise FileExistsError(path)
        render(inputs[0], path)
        (OUT / f"{name}.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
