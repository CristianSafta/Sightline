"""Measure, render and check the independent eye, head and hand stills."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

if __package__:
    from . import glance_plan as plan
else:
    import glance_plan as plan


def executable(option):
    command = option or os.environ.get("BLENDER") or shutil.which("blender")
    if not command and os.name == "nt":
        command = Path(os.environ["ProgramFiles"]) / "Blender Foundation/Blender 5.2/blender.exe"
    if not command:
        raise ValueError("Set --blender to a Blender 5.2 executable.")
    return str(Path(shutil.which(str(command)) or command).expanduser().resolve(strict=True))


def launch(stage, args):
    # Isolate the renderer from the current scene, user add-ons and project cache.
    scratch = args.output / "scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("OPENAI_", "SIGHTLINE_", "BLENDER_"))
    }
    env.update(CUSTOMER_ASSETS=str(args.assets))
    for name in (
        "TMP",
        "TEMP",
        "TMPDIR",
        "BLENDER_USER_RESOURCES",
        "PYTHONPYCACHEPREFIX",
        "XDG_CACHE_HOME",
    ):
        env[name] = str(scratch)
    for name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        env[name] = "3"
    command = [
        executable(args.blender),
        "-b",
        "--factory-startup",
        "--disable-autoexec",
        "-t",
        "3",
        "--python-exit-code",
        "1",
        "-P",
        str(plan.HERE / "worker.py"),
        "--",
        stage,
        str(args.output),
    ]
    log = scratch / (stage + ".log")
    print(f"Starting {stage}. Log at {log}", flush=True)
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with log.open("wb") as out:
        job = subprocess.run(
            command, stdout=out, stderr=subprocess.STDOUT, cwd=scratch, env=env, creationflags=flags
        )
    if job.returncode:
        print(log.read_text(encoding="utf-8", errors="replace")[-2200:], file=sys.stderr)
        raise RuntimeError(f"Blender exited with status {job.returncode}. See {log}")


def main():
    local = plan.ROOT / ".local"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage", choices=("check", "preview", "render", "measurements", "collect", "verify")
    )
    parser.add_argument("--blender")
    parser.add_argument("--assets", type=Path, default=local / "art-subtle")
    parser.add_argument("--output", type=Path, default=local / "glance-render")
    args = parser.parse_args()
    output = args.output = args.output.expanduser().resolve()
    args.assets = args.assets.expanduser().resolve()
    if args.stage == "verify":
        if __package__:
            from .glance_proof import examine
        else:
            from glance_proof import examine
        print(examine(output / "audit.json", output / "frames"))
        return
    if any(
        output.is_relative_to(p) or p.is_relative_to(output)
        for p in (args.assets, plan.SCENE, plan.HERE, local / "customer-render")
    ):
        parser.error("Choose a fresh work folder away from shared scripts, assets and prior renders.")
    geometry = output / "geometry.json"
    if output.exists() and not geometry.is_file() and any(p.name != "scratch" for p in output.iterdir()):
        parser.error("Choose a fresh or existing glance work folder.")
    if geometry.is_file() and json.loads(geometry.read_bytes()).get("schema") != plan.SCHEMA:
        parser.error("The work folder belongs to another experiment.")
    if args.stage in ("collect", "measurements") and not geometry.is_file():
        parser.error("This stage requires measured geometry in the work folder.")
    if not geometry.is_file() or args.stage == "check":
        if (output / "files.json").is_file() or (output / "frames").exists():
            parser.error("Choose a new work folder to remeasure source geometry.")
        launch("check", args)
    document = json.loads(geometry.read_bytes())
    if document["spec"]["source"] != plan.source_hashes():
        parser.error("Source changed. Choose a fresh work folder.")
    if __package__:
        from .glance_audit import geometry_checks
    else:
        from glance_audit import geometry_checks
    print(geometry_checks(document), flush=True)
    if args.stage in ("preview", "render"):
        launch(args.stage, args)
    if args.stage in ("render", "collect"):
        if __package__:
            from .glance_pixels import record
        else:
            from glance_pixels import record
        print(record(output, document))


if __name__ == "__main__":
    main()
