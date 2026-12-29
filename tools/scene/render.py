"""Headless Blender pipeline. See docs/scene.md for the build command."""

import json
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from design import AIM, BAY, CACHE, CAMERA, DURATION, FPS, LENS_MM, PITCH, TOP, intervals, metadata
from shelf import key_lights, obj, refrigerator, rgb


def setup(preview):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.render.fps = FPS
    scene.render.resolution_x, scene.render.resolution_y = (1280, 720)
    scene.render.resolution_percentage = 70 if preview else 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.use_persistent_data = True
    scene.render.image_settings.compression = 12
    scene.cycles.samples = 4 if preview else 48
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.transparent_max_bounces = 14
    scene.cycles.glossy_bounces = 2
    scene.cycles.sample_clamp_indirect = 4
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -0.67
    scene.world = bpy.data.worlds.new("Ambient")
    scene.world.color = rgb("adafbd")
    cam = obj("Aisle", bpy.data.cameras.new("Fixed view"), CAMERA)
    cam.rotation_euler = (Vector(AIM) - Vector(CAMERA)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = LENS_MM
    cam.data.clip_start = 0.05
    scene.camera = cam
    key_lights()
    bpy.context.view_layer.update()
    return scene


def project(scene, point):
    uv = world_to_camera_view(scene, scene.camera, Vector(point))
    return [round(float(uv.x), 6), round(1 - float(uv.y), 6)]


def corners(scene):
    return [
        project(scene, (x, 0.015, z))
        for x, z in (
            (BAY * 0.5, TOP),
            (-BAY * 0.5, TOP),
            (-BAY * 0.5, TOP - 4 * PITCH),
            (BAY * 0.5, TOP - 4 * PITCH),
        )
    ]


def render(scene, path):
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def check_rig(scene, shopper):
    """Intersect animated eye axes with the physical display or phone plane."""
    from actor import SCREEN_SIZE, SCREEN_Y

    counts = {"shelf": 0, "phone": 0, "transition": 0}
    schedule = intervals()
    heads = []
    for frame in range(round(FPS * DURATION)):
        ms = frame * 1000 / FPS
        zone = next(s["zone"] for s in schedule if s["start_ms"] <= ms < s["end_ms"])
        shopper.pose(frame / FPS)
        if frame % (FPS // 2) == FPS // 4:
            head = shopper.head_box(lambda p: project(scene, p))
            heads.append({"frame": frame, "t_ms": round(ms), "head": head})
        if zone == "unknown":
            counts["transition"] += 1
            continue
        for eye in ("LEye", "REye"):
            origin = shopper.position(eye)
            bone = shopper.bones["Bip01 " + eye]
            world = (shopper.rig.matrix_world @ bone.matrix).to_quaternion()
            direction = world @ shopper.rest[eye].inverted() @ Vector((0, -1, 0))
            plane = 0.015  # front of the price rail used for the camera calibration
            if zone == "off":
                local = shopper.phone.matrix_world.inverted()
                origin = local @ origin
                direction = local.to_quaternion() @ direction
                plane = SCREEN_Y
            distance = (plane - origin.y) / direction.y
            hit = origin + direction * distance
            if zone == "off":
                inside = abs(hit.x) < SCREEN_SIZE[0] / 2 and abs(hit.z) < SCREEN_SIZE[2] / 2
            else:
                col = (0.5 - hit.x / BAY) * 3
                row = (TOP - hit.z) / (2 * PITCH)
                x, y = int(zone[1]) - 1, "AB".index(zone[0])
                inside = x <= col < x + 1 and y <= row < y + 1
            if distance <= 0 or not inside:
                raise ValueError(f"Frame {frame}, {eye} misses {zone} at {hit}")
        counts["phone" if zone == "off" else "shelf"] += 1
    (CACHE / "head_truth.json").write_text(json.dumps(heads, indent=2) + "\n", encoding="utf-8")
    print("Rig check passed for both eyes. Frame counts", counts)


def animate(scene, shopper, args):
    # Keep the entire moving silhouette plus padding. Render the fixed bay
    # once at higher sample density so unchanging surfaces do not flicker.
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    scene.render.border_max_x = 0.55
    scene.cycles.samples = 20
    out = CACHE / "frames"
    for arg in args:
        if arg.startswith("revision="):
            revision = arg.split("=", 1)[1]
            if len(revision) != 64 or not all(c in "abcdef0123456789" for c in revision):
                raise ValueError("Invalid render revision")
            out = out / revision
    out.mkdir(exist_ok=True, parents=True)
    shopper.pose(0.0)
    head = shopper.head_box(lambda p: project(scene, p))
    (CACHE / "scene.json").write_text(
        json.dumps(metadata(corners(scene), head), indent=2) + "\n", encoding="utf-8"
    )
    count = round(FPS * DURATION)
    midpoint = range(FPS // 4, count, FPS // 2)
    frames = [int(x) for x in args if x.isdigit()] or list(dict.fromkeys([0, *midpoint, *range(count)]))
    for position, frame in enumerate(frames, start=1):
        path = out / f"{frame:04d}.png"
        if "resume" in args and path.exists():
            continue
        shopper.pose(frame / FPS)
        # Rename only after a complete frame. An interrupted run can resume.
        temp = out / "progress.png"
        render(scene, temp)
        temp.replace(path)
        print(
            f"Rendered {position}/{len(frames)} requested poses through source index {frame}", flush=True
        )


def main():
    args = sys.argv[sys.argv.index("--") + 1 :]
    preview = "quick" in args
    scene = setup(preview)
    print("CORNERS", corners(scene))
    rotated = "rotation" in args
    if "plate" in args:
        refrigerator(rotated)
        stem = "plate_rotation" if rotated else "plate"
        render(scene, CACHE / (f"{stem}_preview.png" if preview else f"{stem}.png"))
        return
    if "inspect" in args:
        refrigerator(rotated)
    else:
        scene.render.film_transparent = True
    from actor import Shopper

    shopper = Shopper()
    if "check-rig" in args:
        check_rig(scene, shopper)
        return
    if "animate" in args:
        animate(scene, shopper, args)
        return
    for frame in [int(x) for x in args if x.isdigit()] or [0]:
        shopper.pose(frame / FPS)
        print("HEAD", frame, shopper.head_box(lambda p: project(scene, p)))
        print("PHONE", frame, tuple(shopper.phone.location), project(scene, shopper.phone.location))
        render(scene, CACHE / f"peek_{frame}.png")


if __name__ == "__main__":
    main()
