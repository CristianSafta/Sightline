"""Check the measured customer scene or publish lossless 24 fps segments."""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
LOCAL = HERE.parents[2] / ".local"
sys.path.insert(0, str(HERE.parent / "transfer"))
from events import branches  # noqa: E402
from pairing import positions, video_digests  # noqa: E402
from publish import canonical, pins, source_map  # noqa: E402
from timing import controls  # noqa: E402
from transfer_io import check_assets, check_png, read, write_json  # noqa: E402
from verify_customer import need, study  # noqa: E402


def executable(option):
    binary = option or os.environ.get("BLENDER") or shutil.which("blender")
    if not binary and os.name == "nt":
        binary = Path(os.environ["ProgramFiles"]) / "Blender Foundation/Blender 5.2/blender.exe"
    if not binary:
        raise ValueError("Specify the Blender 5.2 executable with --blender.")
    path = Path(shutil.which(str(binary)) or binary).expanduser().resolve(strict=True)
    need(path.is_file(), "Expected a Blender executable")
    return str(path)


def launch(stage, args):
    scratch = args.output / "scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, CUSTOMER_OUTPUT=str(args.output), CUSTOMER_ASSETS=str(args.assets))
    for key in (
        "TMP",
        "TEMP",
        "TMPDIR",
        "BLENDER_USER_RESOURCES",
        "PYTHONPYCACHEPREFIX",
        "XDG_CACHE_HOME",
    ):
        env[key] = str(scratch)
    for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        env[key] = "4"
    command = [
        executable(args.blender),
        "-b",
        "--factory-startup",
        "--disable-autoexec",
        "-t",
        "4",
        "--python-exit-code",
        "1",
        "-P",
        str(HERE / "blender.py"),
        "--",
        stage,
    ]
    kwargs = {}
    if os.name == "nt":
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
        kwargs = dict(
            startupinfo=startup,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    print("Starting", stage, "in", args.output, flush=True)
    with (scratch / (stage + ".log")).open("w") as f:
        subprocess.run(
            command, stdout=f, stderr=subprocess.STDOUT, env=env, cwd=args.output, check=True, **kwargs
        )


def inspect(output, geometry_only=False, *, rgb_hashes=None):
    data = read(output / "geometry.json")
    result = study(data)
    need(read(output / "tails.json") == controls(), "Controls differ")
    groups = source_map(data["frames"])
    result["unique_poses"] = len(groups)
    result.update(positions(data))
    if geometry_only:
        return result
    proof = read(output / "manifest.json")
    spec = proof["spec"]
    need(spec["source"] == pins(), "Changed inputs")
    need(spec["geometry"] == hashlib.sha256(canonical(data)).hexdigest(), "Changed geometry")
    need(
        spec["size"] == [1280, 720]
        and spec["fps"] == 24
        and spec["seed"] == 417
        and spec["engine"] == "CYCLES"
        and spec["samples"] == 6,
        "Unexpected rendering settings",
    )
    need(proof["complete"] and spec["poses"] == len(groups), "Incomplete recording")
    need(read(output / "events.json") == branches(data), "Different branch events")
    registry = proof["files"]
    need(set(registry) == set(data["frames"]), "Missing source frame")
    for group in groups:
        expected = registry[group[0]]["sha256"]
        for key in group:
            entry = registry[key]
            need(
                entry["source"] == group[0] and entry["sha256"] == expected == check_png(output / key),
                "Different image at " + key,
            )
    result["ordered_png_hashes_sha256"] = video_digests(proof)
    from pixels import report

    result["decoded"] = report(output, data, groups, rgb_hashes=rgb_hashes)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("preview", "check", "render", "verify", "measurements"))
    parser.add_argument("--blender")
    parser.add_argument("--assets", default=LOCAL / "art-subtle", type=Path)
    parser.add_argument("--output", default=LOCAL / "customer-render", type=Path)
    args = parser.parse_args()
    args.assets = args.assets.expanduser().resolve()
    output = args.output = args.output.expanduser().resolve()
    if args.stage in ("verify", "measurements"):
        print(inspect(output, args.stage == "measurements"))
        return
    need(
        not output.is_relative_to(args.assets) and not output.is_relative_to(HERE.parent),
        "Keep output separate from source and assets",
    )
    check_assets(args.assets)
    if args.stage == "preview":
        launch("preview", args)
        return
    if args.stage == "check" or not (output / "geometry.json").exists():
        if (output / "manifest.json").exists():
            parser.error("Choose a fresh output folder for a new geometry run.")
        launch("check", args)
    print(inspect(output, True), flush=True)
    write_json(output / "events.json", branches(read(output / "geometry.json")))
    if args.stage == "render":
        launch("render", args)
        audit = inspect(output)
        write_json(output / "verification.json", audit)
        print(audit)


if __name__ == "__main__":
    main()
