"""Render each measured pose once and copy identical holds and returns."""

import hashlib
import json
import shutil
from pathlib import Path
from time import perf_counter

import motion
import timing
import transfer_io as io

SOURCE = Path(__file__).resolve().parent
PIXELS = ("blender.py", "measure.py", "rig.py", "timing.py", "publish.py")


def pins():
    names = [io.SCENE / k for k in io.source_hashes()]
    names.extend(SOURCE / k for k in PIXELS)
    return {
        name.relative_to(io.SCENE).as_posix(): hashlib.sha256(
            name.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        for name in names
    }


def source_map(rows):
    first = [timing.file("look" + k, 12) for k in timing.SLOTS]
    first.extend(timing.file("reach" + k, f) for f in [19, 32, 56, 5, 0, 13, 46] for k in timing.SLOTS)
    first.extend(timing.file("look" + k, f) for f in [0, 29] for k in timing.SLOTS)
    first.extend(timing.file(name, i) for name, n in timing.SECTIONS.items() for i in range(n))
    groups = {}
    for key in dict.fromkeys(first):
        row = rows[key]
        signature = tuple(row["signature"][name] for name in ("body", "A", "B"))
        groups.setdefault(signature, []).append(key)
    return list(groups.values())


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def play(output, scene, actor, cans):
    import bpy
    import measure
    import render
    import rig
    import verify_customer

    audit = io.read(output / "geometry.json")
    verify_customer.study(audit)
    if io.read(output / "tails.json") != timing.controls():
        raise ValueError("Frame map changed")
    groups = source_map(audit["frames"])
    spec = dict(
        source=pins(),
        assets=io.check_assets(rig.shelf.CACHE),
        size=list(motion.SIZE),
        fps=timing.FPS,
        engine=scene.render.engine,
        threads=scene.render.threads,
        samples=scene.cycles.samples,
        blender=bpy.app.version_string,
        seed=scene.cycles.seed,
        geometry=hashlib.sha256(canonical(audit)).hexdigest(),
        poses=len(groups),
    )
    path = output / "manifest.json"
    if path.exists():
        record = io.read(path)
        if record["spec"] != spec:
            raise ValueError("Changed scene or geometry. Use a new output folder.")
    else:
        if any((output / "frames").glob("*/*.png")):
            raise ValueError("Unexpected render output without a manifest")
        record = dict(spec=spec, complete=False, files={})
        io.write_json(path, record)
    registry = record["files"]
    tmp = output / "scratch" / "pending.png"
    for j, keys in enumerate(groups, 1):
        key = keys[0]
        first = output / key
        first.parent.mkdir(exist_ok=True, parents=True)
        if not io.resume(first, registry, key):
            start = perf_counter()
            name = first.parent.name
            i = int(first.stem)
            rig.pose(actor, cans, name, i)
            if measure.signature(actor, cans) != audit["frames"][key]["signature"]:
                raise ValueError("Different geometry at " + key)
            render.render(scene, tmp)
            sha = io.check_png(tmp)
            tmp.replace(first)
            elapsed = round(perf_counter() - start, 3)
            registry[key] = dict(source=key, sha256=sha, elapsed_s=elapsed)
            print(f"FRAME {j}/{len(groups)} {key} {elapsed}s", flush=True)
        for sibling in keys[1:]:
            target = output / sibling
            target.parent.mkdir(exist_ok=True, parents=True)
            sha = registry[key]["sha256"]
            if not io.resume(target, registry, sibling) or registry[sibling]["sha256"] != sha:
                shutil.copyfile(first, tmp)
                if io.check_png(tmp) != sha:
                    raise ValueError("PNG changed in flight")
                tmp.replace(target)
                registry[sibling] = dict(source=key, sha256=sha)
        record["complete"] = j == len(groups)
        io.write_json(path, record)
