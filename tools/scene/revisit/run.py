"""Render or verify five synthetic shelf inspections, independently of the transfer trials."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

if __package__:
    from .views import ASSETS, CAMERAS, CASES, HERE, QUALITY, SAMPLES, SCENE, SIZE, WORK, expected
else:
    from views import ASSETS, CAMERAS, CASES, HERE, QUALITY, SAMPLES, SCENE, SIZE, WORK, expected

OUTPUT = WORK / "output"
BUNDLED = SCENE.parents[1] / "demo" / "revisit"


def default_input():
    return OUTPUT if (OUTPUT / "manifest.json").is_file() else BUNDLED


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def source_sha256(path):
    """Keep source pins invariant across Windows checkouts and LF-normalized releases."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def asset_pins():
    # The only font and the 21 texture maps. No character files are needed.
    pins = read(SCENE / "transfer" / "assets.json")
    return {name: sha for name, sha in pins.items() if name.endswith((".ttf", ".png"))}


def check_assets(folder):
    for name, sha in asset_pins().items():
        if not (folder / name).is_file() or sha256(folder / name) != sha:
            raise ValueError(f"Missing or changed shelf asset: {name}")


def project(camera, point):
    """Independent pinhole projection, matching Blender's horizontal sensor fit."""
    eye = np.array(camera["eye_m"])
    forward = np.array(camera["aim_m"]) - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0, 0, 1])
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    delta = np.array(point) - eye
    focal = SIZE[0] * camera["lens_mm"] / 36
    xy = np.array(SIZE) / 2 + focal * np.array([right @ delta, down @ delta]) / (forward @ delta)
    return xy.round().astype(int).tolist()


def geometry(view):
    # World points measured in the original transfer fixture, in metres.
    camera = CAMERAS[view]
    bases = {"A": 1.432, "B": 1.242}
    return {
        "target_px": {tag: project(camera, (0.4, -0.046, z + 0.0745)) for tag, z in bases.items()},
        "marker_px": {tag: project(camera, (0.235, 0.0455, z - 0.011)) for tag, z in bases.items()},
    }


def check_report(report):
    if report["assets"] != sorted(asset_pins()):
        raise ValueError("Unexpected artwork loaded by Blender")
    for key, (view, _) in CASES.items():
        if report["geometry"][key] != geometry(view):
            raise ValueError(f"Projection mismatch at {key}")


def manifest(folder, version):
    if not version.startswith("5.2."):
        raise ValueError("Expected a Blender 5.2 build")
    views = {}
    for key, (view, slot) in CASES.items():
        path = folder / f"{key}.webp"
        views[key] = {
            "file": path.name,
            "sha256": sha256(path),
            "bytes": path.stat().st_size,
            "camera": view,
            **geometry(view),
            "expected": expected(slot),
        }
    sources = (
        "design.py",
        "render.py",
        "shelf.py",
        "subtle.py",
        "subtle_rig.py",
        "actor.py",
        "reach/reach.py",
        "transfer/hand.py",
        "transfer/fixture.py",
        "transfer/motion.py",
        "revisit/views.py",
        "revisit/worker.py",
    )
    return {
        "schema": "sightline.synthetic-revisit.v1",
        "synthetic": True,
        "size": list(SIZE),
        "axis": "origin at top left, x right, y down",
        "cameras": CAMERAS,
        "sensor_width_mm": 36,
        "views": views,
        "render": {
            "blender": version,
            "engine": "Cycles CPU",
            "threads": 2,
            "samples": SAMPLES,
            "seed": 417,
            "webp_quality": QUALITY,
        },
        "asset_sha256": asset_pins(),
        "source_sha256": {name: source_sha256(SCENE / name) for name in sources},
    }


