"""Headless entry point, using the existing private asset cache read-only."""

import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
OUT = HERE.parents[2] / ".local" / "reach-render"
(OUT / "scratch").mkdir(parents=True, exist_ok=True)

import reach as r  # noqa: E402
import render  # noqa: E402

# The six Microsoft Rocketbox file digests are pinned in tools/scene/build.py.
# Check the existing local copies without invoking the downloading builder.
ASSETS = {
    "Female_Adult_11_facial.fbx": "7ddb77aedb39fa1dd17dc3b5beffaf260769f39cbace52e9e6cc62cd93ee1af9",
    "f011_body_color.tga": "e9797c77c32009ba0485aa351876063daa0e88250fba4884377faf8cea1d5eb6",
    "f011_body_normal.tga": "f767de8eca7b7e0b25cd8d5869398678e4fd2cef9cd764267ec631221922d3e4",
    "f011_head_color.tga": "f2439ebb800708c467f3cf0147568d3e9c3c61ac76977363fc992d16e8b38efe",
    "f011_head_normal.tga": "3271569db6b47df4d388d92cd622ab194a84f222109b4910e5376c72b12d328a",
    "f011_opacity_color.tga": "07d5e246c49b95a15c336e4135d1d9a5cebfe2e3cb68b6041346ddf8c61b12f0",
}


def initialize():
    scene = render.setup(False)
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    scene.cycles.device = "CPU"
    scene.cycles.seed = 731
    scene.cycles.use_animated_seed = False
    scene.cycles.samples = 4
    for name, expected in ASSETS.items():
        with (r.sr.WORK / name).open("rb") as file:
            actual = hashlib.file_digest(file, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"Changed local source {name}")
    return scene, r.ReachReader()


def main():
    mode = sys.argv[sys.argv.index("--") + 1]
    scene, reader = initialize()
    if mode == "check":
        from checks import audit

        observations = audit(scene, reader)
        (OUT / "measurements.json").write_text(
            json.dumps(observations, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        return
    if mode != "preview":
        raise ValueError(mode)
    # Following the original paired film, composite the moving foreground
    # onto the cached full-resolution master plate in the launcher.
    scene.render.film_transparent = True
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    scene.render.border_max_x = 0.55
    for head in r.POSES:
        reader.look(head)
        for arm in r.ARMS:
            reader.reach(arm)
            print(f"Rendering {head} head, {arm} arm", flush=True)
            render.render(scene, OUT / "scratch" / f"{head}_{arm}.png")


if __name__ == "__main__":
    main()
