"""Headless Blender entry point. Invoke through run.py."""

import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True


def main():
    stage = sys.argv[sys.argv.index("--") + 1]
    output = Path(os.environ["TRANSFER_OUTPUT"])
    assets = Path(os.environ["TRANSFER_ASSETS"])
    source = Path(__file__).resolve().parent
    sys.path[:0] = [str(source), str(source.parent / "reach"), str(source.parent)]

    import bpy
    import transfer_io as io

    if bpy.app.version[:2] != (5, 2):
        raise ValueError("Use Blender 5.2 for this calibrated scene")
    io.check_assets(assets)
    if os.name == "posix" and hasattr(os, "nice"):
        os.nice(5)

    # The original helpers capture the cache path at import time. Bind the
    # caller's verified read-only cache before any rig or shelf imports.
    import subtle

    subtle.WORK = assets
    import reach
    import shelf

    if reach.sr.WORK != assets or shelf.CACHE != assets:
        raise ValueError("Asset binding failed")

    import fixture
    import frames
    import geometry
    import validation

    scene = fixture.initialize()
    fixture.fixture(scene)
    actor = fixture.TransferReader()
    can = fixture.make_can()
    reach.update()
    if stage == "check":
        data = geometry.measure(scene, actor, can)
        reports = validation.reports(data)
        reports["ui.json"] = frames.coordinate_guide(scene, data)
        reports["AB_checks.json"] = data
        for name, document in reports.items():
            io.write_json(output / name, document)
        io.write_json(output / "inputs.json", io.inputs(output))
        print("Checked", len(data["rows"]), "poses and all four routes", flush=True)
    elif stage == "render":
        frames.run(scene, actor, can, output)
    elif stage == "variants":
        import variants

        variants.run(scene, actor, can, output)
    else:
        raise ValueError(stage)


if __name__ == "__main__":
    main()
