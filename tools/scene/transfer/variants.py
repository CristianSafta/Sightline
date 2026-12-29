"""Replay exact Berry poses with one object-level artwork change per product."""

import hashlib
import json
from pathlib import Path
from time import perf_counter

import bpy
import frames
import geometry
import motion
import numpy as np
import reach as r
import render
import shelf
from mathutils import Vector
from motion import PRODUCTS as LABELS
from motion import VARIANT_FRAMES as INDICES
from motion import VARIANT_ORDER as ORDER
from transfer_io import check_png, read, resume, write_json
from transfer_io import digest as file_digest

JOBS = LABELS[:2]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def array_digest(*parts):
    h = hashlib.sha256()
    for item in parts:
        arr = np.ascontiguousarray(item)
        h.update(str((arr.dtype.str, arr.shape)).encode())
        h.update(arr.tobytes())
    return h.hexdigest()


def wrap_materials():
    materials = {}
    sources = {}
    for i, label in enumerate(LABELS):
        material = shelf.container(i, True).materials[1]
        textures = [n.image for n in material.node_tree.nodes if n.type == "TEX_IMAGE"]
        if len(textures) != 1 or textures[0] is None:
            raise ValueError(f"Expected one wrap texture for {label}")
        path = Path(bpy.path.abspath(textures[0].filepath)).resolve()
        expected = (shelf.CACHE / f"fruit{i}_1.png").resolve()
        if path != expected:
            raise ValueError(f"Unexpected can artwork for {label}")
        materials[label] = material
        sources[label] = dict(
            material=material.name,
            texture=path.name,
            size=list(textures[0].size),
            sha256=file_digest(path),
        )
    if len({s["sha256"] for s in sources.values()}) != 3:
        raise ValueError("Expected three distinct original wraps")
    return materials, sources


def bindings(scene):
    return {
        (o.name, i): (slot.link, slot.material.name if slot.material else None)
        for o in scene.objects
        for i, slot in enumerate(o.material_slots)
    }


def material_change(scene, can, before, label, materials):
    current = bindings(scene)
    key = (can.name, 1)
    changed = sorted(k for k in current if current[k] != before.get(k))
    if current.keys() != before.keys() or changed != [key]:
        raise ValueError(f"Unexpected material overrides: {changed}")
    if can.material_slots[1].material != materials[label]:
        raise ValueError("Material binding changed")
    if can.data.materials[1] != materials["berry"]:
        raise ValueError("Original can datablock was edited")
    return dict(object=key[0], slot=key[1], before=before[key], after=current[key])


def fixture_digest(scene, can):
    # Include object placement, actual static geometry, lights and camera.
    state = []
    mesh_hashes = {}
    for o in sorted(scene.objects, key=lambda x: x.name):
        if o == can:
            continue
        name = o.data.name if o.data else None
        entry = [o.name, o.type, name, np.asarray(o.matrix_world).tolist()]
        if o.type == "MESH" and name not in mesh_hashes:
            mesh_hashes[name] = array_digest(geometry.sequence(o), geometry.tri_faces(o.data))
        if o.type == "LIGHT":
            entry.extend([o.data.energy, list(o.data.color), o.data.size, o.data.size_y])
        state.append(entry)
    return digest([state, mesh_hashes, list(scene.world.color), geometry.view_matrix(scene).tolist()])


def local_geometry(can):
    mesh = can.data
    return array_digest(
        np.array([v.co[:] for v in mesh.vertices]),
        geometry.tri_faces(mesh),
        np.array([f.material_index for f in mesh.polygons]),
        np.array([v.uv[:] for v in mesh.uv_layers.active.data]),
    )


def pose_fingerprint(scene, actor, can):
    return dict(
        shopper_vertices=array_digest(geometry.sequence(actor.geometry())),
        joint_matrices=array_digest(np.array([np.asarray(b.matrix) for b in actor.bones])),
        moving_can_vertices=array_digest(geometry.sequence(can)),
        projection=array_digest(geometry.view_matrix(scene)),
    )


def capture(scene, actor, can, rows, order, sources):
    # Replay the source rendering order once. This preserves even the
    # starting point of the converged look-at solve at each selected pose.
    poses = {}
    for i in order:
        if i != sources[i]:
            continue
        frames.check_pose(actor, can, i, rows[i])
        if i not in INDICES:
            continue
        poses[i] = dict(
            rotations={
                b.name: tuple(b.rotation_quaternion)
                for b in actor.bones
                if b.rotation_mode == "QUATERNION"
            },
            location=tuple(can.location),
            rotation=tuple(can.rotation_euler),
            geometry=pose_fingerprint(scene, actor, can),
        )
    if set(poses) != set(INDICES) or set(ORDER) != set(INDICES):
        raise ValueError("Missing source poses")
    return poses


def restore(scene, actor, can, pose):
    for name, q in pose["rotations"].items():
        actor.bones[name].rotation_quaternion = q
    can.location = pose["location"]
    can.rotation_euler = pose["rotation"]
    r.update()
    actual = pose_fingerprint(scene, actor, can)
    if actual != pose["geometry"]:
        raise ValueError(f"Deformed geometry changed: {actual}, expected {pose['geometry']}")
    return actual


