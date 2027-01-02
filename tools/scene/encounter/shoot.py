"""Blender worker. Extend the original, measured two-can scene in three dimensions."""

import os
import sys
from math import radians
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "customer")]

import blender  # noqa: E402
import staging  # noqa: E402


def pose(actor, cans, frame):
    import motion
    import numpy as np
    import rig
    import timing
    from mathutils import Vector

    section, step = staging.command("carry", frame)
    cmd = timing.segment(section, step)
    cmd["blink"] = staging.blink(frame)
    if frame <= 45:
        cmd["weight"] = 1.0
    slot = cmd["slot"]
    arm = rig.arm_controls(cmd["step"], slot)
    spin = arm["spin"]
    for name, can in cans.items():
        p = motion.sample(cmd["step"] if name == slot else 0, name + name)
        if slot == name and (91 <= frame <= 139 or frame >= 252):
            keys = staging.INSPECT if slot == "A" else staging.CARRY
            x, y, z, beta, pole, drift = staging.move(keys, frame)
            p["can"] = np.array([x, y, z])
            p["beta"] = beta
            p["pole"] = pole
            p["spin"] = spin = motion.SPIN - beta
            arm, cmd["drift"] = p, drift
        can.location = Vector(p["can"])
        can.rotation_euler.z = radians(p["spin"])
    rig.r.update()
    stats = actor.arm(arm)
    target = actor.aim(cans, slot, cmd["weight"], cmd["blink"], cmd["drift"])
    return cmd, stats, target, spin


def shot(audit, actor, cans, frame):
    import geometry
    import numpy as np

    cmd, stats, target, spin = pose(actor, cans, frame)
    row = audit.inspect(cmd, stats, target)
    # The original contact sampler uses the stock can's spin. Re-sample
    # the rotated mesh at its actual facet angles during the new motions.
    slot = cmd["slot"]
    can, state = cans[slot], row["drinks"][slot]
    if spin != state["spin_deg"]:
        mesh = geometry.tree(geometry.sequence(can), geometry.tri_faces(can.data).tolist())
        state["surface_gaps_mm"] = audit.person.contacts(np.asarray(can.location), mesh, spin)
        state["spin_deg"] = spin
    return row


def shoot(folder, scene, actor, cans, stage):
    import bpy
    import measure
    import render
    import transfer_io as io

    if stage == "check":
        audit = measure.Audit(scene, actor, cans)
        rows = {}
        priority = (106, 126, 271, 287)
        for f in dict.fromkeys((*priority, *staging.extras())):
            row = shot(audit, actor, cans, f)
            rows[staging.key("carry", f)] = row
            print("Measured", f, flush=True)
        io.write_json(folder / "checks.json", rows)
        return
    if stage != "render":
        raise ValueError(stage)
    checked = io.read(folder / "checks.json")
    spec = dict(
        blender=bpy.app.version_string,
        size=list(staging.SIZE),
        samples=scene.cycles.samples,
        engine=scene.render.engine,
        seed=scene.cycles.seed,
        assets=io.check_assets(Path(os.environ["CUSTOMER_ASSETS"])),
        checks=io.digest(folder / "checks.json"),
    )
    registry = folder / "registry.json"
    inventory = io.read(registry) if registry.exists() else dict(spec=spec, files={})
    if inventory["spec"] != spec:
        raise ValueError("Choose a fresh render folder after changing the input geometry.")
    files = inventory["files"]
    for f in dict.fromkeys((106, 126, 271, 287, *staging.extras())):
        key = staging.key("carry", f)
        dst = folder / key
        if io.resume(dst, files, key):
            continue
        pose(actor, cans, f)
        if measure.signature(actor, cans) != checked[key]["signature"]:
            raise ValueError(f"Changed geometry at {f}")
        tmp = folder / "rendering.png"
        render.render(scene, tmp)
        sha = io.check_png(tmp)
        dst.parent.mkdir(exist_ok=True)
        tmp.replace(dst)
        files[key] = dict(sha256=sha)
        io.write_json(registry, inventory)
        print("Rendered", f, len(files), "/", len(checked), flush=True)


if __name__ == "__main__":
    shoot(Path(os.environ["CUSTOMER_OUTPUT"]), *blender.setup(), sys.argv[sys.argv.index("--") + 1])
