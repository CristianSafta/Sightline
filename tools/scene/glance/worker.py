"""Generate stills while keeping the hand path and head independent of the eye target."""

import sys
from math import radians
from pathlib import Path
from time import perf_counter

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import glance_plan as plan  # noqa: E402


def lock_lids(actor):
    """Stop inherited eye weights pulling on skin outside the two eyeballs."""
    import reach as r

    body = actor.body
    head = body.vertex_groups["Bip01 Head"]
    for eye in r.EYES:
        group = body.vertex_groups["Bip01 " + eye]
        weights = {
            v.index: g.weight
            for v in body.data.vertices
            for g in v.groups
            if g.group == group.index and g.weight > 0
        }
        skin = {k: v for k, v in weights.items() if v < 0.5}
        # The registered FBX has one isolated 73-vertex eyeball at unit
        # weight, plus skin and lash influences with weights up to 0.10.
        if (
            len(weights) - len(skin) != 73
            or len(skin) != 139
            or max(skin.values()) > 0.101
            or any(w != 1 for k, w in weights.items() if k not in skin)
        ):
            raise ValueError("Unexpected eye skinning")
        for i, w in skin.items():
            group.remove([i])
            head.add([i], w, "ADD")
    r.update()


def pose(actor, cans, bias, hand, look):
    import fixture
    import reach as r
    import rig
    from mathutils import Vector

    step = plan.HANDS[hand]
    slot = hand if hand != "N" else "A"
    _, arm, _ = rig.pose(actor, cans, "reach" + slot, step)
    # Constant lids. Define the head direction using BOTH cans before choosing
    # the single target. Solve again because rotating the head moves both eyes.
    actor.keys["AU_05_UpperLidRaiser"].value = plan.LID
    actor.keys["AK_21_EyeWideLeft"].value = plan.WIDE
    actor.keys["AK_22_EyeWideRight"].value = plan.WIDE
    actor.keys["AU_45_Blink"].value = 0
    actor.rotate("Head", actor.neck @ r.sr.angle(radians(-45), radians(22)))
    r.update()
    for _ in range(9):
        centre = sum((actor.position(k) for k in r.EYES), Vector()) / 2
        a, b = [fixture.gaze_point(centre, cans[k]) for k in plan.EYES]
        upper = (a - centre).normalized()
        lower = (b - centre).normalized()
        mid = upper.lerp(lower, (1 + plan.WEIGHT * plan.BIASES[bias]) / 2)
        yaw, pitch = r.sr.aim(mid, Vector())
        actor.rotate(
            "Head", actor.neck @ r.sr.angle(yaw + radians(plan.YAW_DEG), pitch + radians(plan.PITCH_DEG))
        )
        r.update()
    centre = sum((actor.position(k) for k in r.EYES), Vector()) / 2
    goal = fixture.gaze_point(centre, cans[look])
    rot = actor.orientation("Head").inverted()
    for eye in r.EYES:
        local = rot @ (goal - actor.position(eye))
        actor.rotate(eye, actor.forward[eye].rotation_difference(local))
    r.update()
    # Both cans remain on their seats. The shared inspector uses slot for
    # the gaze ray. The hand state matters only for deformed contact geometry.
    return dict(slot=look, step=0, weight=1), arm, goal