def check_geometry(scene, actor, can, person, environment, row):
    person.evaluate(actor)
    evaluated = can.evaluated_get(bpy.context.evaluated_depsgraph_get())
    xyz = geometry.sequence(evaluated)
    item = geometry.tree(xyz, geometry.tri_faces(evaluated.data).tolist())
    camera = geometry.view_matrix(scene)
    if environment.overlap(person.tree) or person.tree.overlap(item):
        raise ValueError("Shopper intersection")
    if environment.overlap(item) != row["can_shelf"]:
        raise ValueError("Unexpected seat support")
    gaps = person.contacts(np.asarray(row["can_m"]), item, row["can_spin_deg"])
    delta = max(abs(d - row["hand_gaps_mm"][k]) for k, d in gaps.items())
    if delta > 0.01 or (row["gripped"] and max(gaps.values()) > 0.05):
        raise ValueError(f"Hand contact changed by {delta} mm")
    target = Vector(row["gaze_target_m"])
    eyes = geometry.gaze(scene, camera, environment, person, actor, item, target)
    if any(e["blocker"] or e["pupil_error_mm"] > 0.15 for e in eyes.values()):
        raise ValueError("Eye ray obstruction")
    projection = geometry.camera_coverage(
        scene, camera, environment, person, item, xyz, row["projection"]["sample_step_px"]
    )
    if projection != row["projection"]:
        raise ValueError("Camera coverage changed")
    return dict(
        seat_support=row["can_shelf"],
        hand_gap_delta_mm=delta,
        gap_mm=gaps,
        pupil_error_mm={name: e["pupil_error_mm"] for name, e in eyes.items()},
        max_length_error_mm=geometry.attachment_errors(actor),
        projection=projection,
    )


def run(scene, actor, can, output):
    folder_root = output / "variant"
    folder_root.mkdir(exist_ok=True)
    manifest_path = folder_root / "manifest.json"
    temporary = output / "scratch" / "new_variant.png"
    source = read(output / "manifest.json")
    verified = read(output / "render_checks.json")
    if not source["complete"] or not verified["complete"] or verified["checked"] != motion.LAST + 1:
        raise ValueError("Verify the source sequence first")
    order, sources = motion.poses()
    if frames.specification(scene, sources, output) != source["spec"]:
        raise ValueError("Source code, settings or geometry changed")
    rows = read(output / "AB_checks.json")["rows"]
    materials, labels = wrap_materials()
    if can.material_slots[1].material != materials["berry"]:
        raise ValueError("Unexpected initial can material")
    original = bindings(scene)
    person = geometry.ActorMesh(actor)
    environment = geometry.Environment(scene, actor, can)
    static = fixture_digest(scene, can)
    shape = local_geometry(can)
    poses = capture(scene, actor, can, rows, order, sources)
    spec = dict(
        script_sha256=file_digest(Path(__file__)),
        source_sha256=file_digest(output / "manifest.json"),
        source=source["spec"],
        indices=list(INDICES),
        stock_lights_camera_sha256=static,
        moving_mesh_and_uv_sha256=shape,
        unchanged_bindings=len(original) - 1,
        artwork=labels,
        source_pose_digests={str(k): v["geometry"] for k, v in poses.items()},
    )
    if manifest_path.exists():
        manifest = read(manifest_path)
        if manifest["spec"] != spec:
            raise ValueError("Variant inputs changed. Refusing to mix outputs.")
    else:
        if any(folder_root.glob("*/*.png")):
            raise ValueError("Existing variant images have no source manifest")
        manifest = dict(
            spec=spec,
            complete=False,
            completed=0,
            changed_bindings={},
            frames={label: {} for label in JOBS},
        )
        write_json(manifest_path, manifest)
    for label in JOBS:
        folder = folder_root / label
        folder.mkdir(exist_ok=True)
        slot = can.material_slots[1]
        slot.link = "OBJECT"
        slot.material = materials[label]
        r.update()
        manifest["changed_bindings"][label] = material_change(scene, can, original, label, materials)
        if static != fixture_digest(scene, can) or shape != local_geometry(can):
            raise ValueError("Static geometry, lighting, camera or can UVs changed")
        print("WRAP", label, labels[label], flush=True)
        for i in ORDER:
            key = str(i)
            path = folder / f"{i:04d}.png"
            records = manifest["frames"][label]
            if resume(path, records, key):
                continue
            manifest["complete"] = False
            start = perf_counter()
            actual = restore(scene, actor, can, poses[i])
            checks = check_geometry(scene, actor, can, person, environment, rows[i])
            material_change(scene, can, original, label, materials)
            render.render(scene, temporary)
            checksum = check_png(temporary)
            if checksum == source["frames"][key]["sha256"]:
                raise ValueError("Unchanged render despite new printed material")
            temporary.replace(path)
            records[key] = dict(
                file=path.relative_to(folder_root).as_posix(),
                frame=i,
                t_s=i / motion.FPS,
                sha256=checksum,
                source_sha256=source["frames"][key]["sha256"],
                bytes=path.stat().st_size,
                elapsed_s=round(perf_counter() - start, 3),
                geometry=actual,
                checks=checks,
            )
            manifest["completed"] = sum(len(v) for v in manifest["frames"].values())
            write_json(manifest_path, manifest)
            print("FRAME", label, i, records[key]["elapsed_s"], manifest["completed"], flush=True)
    if manifest["completed"] != len(JOBS) * len(INDICES):
        raise ValueError("Incomplete variant set")
    manifest["complete"] = True
    write_json(manifest_path, manifest)
    print("Saved", manifest_path, flush=True)
