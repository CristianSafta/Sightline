# /// script
# requires-python = ">=3.12"
# dependencies = ["imageio-ffmpeg==0.8.2", "resvg-py==0.6.0"]
# ///
"""Build the steady-head film independently of the paired shelf demos."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import design
from design import DEMO, FPS, NAMES, ROOT

WORK = ROOT / ".local" / "art-subtle"
DEST = DEMO / "subtle"
# Front surfaces of two bottles and two cartons in the original refrigerator, in metres.
# The separate rig audit intersects the actual merchandise meshes to check these values.
POINTS = {
    "A2": (-0.067, -0.020098, 1.501),
    "B2": (-0.039, -0.014950, 1.317),
    "B3": (-0.441, -0.015008, 1.317),
    "A3": (-0.480, -0.016047, 1.501),
}
# Half-open source frame ranges. Leave 12 frames for each change of target.
HOLDS = [("A2", 0, 24), ("B2", 36, 84), ("B3", 96, 144), ("A3", 156, 204), ("A2", 216, 240)]
COUNT = HOLDS[-1][2]
MIDPOINTS = range(FPS // 4, COUNT, FPS // 2)
ORIGINAL_PLATE = "bad6d905d188bed29fced692afbb085ac60923aa68e0bf2e46c49250f7c02dba"


def labels():
    result = []
    previous = 0
    for zone, start, end in HOLDS:
        if start > previous:
            result.append(
                dict(start_ms=previous * 1000 // FPS, end_ms=start * 1000 // FPS, zone="unknown")
            )
        result.append(dict(start_ms=start * 1000 // FPS, end_ms=end * 1000 // FPS, zone=zone))
        previous = end
    return result


def metadata(corners, head):
    return {
        "title": "Chilled drinks · Steady head",
        "duration_ms": COUNT * 1000 // FPS,
        "layout": {"corners": corners, "head": head, "rows": 2, "cols": 3, "names": NAMES},
        "labels": labels(),
    }


def prepare():
    # Bind the build helpers to a private cache before importing them. Never write to
    # the paired render cache, even when an asset is missing or needs to be fetched.
    original = design.CACHE
    design.CACHE = WORK
    import build

    WORK.mkdir(parents=True, exist_ok=True)
    for _, filename, expected in build.FILES:
        src = original / Path(filename).name
        dest = WORK / src.name
        if not dest.is_file() and src.is_file() and build.digest(src) == expected:
            shutil.copyfile(src, dest)
    build.assets()
    build.artwork.build()
    plate = original / "plate.png"
    return plate if plate.is_file() and build.digest(plate) == ORIGINAL_PLATE else WORK / "plate.png"


def encode(plate, frames):
    from movie import ffmpeg, install

    original = json.loads((DEMO / "scene.json").read_text(encoding="utf-8"))["layout"]
    rendered = json.loads((WORK / "scene.json").read_text(encoding="utf-8"))
    if metadata(original["corners"], rendered["layout"]["head"]) != rendered:
        raise ValueError("Camera or labels do not match the steady-head film")
    if original["names"] != NAMES:
        raise ValueError("Product names differ from the original shelf")
    for frame in range(COUNT):
        if not (frames / f"{frame:04d}.png").is_file():
            raise ValueError(f"Missing foreground frame {frame}")
    staged = WORK / "scene.mp4"
    ffmpeg(
        "-loop",
        1,
        "-framerate",
        FPS,
        "-i",
        plate,
        "-framerate",
        FPS,
        "-i",
        frames / "%04d.png",
        "-filter_complex",
        "[0:v][1:v]overlay=0:0:format=rgb:alpha=straight:shortest=1,"
        "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
        "-an",
        "-frames:v",
        COUNT,
        "-c:v",
        "libx264",
        "-g",
        FPS,
        "-crf",
        14,
        "-preset",
        "medium",
        "-threads",
        3,
        "-colorspace",
        "bt709",
        "-color_trc",
        "bt709",
        "-color_primaries",
        "bt709",
        "-movflags",
        "+faststart",
        staged,
    )
    DEST.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(DEMO / "empty.webp", WORK / "empty.webp")
    for file in ("scene.mp4", "empty.webp", "scene.json"):
        install(WORK / file, DEST / file)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    windows = Path("C:/Program Files/Blender Foundation/Blender 5.2/blender.exe")
    parser.add_argument(
        "--blender", default=shutil.which("blender") or (windows if windows.is_file() else None)
    )
    parser.add_argument("--threads", type=int, default=4)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check-rig", action="store_true", help="Audit the entire animation without rendering"
    )
    mode.add_argument("--preview", action="store_true", help="Render one still for each target")
    mode.add_argument("--resume", action="store_true", help="Reuse completed renders of this revision")
    args = parser.parse_args()
    if not args.blender or args.threads < 1:
        parser.error("Set --blender to the Blender executable and use at least one thread")
    plate = prepare()
    source = Path(__file__).resolve().parent
    worker = source / "subtle_rig.py"

    def run(*arguments):
        subprocess.run(
            [
                args.blender,
                "-b",
                "-t",
                str(args.threads),
                "--factory-startup",
                "--disable-autoexec",
                "--python-exit-code",
                "1",
                "-P",
                worker,
                "--",
                *arguments,
            ],
            check=True,
        )

    run("check")
    if args.check_rig:
        return
    if not plate.is_file():
        run("plate")
    files = [
        source / f"{name}.py" for name in ("actor", "design", "render", "shelf", "subtle", "subtle_rig")
    ]
    revision = hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()
    frames = WORK / "frames" / revision
    if args.preview:
        from movie import ffmpeg

        run("preview", revision)
        for zone, start, _ in HOLDS[:4]:
            ffmpeg(
                "-i",
                plate,
                "-i",
                frames / f"{start + FPS // 4:04d}.png",
                "-filter_complex",
                "[0:v][1:v]overlay=0:0:format=rgb:alpha=straight",
                "-frames:v",
                1,
                WORK / f"{zone}.png",
            )
        return
    run("resume" if args.resume else "render", revision)
    encode(plate, frames)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    main()
