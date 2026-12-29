# /// script
# requires-python = ">=3.12"
# dependencies = ["imageio-ffmpeg==0.8.2", "resvg-py==0.6.0"]
# ///
"""Rebuild the optional animated lab scene. The web application does not need Blender."""

import argparse
import hashlib
import shutil
import subprocess
from pathlib import Path
from urllib.request import urlopen

import artwork
import movie
from design import CACHE

ROCKET = (
    "https://raw.githubusercontent.com/microsoft/Microsoft-Rocketbox/"
    "0943055db6ec570bcef9f2c8b41c9e5467c808f9/Assets/Avatars/Adults/Female_Adult_11/"
)
FONTS = "https://raw.githubusercontent.com/google/fonts/ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9/ofl/"
FILES = (
    (
        ROCKET,
        "Export/Female_Adult_11_facial.fbx",
        "7ddb77aedb39fa1dd17dc3b5beffaf260769f39cbace52e9e6cc62cd93ee1af9",
    ),
    (
        ROCKET,
        "Textures/f011_body_color.tga",
        "e9797c77c32009ba0485aa351876063daa0e88250fba4884377faf8cea1d5eb6",
    ),
    (
        ROCKET,
        "Textures/f011_body_normal.tga",
        "f767de8eca7b7e0b25cd8d5869398678e4fd2cef9cd764267ec631221922d3e4",
    ),
    (
        ROCKET,
        "Textures/f011_head_color.tga",
        "f2439ebb800708c467f3cf0147568d3e9c3c61ac76977363fc992d16e8b38efe",
    ),
    (
        ROCKET,
        "Textures/f011_head_normal.tga",
        "3271569db6b47df4d388d92cd622ab194a84f222109b4910e5376c72b12d328a",
    ),
    (
        ROCKET,
        "Textures/f011_opacity_color.tga",
        "07d5e246c49b95a15c336e4135d1d9a5cebfe2e3cb68b6041346ddf8c61b12f0",
    ),
    (
        FONTS,
        "anton/Anton-Regular.ttf",
        "a4ba3a92350ebb031da0cb47630ac49eb265082ca1bc0450442f4a83ab947cab",
    ),
    (
        FONTS,
        "barlowcondensed/BarlowCondensed-Bold.ttf",
        "e476562ec9c1e16cf16475895b511f08c804f438cc9a9f80a44ea50a0eeb5b65",
    ),
    (
        FONTS,
        "barlowcondensed/BarlowCondensed-Medium.ttf",
        "262bd143292ce479ee0cd09a42b47ab173fca8e9c6eb5ed0b5c8a845bc371d17",
    ),
    (
        FONTS,
        "dmserifdisplay/DMSerifDisplay-Regular.ttf",
        "8cc3643535edf039aa5d95440a8542735e9197e4f4b8d9303e980fefbf5ab616",
    ),
)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def assets():
    CACHE.mkdir(exist_ok=True, parents=True)
    for base, name, expected in FILES:
        path = CACHE / Path(name).name
        if path.is_file() and digest(path) == expected:
            continue
        tmp = path.with_suffix(".partial")
        print(f"Downloading {path.name}", flush=True)
        with urlopen(base + name, timeout=60) as data, tmp.open("wb") as out:
            shutil.copyfileobj(data, out)
        if digest(tmp) != expected:
            raise ValueError(f"Checksum mismatch on {path.name}")
        tmp.replace(path)


def main():
    default = shutil.which("blender")
    windows = Path("C:/Program Files/Blender Foundation/Blender 5.2/blender.exe")
    if not default and windows.is_file():
        default = str(windows)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default=default, help="Path to the Blender 5.2 executable")
    parser.add_argument("--threads", type=int, default=4, help="Maximum CPU render threads")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--resume", action="store_true", help="Reuse completed frames from this script version"
    )
    mode.add_argument(
        "--preview", action="store_true", help="Render selected poses for a quick visual check"
    )
    mode.add_argument(
        "--check-rig", action="store_true", help="Check eye rays at each hold without rendering"
    )
    args = parser.parse_args()
    if not args.blender or args.threads < 1:
        parser.error("Set --blender to the Blender executable and use at least one thread")
    assets()
    cmd = [
        args.blender,
        "-b",
        "-t",
        str(args.threads),
        "--factory-startup",
        "--disable-autoexec",
        "--python-exit-code",
        "1",
        "-P",
        str(Path(__file__).with_name("render.py")),
        "--",
    ]
    if args.check_rig:
        subprocess.run([*cmd, "check-rig"], check=True)
        return
    artwork.build()
    if args.preview:
        subprocess.run([*cmd, "inspect", "quick", "0", "144", "246", "375"], check=True)
        return
    # Keep partial frames from each revision in a separate directory.
    files = sorted(Path(__file__).parent.glob("*.py"))
    version = hashlib.sha256("".join(digest(f) for f in files).encode()).hexdigest()
    render_args = ["animate", f"revision={version}"]
    if args.resume:
        render_args.append("resume")
    subprocess.run([*cmd, "plate"], check=True)
    subprocess.run([*cmd, "plate", "rotation"], check=True)
    subprocess.run([*cmd, *render_args], check=True)
    movie.export_pair(base=CACHE / "frames" / version)


if __name__ == "__main__":
    main()
