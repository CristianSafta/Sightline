# /// script
# requires-python = ">=3.12"
# dependencies = ["imageio-ffmpeg==0.8.2", "resvg-py==0.6.0"]
# ///
"""Build a separate pupil-calibrated revision of both 20-second films."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import design
from design import CACHE as ORIGINAL_CACHE
from design import DEMO as ORIGINAL
from design import ROOT

WORK = ROOT / ".local" / "art-v2"
DEST = ROOT / ".local" / "v2" / "demo"
STAGE = WORK / "encoded"
ARCHIVE = WORK / "original"
PLATES = {
    "plate.png": "bad6d905d188bed29fced692afbb085ac60923aa68e0bf2e46c49250f7c02dba",
    "plate_rotation.png": "42c083b59f4c437e02a277066b3145b034811554dbb790aa1da12d5409b67d15",
}
FOLDERS = ("", "rotation")
MEDIA = ("scene.mp4", "scene.json", "empty.webp")
SOURCE = Path(__file__).resolve().parent


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fingerprints(directory):
    return {
        (Path(folder) / name).as_posix(): digest(directory / folder / name)
        for folder in FOLDERS
        for name in MEDIA
    }


def original_pair(directory):
    """The bundled demo can already be calibrated. Only compare against a separate archive."""
    if directory is None and not ARCHIVE.is_dir():
        return None
    path = (directory or ARCHIVE).resolve()
    if path in (DEST.resolve(), STAGE.resolve()):
        raise ValueError("The comparison pair must be separate from the new renders")
    return path


def revision():
    # Only the rendering dependencies can invalidate cached foreground frames.
    sources = ("actor", "build", "design", "render", "shelf", "revision_rig")
    keys = [digest(SOURCE / f"{name}.py") for name in sources]
    return hashlib.sha256("".join(keys).encode()).hexdigest()


def prepare():
    # Original inputs remain read-only. Bind all helpers to private locations
    # before they import their module-level cache and output paths.
    design.CACHE = WORK
    design.DEMO = STAGE
    import build

    if (build.CACHE, build.artwork.CACHE, build.movie.CACHE, build.movie.DEMO) != (
        WORK,
        WORK,
        WORK,
        STAGE,
    ):
        raise RuntimeError("Run the revision builder as a standalone script")
    WORK.mkdir(exist_ok=True, parents=True)
    for _, filename, expected in build.FILES:
        source = ORIGINAL_CACHE / Path(filename).name
        path = WORK / source.name
        if not path.is_file() and source.is_file() and digest(source) == expected:
            shutil.copyfile(source, path)
    build.assets()
    for name, expected in PLATES.items():
        path, source = WORK / name, ORIGINAL_CACHE / name
        if source.is_file() and digest(source) == expected:
            if not path.is_file() or digest(path) != expected:
                shutil.copyfile(source, path)
    return build


def encode(movie, key, archive, inputs):
    """Reuse the original paired encoder and retain the exact first-frame selection."""
    templates = archive or ORIGINAL
    initial = json.loads((WORK / "scene.json").read_text(encoding="utf-8"))
    source = json.loads((templates / "scene.json").read_text(encoding="utf-8"))
    changed = initial["layout"]["head"]
    first = source["layout"]["head"]
    if (
        max(abs(a - b) * size for a, b, size in zip(first, changed, (1280, 720, 1280, 720), strict=True))
        > 0.05
    ):
        raise ValueError("Original first-frame head selection has moved")
    initial["layout"]["head"] = first
    if initial != source:
        raise ValueError("Original camera or schedule has changed")
    shutil.copyfile(templates / "scene.json", WORK / "scene.json")
    for folder in FOLDERS:
        movie.movie(base=WORK / "frames" / key, rotated=bool(folder))
        candidate = STAGE / folder / "scene.json"
        reference = templates / folder / "scene.json"
        if json.loads(candidate.read_bytes()) != json.loads(reference.read_bytes()):
            raise ValueError(f"Revised schedule differs from {reference}")
        # Preserve the exact reference files, including original line endings.
        for name in ("scene.json", "empty.webp"):
            shutil.copyfile(templates / folder / name, STAGE / folder / name)
    if inputs != fingerprints(templates):
        raise ValueError("Master inputs changed during rendering")
    hashes = fingerprints(STAGE)
    for name, value in hashes.items():
        if name.endswith(".mp4"):
            if archive and value == inputs[name]:
                raise ValueError(f"Archive already contains the revised film: {name}")
        elif value != inputs[name]:
            raise ValueError(f"Reference file changed: {name}")
    manifest = {
        "foreground_revision": key,
        "shelf_plates": {name: digest(WORK / name) for name in PLATES},
        "original": inputs if archive else None,
        "revised": hashes,
    }
    for folder in FOLDERS:
        (DEST / folder).mkdir(exist_ok=True, parents=True)
        for name in MEDIA:
            movie.install(STAGE / folder / name, DEST / folder / name)
    if fingerprints(DEST) != hashes:
        raise ValueError("Release hashes changed during staging")
    (WORK / "hashes.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2), flush=True)


def main():
    windows = Path("C:/Program Files/Blender Foundation/Blender 5.2/blender.exe")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--blender", default=shutil.which("blender") or (windows if windows.is_file() else None)
    )
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument(
        "--original-demo", type=Path, help="Optional archive of both films before pupil calibration"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check-rig", action="store_true", help="Audit the original and corrected geometry"
    )
    mode.add_argument("--preview", action="store_true", help="Render four full-resolution poses")
    mode.add_argument(
        "--resume", action="store_true", help="Reuse frames with matching rendering sources"
    )
    args = parser.parse_args()
    if not args.blender or args.threads < 1:
        parser.error("Set --blender to the Blender executable and use at least one thread")
    archive = original_pair(args.original_demo)
    inputs = fingerprints(archive or ORIGINAL)
    build = prepare()
    key = revision()

    def run(*arguments):
        flags = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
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
                SOURCE / "revision_rig.py",
                "--",
                *arguments,
            ],
            check=True,
            creationflags=flags,
        )

    run("check")
    if args.check_rig:
        return
    missing = [name for name in PLATES if not (WORK / name).is_file()]
    if missing:
        build.artwork.build()
        for name in missing:
            run("plate", name)
    if args.preview:
        frames = (18, 239, 246, 390)
        run("animate", f"revision={key}", "resume", *map(str, frames))
        for frame in frames:
            build.movie.ffmpeg(
                "-i",
                WORK / "plate.png",
                "-i",
                WORK / "frames" / key / f"{frame:04d}.png",
                "-filter_complex",
                "[0:v][1:v]overlay=0:0:format=rgb:alpha=straight",
                "-frames:v",
                1,
                WORK / f"preview_{frame}.png",
            )
        return
    print(f"Foreground revision {key}", flush=True)
    run("animate", f"revision={key}", *(["resume"] if args.resume else []))
    if revision() != key:
        raise ValueError("Foreground sources changed during rendering. Resume with the current version.")
    encode(build.movie, key, archive, inputs)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    main()
