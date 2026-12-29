"""Render removable registration cards on the existing shelf. Invoked by markers.py."""

import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from design import BAY, DEMO, PITCH, ROOT, TOP
from render import corners, project, render, setup
from shelf import box, geometry, material, obj, refrigerator

WORK = ROOT / ".local" / "marker-art"
ART = ROOT / ".local" / "marker-input"
SIDE = 0.174  # 29 modules of 6 mm, including the white margin
FRONT = 0.015
CARDS = {
    "TL": (BAY / 2, TOP),
    "TR": (-BAY / 2, TOP),
    "BR": (-BAY / 2, TOP - 4 * PITCH),
    "BL": (BAY / 2, TOP - 4 * PITCH),
}


def recess(rails, x, z):
    # The decorative mouldings project up to 25 mm in front of the rail plane.
    # Recess just those fittings behind a tight, temporary square cassette.
    trim = box((SIDE + 0.010, 0.084, SIDE + 0.010), (x, 0.05, z), material("252931"))
    trim.hide_render = True
    for fitting, bounds in rails:
        if (
            max(v.y for v in bounds) > 0.008
            and min(v.x for v in bounds) < x + SIDE / 2 + 0.005
            and max(v.x for v in bounds) > x - SIDE / 2 - 0.005
            and min(v.z for v in bounds) < z + SIDE / 2 + 0.005
            and max(v.z for v in bounds) > z - SIDE / 2 - 0.005
        ):
            modifier = fitting.modifiers.new("Registration cassette", "BOOLEAN")
            modifier.operation = "DIFFERENCE"
            modifier.solver = "EXACT"
            modifier.object = trim


def print_surface(key):
    matte = bpy.data.materials.new("Cardstock " + key)
    matte.use_nodes = True
    tree = matte.node_tree
    shader = tree.nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = 1.0
    shader.inputs["Specular IOR Level"].default_value = 0.0
    texture = tree.nodes.new("ShaderNodeTexImage")
    texture.image = bpy.data.images.load(str(ART / (key + ".png")), check_existing=True)
    texture.interpolation = "Closest"
    texture.extension = "EXTEND"
    tree.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
    return matte


def mount(key, x, z):
    edge = SIDE * 0.5
    frame = material("233242", 0.42, 0.17)
    steel = material("b8c6cd", 0.31, 0.7)
    box((SIDE + 0.006, 0.006, SIDE + 0.006), (x, FRONT - 0.0035, z), frame, 0.0015)
    # At +Y the viewer sees decreasing X from left to right and +Z upward.
    face = geometry(
        "Removable target " + key,
        [(a * edge, 0, b * edge) for a, b in ((1, -1), (-1, -1), (-1, 1), (1, 1))],
        [(0, 1, 2, 3)],
        [print_surface(key)],
        [0],
        [[(0, 0), (1, 0), (1, 1), (0, 1)]],
    )
    obj("Registration " + key, face, (x, FRONT, z))
    for sign in (-1, 1):
        clip = x + sign * (edge + 0.004)
        box((0.014, 0.014, 0.016), (clip, FRONT + 0.001, z), steel, 0.0016)
        box((0.008, 0.0018, 0.010), (clip, FRONT + 0.008, z), frame, 0.0008)


def main():
    scene = setup(False)
    refrigerator()
    bpy.context.view_layer.update()
    rails = [
        (fitting, [fitting.matrix_world @ Vector(v) for v in fitting.bound_box])
        for fitting in scene.objects
        if fitting.type == "MESH" and fitting.name.startswith("Fitting")
    ]
    source = json.loads((DEMO / "scene.json").read_text(encoding="utf-8-sig"))
    if corners(scene) != source["layout"]["corners"]:
        raise ValueError("The render camera and demo grid differ.")
    records = {}
    for key, (x, z) in CARDS.items():
        recess(rails, x, z)
        mount(key, x, z)
        records[key] = {
            "centre": project(scene, (x, FRONT, z)),
            "ink_corners": [
                project(scene, (x + dx * 0.063, FRONT, z + dz * 0.063))
                for dx, dz in ((1, 1), (-1, 1), (-1, -1), (1, -1))
            ],
        }
    if [entry["centre"] for entry in records.values()] != corners(scene):
        raise ValueError("Targets must be centered exactly at the unmodified shelf corners.")
    preview = "preview" in sys.argv
    scene.cycles.samples = 6 if preview else 24
    # Restrict the filter footprint so the 2-pixel modules stay distinguishable.
    scene.cycles.filter_width = 0.85
    scene.render.image_settings.color_mode = "RGB"
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "projection.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    render(scene, WORK / ("preview.png" if preview else "setup.png"))


if __name__ == "__main__":
    main()
