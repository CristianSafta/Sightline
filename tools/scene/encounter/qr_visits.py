"""Render three fixed-camera visits with physical QR cards on the shelf."""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORK = ROOT / ".local/qr-films"
OUT = ROOT / "demo/encounters/qr"
FPS = 12
CARDS = {"TL": (0.64, 1.61), "TR": (-0.14, 1.61), "BR": (-0.14, 1.23), "BL": (0.64, 1.23)}
LENS = 55


def look(slot):
    return [("look" + slot, i) for i in range(0, 36, 2)]


def reach(slot, stop, pause, release=True):
    # The IK path is sampled from a 24 Hz rig. Each branch meets at rest.
    up = [("reach" + slot, i) for i in range(0, stop + 1, 2)]
    return up + [up[-1]] * pause + (up[-2::-1] if release else [])


def films():
    rest = [("reachA", 0)] * 7
    return {
        "berry-return": look("A") + reach("A", 56, 12) + rest + reach("B", 34, 7) + rest,
        "apple-return": look("B") + reach("A", 18, 5) + rest + reach("B", 56, 16) + rest,
        "berry-hold": look("B") + reach("B", 34, 10) + rest + reach("A", 56, 16, False),
    }


def render_frames(preview):
    sys.path.insert(0, str(HERE.parent / "customer"))
    os.environ["CUSTOMER_ASSETS"] = str(ROOT / ".local/art-subtle")
    import blender

    scene, actor, cans = blender.setup()
    import bpy
    import marker_render
    import render
    import rig
    from mathutils import Vector

    camera = scene.camera
    camera.location = (-1.10, 1.98, 1.79)
    camera.rotation_euler = (
        (Vector((0.54, 0.07, 1.41)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    camera.data.lens = LENS
    scene.render.threads = 6
    scene.cycles.samples = 4
    scene.cycles.filter_width = 0.85
    marker_render.SIDE = 0.156
    marker_render.FRONT = 0.056
    for key, (x, z) in CARDS.items():
        marker_render.mount(key, x, z)
    bpy.context.view_layer.update()
    WORK.mkdir(exist_ok=True, parents=True)
    marks = [render.project(scene, (x, marker_render.FRONT, z)) for x, z in CARDS.values()]
    (WORK / "projection.json").write_text(json.dumps(marks))
    sequence = [("lookA", 0), ("lookB", 0), ("reachB", 56), ("reachA", 34)]
    if not preview:
        sequence += [pose for film in films().values() for pose in film]
    unique = list(dict.fromkeys(sequence))
    for n, (part, index) in enumerate(unique, 1):
        path = WORK / f"{part}-{index}.png"
        if not path.exists():
            print(f"Rendering {n}/{len(unique)} {path.name}", flush=True)
            rig.pose(actor, cans, part, index)
            render.render(scene, WORK / "current.png")
            (WORK / "current.png").replace(path)


def encode(names=()):
    import av
    from PIL import Image

    OUT.mkdir(exist_ok=True, parents=True)
    for name, poses in films().items():
        if names and name not in names:
            continue
        if not all((WORK / f"{part}-{index}.png").exists() for part, index in poses):
            raise RuntimeError(f"Render all poses for {name} before encoding.")
        with av.open(str(OUT / (name + ".mp4")), "w", options={"movflags": "+faststart"}) as movie:
            stream = movie.add_stream("libx264", rate=FPS)
            stream.codec_context.width, stream.codec_context.height = 1280, 720
            stream.codec_context.pix_fmt = "yuv420p"
            stream.codec_context.options = {"crf": "16", "preset": "medium", "threads": "4"}
            for i, (part, index) in enumerate(poses):
                with Image.open(WORK / f"{part}-{index}.png") as image:
                    frame = av.VideoFrame.from_image(image)
                frame.pts = i
                movie.mux(stream.encode(frame))
            movie.mux(stream.encode(None))
        print(name, len(poses), "frames")


if __name__ == "__main__":
    if sys.argv[1:2] == ["encode"]:
        encode(sys.argv[2:])
    elif sys.argv[-1] in ("preview", "render"):
        render_frames(sys.argv[-1] == "preview")
    else:
        raise SystemExit("Use Blender for preview or render, then Python for encode.")
