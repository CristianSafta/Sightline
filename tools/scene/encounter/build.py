"""Build the matched 12-second shopper clips, or verify them without Blender."""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import encode
import reference
import staging as s
import verify

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def launch(stage, args):
    if not args.blender:
        raise ValueError("Use --blender to select Blender 5.2.")
    temp = args.output / "scratch"
    temp.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.endswith(("_KEY", "_TOKEN", "_SECRET"))}
    env.update(CUSTOMER_ASSETS=str(args.assets), CUSTOMER_OUTPUT=str(args.output))
    for key in (
        "TMP",
        "TEMP",
        "TMPDIR",
        "BLENDER_USER_RESOURCES",
        "PYTHONPYCACHEPREFIX",
        "XDG_CACHE_HOME",
    ):
        env[key] = str(temp)
    for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        env[key] = "2"
    command = [
        args.blender,
        "-b",
        "--factory-startup",
        "--disable-autoexec",
        "-t",
        "4",
        "--python-exit-code",
        "1",
        "-P",
        str(HERE / "shoot.py"),
        "--",
        stage,
    ]
    flags = (
        subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS if os.name == "nt" else 0
    )
    with (temp / f"{stage}.log").open("w") as log:
        subprocess.run(
            command,
            cwd=args.output,
            env=env,
            creationflags=flags,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
        )


def measurements(args):
    sys.path[:0] = [str(HERE.parent / "customer"), str(HERE.parent / "transfer")]
    import publish
    import transfer_io as io

    base = io.read(args.source / "geometry.json")
    prior = io.read(args.source / "manifest.json")
    verify.require(
        prior["complete"] and prior["spec"]["source"] == publish.pins(), "Rebuild source scene"
    )
    verify.require(
        prior["spec"]["geometry"] == hashlib.sha256(publish.canonical(base)).hexdigest(),
        "Source geometry changed",
    )
    extra = io.read(args.output / "checks.json")
    verify.require(set(extra) == {s.key("carry", i) for i in s.extras()}, "Missing extra pose")
    rows = base["frames"] | extra
    films = {}
    for film in s.FILMS:
        ordered = [rows[s.key(film, i)] for i in range(s.N_FRAMES)]
        reference.evidence(film, ordered)
        print(film, verify.geometry(film, ordered), flush=True)
        films[film] = ordered
    verify.require(films["carry"][: s.FORK] == films["release"][: s.FORK], "Different starting poses")
    return films, prior


def produce(args, films, prior):
    import transfer_io as io

    extra = io.read(args.output / "registry.json")
    verify.require(extra["spec"]["checks"] == io.digest(args.output / "checks.json"), "Stale poses")
    verify.require(extra["spec"]["assets"] == prior["spec"]["assets"], "Different art")
    paths = {}
    for film in s.FILMS:
        for i in range(s.N_FRAMES):
            key = s.key(film, i)
            if key in paths:
                continue
            folder, registry = (args.output, extra) if s.new_pose(film, i) else (args.source, prior)
            verify.require(io.resume(folder / key, registry["files"], key), f"Missing or changed {key}")
            paths[key] = folder / key
    # Keep the current release untouched until the pair decodes and matches.
    ready = args.output / "publication"
    ready.mkdir(exist_ok=True)
    for film, (video, manifest) in s.FILMS.items():
        frames = [paths[s.key(film, i)] for i in range(s.N_FRAMES)]
        encode.encode(frames, ready / video)
        io.write_json(ready / manifest, reference.script(film, films[film], io.digest(ready / video)))
    print(encode.verify(ready))
    args.dest.mkdir(parents=True, exist_ok=True)
    for files in s.FILMS.values():
        for name in files:
            path = args.dest / name
            pending = path.with_name(name + ".pending")
            shutil.copyfile(ready / name, pending)
            pending.replace(path)


def main():
    blender = os.environ.get("BLENDER") or shutil.which("blender")
    if os.name == "nt" and not blender:
        blender = str(Path(os.environ["ProgramFiles"]) / "Blender Foundation/Blender 5.2/blender.exe")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("verify", "check", "measurements", "render", "publish"))
    cli.add_argument("--blender", default=blender)
    cli.add_argument("--assets", type=Path, default=ROOT / ".local/art-subtle")
    cli.add_argument("--source", type=Path, default=ROOT / ".local/customer-render")
    cli.add_argument("--output", type=Path, default=ROOT / ".local/scene")
    cli.add_argument("--dest", type=Path, default=ROOT / "demo/encounters")
    args = cli.parse_args()
    if args.stage == "verify":
        print(encode.verify(args.dest))
        return
    args.output = args.output.resolve()
    args.assets = args.assets.resolve()
    args.source = args.source.resolve()
    if args.stage == "check":
        launch("check", args)
    films, prior = measurements(args)
    if args.stage == "render":
        launch("render", args)
    if args.stage == "publish":
        produce(args, films, prior)


if __name__ == "__main__":
    main()
