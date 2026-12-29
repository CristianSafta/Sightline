"""Build or verify the two-slot transfer using only the existing pinned art cache."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
for variable in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[variable] = "2"

import transfer_io as io  # noqa: E402

DEFAULT = io.SCENE.parents[1] / ".local"


def executable(value):
    binary = value or os.environ.get("BLENDER") or shutil.which("blender")
    if not binary and os.name == "nt" and "ProgramFiles" in os.environ:
        binary = Path(os.environ["ProgramFiles"]) / "Blender Foundation" / "Blender 5.2" / "blender.exe"
    if not binary:
        raise ValueError("Pass --blender pointing to a local Blender 5.2 executable")
    path = Path(shutil.which(str(binary)) or binary).expanduser().resolve(strict=True)
    if not path.is_file():
        raise ValueError(f"Expected a Blender executable, got {path}")
    return str(path)


def launch(stage, options):
    output = options.output
    scratch = output / "scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TRANSFER_OUTPUT=str(output), TRANSFER_ASSETS=str(options.assets))
    for key in (
        "TMP",
        "TEMP",
        "TMPDIR",
        "BLENDER_USER_RESOURCES",
        "PYTHONPYCACHEPREFIX",
        "XDG_CACHE_HOME",
    ):
        env[key] = str(scratch)
    binary = executable(options.blender)
    if os.name == "nt":
        shell = shutil.which("pwsh") or shutil.which("powershell")
        if not shell:
            raise ValueError("PowerShell is required by the hidden Windows launcher")
        command = [
            shell,
            "-NoProfile",
            "-NonInteractive",
            "-File",
            io.SOURCE / "blender.ps1",
            "-Blender",
            binary,
            "-Stage",
            stage,
        ]
    else:
        command = [
            binary,
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "2",
            "--python-exit-code",
            "1",
            "-P",
            io.SOURCE / "worker.py",
            "--",
            stage,
        ]
    print(f"Blender {stage} in {output}", flush=True)
    subprocess.run(command, cwd=output, env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("assets", "check", "render", "variants", "all", "verify"))
    parser.add_argument("--output", type=Path, default=DEFAULT / "transfer-render")
    parser.add_argument("--assets", type=Path, default=DEFAULT / "art-subtle")
    parser.add_argument("--blender", help="Blender executable, defaults to BLENDER or blender on PATH")
    options = parser.parse_args()
    output = options.output = options.output.expanduser().resolve()
    options.assets = options.assets.expanduser().resolve()
    print(f"Verified {len(io.check_assets(options.assets))} pinned inputs.")
    if options.stage == "assets":
        return

    import inspect_run

    if options.stage == "verify":
        inspect_run.verify(output, options.assets)
        return
    if output.is_relative_to(options.assets) or output.is_relative_to(io.SCENE):
        parser.error("Keep generated output separate from the asset cache and scene source")
    inputs = output / "inputs.json"
    if not inputs.exists() and (output / "manifest.json").exists():
        parser.error(
            "The output contains a recording from a different builder. Use verify or a new folder."
        )
    if options.stage == "variants" and not (output / "manifest.json").exists():
        parser.error("Render the Berry sequence before rendering variants")
    if options.stage == "check" or not inputs.exists():
        if (output / "manifest.json").exists():
            parser.error("A render already exists. Verify it or check geometry in a fresh folder.")
        launch("check", options)
    if io.read(inputs) != io.inputs(output):
        raise ValueError("Source or measurements changed. Repeat check in a fresh output folder.")
    data = inspect_run.check_metadata(output)
    if options.stage == "check":
        return
    if options.stage in ("render", "all"):
        launch("render", options)
    report = inspect_run.check_frames(output, data)
    io.write_json(output / "render_checks.json", report)
    if options.stage in ("variants", "all"):
        launch("variants", options)
        proof = inspect_run.check_variants(output, options.assets, data)
        io.write_json(output / "variant" / "proof.json", proof)


if __name__ == "__main__":
    main()