def view(scene, name):
    import reach as r
    from mathutils import Vector

    pos, aim, lens = plan.VIEWS[name]
    camera = scene.camera
    camera.location = Vector(pos)
    camera.rotation_euler = (Vector(aim) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.lens = lens
    r.update()


def settings(scene):
    import bpy
    import rig
    import transfer_io as io

    return dict(
        source=plan.source_hashes(),
        assets=io.check_assets(rig.shelf.CACHE),
        size=[scene.render.resolution_x, scene.render.resolution_y],
        engine=scene.render.engine,
        blender=bpy.app.version_string,
        device=scene.cycles.device,
        samples=scene.cycles.samples,
        denoiser=scene.cycles.denoiser,
        seed=scene.cycles.seed,
        threads=scene.render.threads,
    )


def measure_all(scene, actor, cans):
    import audit
    import measure
    import numpy as np
    import reach as r
    from mathutils import Vector

    rows = {}
    cameras = {}
    prior = None
    shared_mesh = None
    for camera in plan.VIEWS:
        view(scene, camera)
        survey = measure.Audit(scene, actor, cans)
        cameras[camera] = dict(
            camera_m=r.vec(scene.camera.location),
            lens_mm=scene.camera.data.lens,
            camera_matrix=survey.matrix.tolist(),
            openings=survey.openings,
        )
        # Freeze one triangulation. The diagonal chosen for a deformed quad
        # must not depend on which camera was measured first.
        if shared_mesh is None:
            shared_mesh = survey.person
        survey.person = mesh = shared_mesh
        # The strongest skinning group is read from each evaluated vertex.
        # Match the full positions outside both eyes byte for byte per pair.
        names = np.array(mesh.categories)
        outside = ~np.isin(names, r.EYES)
        head = [i for i in mesh.head if outside[i]]
        for bias, hand, look in plan.POSES:
            key = plan.key((camera, bias, hand, look))
            raw = survey.inspect(*pose(actor, cans, bias, hand, look))
            if look == "A":
                prior = mesh.coords.copy()
            else:
                moved = np.any(prior != mesh.coords, axis=1)
                if not np.array_equal(moved, ~outside):
                    raise ValueError("Motion outside the eyeballs at " + key)
            row = audit.compact(raw, None, None)
            del row["sha256"], row["rgb_sha256"]
            audit.check_pose(row, "look" + look, 12)
            row.update(
                signature=raw["signature"],
                vertex_counts=[len(names), int((~outside).sum())],
                fixed=measure.fingerprint(mesh.coords[outside]),
                hand=measure.fingerprint(mesh.coords[mesh.hand_ids]),
                face=measure.fingerprint(mesh.coords[head]),
                head_m=r.vec(actor.position("Head")),
                head_forward=r.vec(actor.orientation("Head") @ r.FORWARD),
                target_px=raw["target_px"],
            )
            # Verify the first actual skin intersection along the camera ray.
            for name, i in actor.pupil.items():
                pupil = Vector(mesh.coords[i])
                centre = scene.camera.location.copy()
                delta = pupil - centre
                hit = mesh.tree.ray_cast(centre, delta.normalized(), delta.length + 0.001)[0]
                front = raw["eyes"][name]
                row["eyes"][name].update(
                    pupil_m=r.vec(pupil),
                    pupil_px=front["pupil_px"],
                    target_from_head_deg=front["target_from_head_deg"],
                    front_gap_mm=1000 * (hit - pupil).length if hit is not None else None,
                )
            rows[key] = row
        print(f"Measured {camera} {len(plan.POSES)} photographs.", flush=True)
    return dict(schema=plan.SCHEMA, spec=settings(scene), cameras=cameras, rows=rows)


def photos(output, scene, actor, cans, cases, document):
    import geometry as g

    checks = document["rows"]
    import measure
    import render
    import transfer_io as io

    folder = output / "frames"
    folder.mkdir(exist_ok=True)
    journal = output / "files.json"
    files = io.read(journal) if journal.is_file() else {}
    for index, case in enumerate(cases, 1):
        camera, *controls = case
        key = plan.key(case)
        path = folder / (key + ".png")
        if io.resume(path, files, key) and files[key]["signature"] == checks[key]["signature"]:
            continue
        start = perf_counter()
        view(scene, camera)
        pose(actor, cans, *controls)
        if g.view_matrix(scene).tolist() != document["cameras"][camera]["camera_matrix"]:
            raise ValueError("Camera moved at " + key)
        sig = measure.signature(actor, cans)
        if sig != checks[key]["signature"]:
            raise ValueError("Changed pose at " + key)
        tmp = folder / "progress.png"
        render.render(scene, tmp)
        if sig != measure.signature(actor, cans):
            raise ValueError("Pose moved during render " + key)
        files[key] = dict(sha256=io.check_png(tmp), signature=sig)
        tmp.replace(path)
        io.write_json(journal, files)
        print(f"STILL {index}/{len(cases)} {key} in {perf_counter() - start:.2f}s", flush=True)


def main():
    stage, dest = sys.argv[sys.argv.index("--") + 1 :]
    output = Path(dest)
    sys.path.insert(0, str(plan.CONTROLS))
    import blender

    scene, actor, cans = blender.setup()
    scene.render.threads = 3
    lock_lids(actor)
    scene.cycles.samples = plan.SAMPLES
    import transfer_io as io

    data = output / "geometry.json"
    if stage == "check":
        io.write_json(data, measure_all(scene, actor, cans))
    elif stage in ("preview", "render"):
        document = io.read(data)
        if document["spec"] != settings(scene):
            raise ValueError("Changed rendering inputs. Use a new work folder.")
        from glance_audit import geometry_checks

        geometry_checks(document)
        pin = output / "record.json"
        record = dict(spec=document["spec"], geometry=io.digest(data))
        if pin.exists():
            if record != io.read(pin):
                raise ValueError("Changed render settings.")
        elif (output / "files.json").exists() or (output / "frames").exists():
            raise ValueError("Missing render settings. Use a new work folder.")
        else:
            io.write_json(pin, record)
        cases = plan.PREVIEW if stage == "preview" else plan.CASES
        photos(output, scene, actor, cans, cases, document)
    else:
        raise ValueError(stage)


if __name__ == "__main__":
    main()
