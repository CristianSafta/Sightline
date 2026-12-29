"""Compose the locked camera, moving foreground and matching reference layout."""

import filecmp
import json
import shutil
import subprocess

from design import CACHE, DEMO, DURATION, FPS, metadata
from imageio_ffmpeg import get_ffmpeg_exe


def ffmpeg(*args):
    subprocess.run(
        [
            get_ffmpeg_exe(),
            "-v",
            "error",
            "-nostdin",
            "-y",
            "-threads",
            "2",
            "-filter_complex_threads",
            "2",
            *map(str, args),
        ],
        check=True,
    )


def plate(rotated):
    return CACHE / ("plate_rotation.png" if rotated else "plate.png")


def folder(rotated):
    directory = DEMO / "rotation" if rotated else DEMO
    directory.mkdir(exist_ok=True, parents=True)
    return directory


def install(staged, target):
    """Keep partial renders out of the demo directory served by the app."""
    if not target.exists() or not filecmp.cmp(staged, target, shallow=False):
        staged.replace(target)


def empty(rotated=False):
    temp = plate(rotated).with_suffix(".webp")
    ffmpeg(
        "-i",
        plate(rotated),
        "-frames:v",
        1,
        "-c:v",
        "libwebp",
        "-quality",
        96,
        temp,
    )
    install(temp, folder(rotated) / "empty.webp")


def still(frame, rotated=False):
    name = "rotation" if rotated else "final"
    ffmpeg(
        "-i",
        plate(rotated),
        "-i",
        CACHE / "frames" / f"{frame:04d}.png",
        "-filter_complex",
        "[0:v][1:v]overlay=0:0:format=rgb:alpha=straight",
        "-frames:v",
        1,
        CACHE / f"{name}_{frame}.png",
    )


def write_layout(rotated):
    initial = json.loads((CACHE / "scene.json").read_text(encoding="utf-8"))
    layout = initial["layout"]
    out = metadata(layout["corners"], layout["head"], rotated)
    if initial["labels"] != out["labels"]:
        raise ValueError("The animation and reference schedule were generated from different revisions.")
    temp = plate(rotated).with_suffix(".json")
    temp.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    install(temp, folder(rotated) / "scene.json")


def movie(preview=False, base=CACHE / "frames", rotated=False):
    n = round(DURATION * FPS)
    dest = folder(rotated) / "scene.mp4"
    hz = FPS
    if preview:
        # Exact 500 ms interval midpoints for checking camera registration.
        dest = CACHE / ("preview_rotation.mp4" if rotated else "preview.mp4")
        hz = 2
        midpoints = range(FPS // 4, n, FPS // 2)
        src = base
        base = CACHE / "midpoints"
        base.mkdir(exist_ok=True)
        for i, j in enumerate(midpoints):
            shutil.copyfile(src / f"{j:04d}.png", base / f"{i:04d}.png")
    else:
        for i in range(n):
            if not (base / f"{i:04d}.png").is_file():
                raise RuntimeError(f"Missing frame {i}. Resume the foreground render.")
    encoded = CACHE / ("encoded_rotation.mp4" if rotated else "encoded.mp4")
    ffmpeg(
        "-loop",
        "1",
        "-framerate",
        hz,
        "-i",
        plate(rotated),
        "-framerate",
        hz,
        "-i",
        base / "%04d.png",
        "-filter_complex",
        "[0:v][1:v]overlay=0:0:format=rgb:alpha=straight:shortest=1,"
        "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
        "-an",
        "-t",
        DURATION,
        "-c:v",
        "libx264",
        # Frequent random access points keep evidence scrubbing responsive.
        "-g",
        hz,
        "-crf",
        16,
        "-preset",
        "medium",
        "-pix_fmt",
        "yuv420p",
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
        encoded,
    )
    install(encoded, dest)
    if not preview:
        write_layout(rotated)


def export_pair(base=CACHE / "frames"):
    for rotated in (False, True):
        empty(rotated)
        movie(base=base, rotated=rotated)


if __name__ == "__main__":
    export_pair()
