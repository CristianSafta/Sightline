"""Blender entry point for previewing and measuring the shopper study."""

import os
import sys
from pathlib import Path
from time import perf_counter

sys.dont_write_bytecode = True


def setup():
    source = Path(__file__).resolve().parent
    scene = source.parent
    sys.path[:0] = [str(source), str(scene / "transfer"), str(scene / "reach"), str(scene)]
    import bpy
    import transfer_io as io

    assets = Path(os.environ["CUSTOMER_ASSETS"])
    if bpy.app.version[:2] != (5, 2):
        raise RuntimeError("Use Blender 5.2")
    io.check_assets(assets)
    import subtle

    subtle.WORK = assets
    import rig

    if rig.r.sr.WORK != assets or rig.shelf.CACHE != assets:
        raise ValueError("Unbound assets")
    return rig.initialize()


def measure_all(output, scene, actor, cans):
    import measure
    import rig
    import timing
    import transfer_io as io

    audit = measure.Audit(scene, actor, cans)
    start = perf_counter()
    memo = {}
    frames = {}
    for name, total in timing.SECTIONS.items():
        for i in range(total):
            key = timing.file(name, i)
            command = timing.segment(name, i)
            signature = tuple(command.items())
            if signature in memo:
                frames[key] = memo[signature]
                continue
            row = audit.inspect(*rig.pose(actor, cans, name, i))
            memo[signature] = row
            frames[key] = row
            if i % 10 == 0:
                print(f"Measured {name} F{i} in {perf_counter() - start:.1f}s", flush=True)
    payload = dict(
        fps=timing.FPS,
        size=[scene.render.resolution_x, scene.render.resolution_y],
        lens_mm=scene.camera.data.lens,
        camera_m=rig.r.vec(scene.camera.location),
        camera_matrix=audit.matrix.tolist(),
        openings=audit.openings,
        frames=frames,
    )
    io.write_json(output / "geometry.json", payload)
    io.write_json(output / "tails.json", timing.controls())
    print("Checked", len(frames), "frames", flush=True)


def main():
    stage = sys.argv[sys.argv.index("--") + 1]
    output = Path(os.environ["CUSTOMER_OUTPUT"])
    scene, actor, cans = setup()
    import render
    import rig

    if stage == "check":
        measure_all(output, scene, actor, cans)
    elif stage == "render":
        import publish

        publish.play(output, scene, actor, cans)
    elif stage == "preview":
        folder = output / "preview"
        folder.mkdir(exist_ok=True)
        for section, i in (
            ("lookA", 12),
            ("lookB", 12),
            ("reachA", 19),
            ("reachB", 19),
            ("reachA", 56),
            ("reachB", 56),
            ("lookB", 29),
            ("reachB", 0),
        ):
            before = perf_counter()
            rig.pose(actor, cans, section, i)
            render.render(scene, folder / f"{section}-{i:04d}.png")
            print(f"Sample {section} {i} {perf_counter() - before:.2f}s", flush=True)
    else:
        raise ValueError(stage)


if __name__ == "__main__":
    main()