def verify(folder=None):
    """Read-only verification needs the source tree, but no Blender or art cache."""
    folder = default_input() if folder is None else Path(folder)
    data = read(folder / "manifest.json")
    if data != manifest(folder, data["render"]["blender"]):
        raise ValueError("Manifest, source, or file mismatch")
    files = data["views"].values()
    if len({row["sha256"] for row in files}) != len(CASES):
        raise ValueError("Duplicate inspection image")
    for row in files:
        with Image.open(folder / row["file"]) as image:
            if (image.format, image.mode, image.size, image.n_frames) != ("WEBP", "RGB", SIZE, 1):
                raise ValueError(f"Unexpected image format: {row['file']}")
            rgb = np.asarray(image, dtype=np.int16)
        # Decode the published bytes and catch reversed or swapped outputs, even
        # if the file hashes were recomputed. Only a fixture regression check.
        for tag, (x, y) in row["target_px"].items():
            r, g, b = rgb[y - 45 : y + 45, x - 20 : x + 20].transpose(2, 0, 1)
            berry = ((r > g + 65) & (b > g + 8)).mean()
            sign = ((g > r + 30) & (g > b + 4)).mean()
            state = "berry" if berry > 0.35 else "unknown" if sign > 0.25 else "empty"
            if state != row["expected"][tag]:
                raise ValueError(f"Unexpected pixels at {row['file']} slot {tag}: {state}")
        # A matching can position alone would miss an accidental camera swap.
        for tag, (x, y) in row["marker_px"].items():
            r, g, b = rgb[y - 16 : y + 16, x - 26 : x + 26].transpose(2, 0, 1)
            green = ((g > r + 16) & (g > b + 3) & (g < 140)).mean()
            cream = ((r > 150) & (g > 150) & (b > 130)).mean()
            if green < 0.5 or cream < 0.1:
                raise ValueError(f"Missing printed marker at {row['file']} slot {tag}")
    return data


def launch(stage, assets, binary, check):
    env = dict(os.environ, REVISIT_STAGE=str(stage), REVISIT_ASSETS=str(assets))
    for var in (
        "TEMP",
        "TMP",
        "TMPDIR",
        "BLENDER_USER_RESOURCES",
        "PYTHONPYCACHEPREFIX",
        "XDG_CACHE_HOME",
    ):
        env[var] = str(stage)
    for var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        env[var] = "2"
    binary = binary or os.environ.get("BLENDER") or shutil.which("blender")
    if os.name == "nt":
        binary = (
            binary or Path(os.environ["ProgramFiles"]) / "Blender Foundation/Blender 5.2/blender.exe"
        )
        command = [
            shutil.which("pwsh") or "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-File",
            HERE / "blender.ps1",
            "-Blender",
            binary,
        ]
        if check:
            command.append("-Check")
    else:
        command = [
            binary or "blender",
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "2",
            "--python-exit-code",
            "1",
            "-P",
            HERE / "worker.py",
            "--",
        ]
        if check:
            command.append("--check")
    subprocess.run(command, cwd=stage, env=env, check=True)
    report = read(stage / "render.json")
    check_report(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "build", "verify"))
    parser.add_argument("--assets", type=Path, default=ASSETS)
    parser.add_argument("--blender", help="Path to Blender 5.2")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.action == "verify":
        files = verify(args.output)["views"].values()
        print(
            f"Verified {len(files)} synthetic shelf views, {sum(row['bytes'] for row in files):,} bytes."
        )
        return
    output = (args.output or OUTPUT).resolve()
    if not output.is_relative_to(WORK) or output.is_relative_to(args.assets.resolve()):
        parser.error(f"Render in a separate folder under {WORK}")
    check_assets(args.assets)
    WORK.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORK, prefix="stage-") as temp:
        stage = Path(temp)
        report = launch(stage, args.assets.resolve(), args.blender, args.action == "check")
        if args.action == "check":
            print("Checked both markers, can positions, neighboring products and sign coverage.")
            return
        data = manifest(stage, report["blender"])
        (stage / "manifest.json").write_bytes((json.dumps(data, indent=2) + "\n").encode())
        verify(stage)
        output.mkdir(parents=True, exist_ok=True)
        for name in [*(entry["file"] for entry in data["views"].values()), "manifest.json"]:
            (stage / name).replace(output / name)
        print(f"Published {output}")


if __name__ == "__main__":
    main()
