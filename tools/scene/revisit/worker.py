"""Blender-only worker. Build the shelf and can without instantiating a shopper."""

import json
import os
import sys
from itertools import product
from math import pi, radians
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

# Import in the same order as the transfer fixture to bind its cache before use.
# ruff: noqa: E402
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import views

sys.path[:0] = [str(views.SCENE / part) for part in ("transfer", "reach", "")]
import subtle

subtle.WORK = Path(os.environ["REVISIT_ASSETS"])
import fixture
import motion
import reach
import render
import shelf


def hang_sign():
    """Two rail clips support an opaque printed board in front of the openings."""
    green = shelf.material("156051", 0.37)
    cream = shelf.material("fff0d7", 0.6, glow=0.04)
    gold = shelf.material("eead49", 0.52, glow=0.02)
    steel = shelf.material("96a6aa", 0.25, 0.67)
    x = 0.39
    for offset in (-0.032, 0.032):
        shelf.box((0.016, 0.040, 0.010), (x + offset, 0.039, 1.610), steel, 0.002)
        shelf.box((0.016, 0.006, 0.044), (x + offset, 0.0565, 1.591), steel, 0.001)
    shelf.box((0.195, 0.007, 0.337), (x, 0.063, 1.41), green, 0.003, name="Sign board")
    shelf.box((0.179, 0.001, 0.319), (x, 0.0668, 1.41), cream, 0.0003, name="Sign border")
    shelf.box((0.176, 0.001, 0.316), (x, 0.0674, 1.41), green, 0.0003, name="Sign face")
    for text, height, size, ink in (
        ("ICE", 1.505, 0.096, cream),
        ("COLD", 1.425, 0.099, gold),
        ("DRINKS", 1.36, 0.075, cream),
    ):
        data = bpy.data.curves.new("Print", "FONT")
        data.body = text
        data.font = bpy.data.fonts.load(
            str(subtle.WORK / "BarlowCondensed-Bold.ttf"), check_existing=True
        )
        data.size = size
        data.align_x = data.align_y = "CENTER"
        data.materials.append(ink)
        tag = shelf.obj("Sign text", data, (x, 0.0682, height))
        tag.rotation_euler = (pi / 2, 0, pi)
    for offset, width in ((0, 0.05), (0.008, 0.033), (-0.008, 0.033)):
        shelf.box((width, 0.001, 0.002), (x, 0.0682, 1.298 + offset), gold, name="Sign rule")


def check_visibility(scene, observed):
    """Check both seats, both cards and the flanking merchandise against actual meshes."""
    camera = scene.camera
    deps = bpy.context.evaluated_depsgraph_get()

    def pixel(point):
        uv = world_to_camera_view(scene, camera, Vector(point))
        if uv.z <= 0 or not (0.01 < uv.x < 0.99 and 0.01 < uv.y < 0.99):
            raise ValueError(f"Outside inspection view: {point}")
        return [round(uv.x * views.SIZE[0]), round((1 - uv.y) * views.SIZE[1])]

    def first(point):
        pixel(point)
        ray = Vector(point) - camera.location
        hit, _, _, _, obj, _ = scene.ray_cast(deps, camera.location, ray.normalized())
        if not hit:
            raise ValueError(f"Missed shelf at {point}")
        return obj.name

    for tag, base in zip("AB", motion.BASE_Z, strict=True):
        # Sample the centre and four corners of the printed card, away from its bevel.
        for dx, dz in [(0, 0), *product((-0.030, 0.030), (-0.019, 0.019))]:
            name = first((0.235 + dx, 0.0465, base - 0.011 + dz))
            if name not in (f"Marker face {tag}", f"Bay label {tag}"):
                raise ValueError(f"Card {tag} hidden by {name}")
        for x in (0.61, 0.19):
            neighbor = first((x, -0.046, base + 0.075))
            if not neighbor.startswith("Bottle" if tag == "A" else "Dairy carton"):
                raise ValueError(f"Missing neighboring stock at {tag}, x={x}: {neighbor}")
        # The central label and body probes must all agree, including on the empty seat.
        for dx, dz in product((-0.018, 0, 0.018), (0.025, 0.05, 0.0745, 0.10, 0.125)):
            name = first((motion.SLOT_X + dx, motion.SEATED, base + dz))
            if observed is None:
                valid = name.startswith("Sign ")
            elif observed == tag:
                valid = name == "Transfer can"
            else:
                valid = name in (f"Back {tag}", f"Seat {tag}")
            if not valid:
                raise ValueError(f"Unexpected object {name} at {tag}, {dx}, {dz} for {observed}")
        if observed is None:
            # The opaque rectangular board must also cover the entire bounding box
            # of a 61 mm × 149 mm seated can in *either* opening.
            for dx, dy, dz in product((-0.0305, 0.0305), (-0.0305, 0.0305), (0, 0.149)):
                if not first((motion.SLOT_X + dx, motion.SEATED + dy, base + dz)).startswith("Sign "):
                    raise ValueError(f"Exposed can silhouette at {tag}")
    return {
        "target_px": {
            tag: pixel((motion.SLOT_X, motion.SEATED, z + 0.0745))
            for tag, z in zip("AB", motion.BASE_Z, strict=True)
        },
        "marker_px": {tag: pixel(scene.objects[f"Marker face {tag}"].location) for tag in "AB"},
    }


def main():
    if bpy.app.version[:2] != (5, 2) or shelf.CACHE != subtle.WORK:
        raise ValueError("Expected Blender 5.2 and the pinned transfer art cache")
    if os.name == "posix":
        os.nice(5)
    scene = fixture.initialize()
    fixture.fixture(scene)
    can = fixture.make_can()
    scene.render.resolution_x, scene.render.resolution_y = views.SIZE
    scene.render.image_settings.file_format = "WEBP"
    scene.render.image_settings.quality = views.QUALITY
    scene.cycles.samples = views.SAMPLES
    camera = scene.camera
    camera.data.sensor_width = 36
    output = Path.cwd()
    report = {"blender": bpy.app.version_string, "geometry": {}}
    for key, (view, observed) in views.CASES.items():
        spec = views.CAMERAS[view]
        camera.location = spec["eye_m"]
        camera.rotation_euler = (
            (Vector(spec["aim_m"]) - camera.location).to_track_quat("-Z", "Y").to_euler()
        )
        camera.data.lens = spec["lens_mm"]
        # The hidden object in the last render is a staging choice, never an answer.
        pose = motion.sample(0 if observed == "A" else motion.LAST)
        can.location = pose["can"]
        can.rotation_euler.z = radians(pose["spin"])
        if observed is None:
            hang_sign()
        reach.update()
        report["geometry"][key] = check_visibility(scene, observed)
        print(key, report["geometry"][key], flush=True)
        if "--check" not in sys.argv:
            render.render(scene, output / f"{key}.webp")
    if any(obj.type == "ARMATURE" for obj in scene.objects):
        raise ValueError("Unexpected character rig")
    report["assets"] = sorted(
        {
            Path(data.filepath).name
            for data in (*bpy.data.images, *bpy.data.fonts)
            if data.filepath and data.filepath != "<builtin>"
        }
    )
    (output / "render.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
