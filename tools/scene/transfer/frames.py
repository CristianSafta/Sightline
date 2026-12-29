"""Produce one source route. Reuse identical poses for the full four-route design."""

import math
import shutil
from time import perf_counter

import bpy
import geometry
import motion
import numpy as np
import render
import validation
from motion import ANCHORS, FPS, SIZE
from transfer_io import check_png, inputs, read, resume, write_json


def specification(scene, sources, output):
    return dict(
        source="AB",
        **inputs(output),
        blender=bpy.app.version_string,
        engine=scene.render.engine,
        denoiser=scene.cycles.denoiser,
        samples=scene.cycles.samples,
        seed=scene.cycles.seed,
        threads=scene.render.threads,
        size=list(SIZE),
        fps=FPS,
        first_frame=0,
        last_frame=motion.LAST,
        duration_s=(motion.LAST + 1) / FPS,
        last_timestamp_s=motion.LAST / FPS,
        anchors=list(ANCHORS),
        unique_poses=len(set(sources.values())),
        frame_pattern="frames/{frame:04d}.png",
        route_indices="frame_map.json",
        coordinates="AB_checks.json",
    )


def coordinate_guide(scene, data):
    # The four nominal opening corners are on the leading edge of the tray.
    # Labels and the active can project to their own individual depths.
    camera = geometry.view_matrix(scene)
    slots = {}
    for tag, level, row in zip("AB", motion.BASE_Z, (data["rows"][0], data["rows"][-1]), strict=True):
        corners = [
            [0.551, 0.008, level + 0.161],
            [0.247, 0.008, level + 0.161],
            [0.247, 0.008, level],
            [0.551, 0.008, level],
        ]
        slots[tag] = dict(
            opening_xyz_m=corners,
            opening_xy_px=geometry.project(camera, np.asarray(corners)).round(3).tolist(),
            card_xy_px=row["slot_markers"][tag]["centre_px"],
            seated_base_xyz_m=row["can_m"],
            seated_box_xyxy_px=row["projection"]["body_box_px"],
        )
    return dict(
        size=list(SIZE),
        axis="origin at top left, x right, y down",
        corner_order=["top left", "top right", "bottom right", "bottom left"],
        camera_m=data["camera"],
        lens_mm=data["lens"],
        slots=slots,
        anchors=[
            dict(
                index=k,
                t_s=k / FPS,
                file=f"frames/{k:04d}.png",
                can_xyxy_px=data["rows"][k]["projection"]["body_box_px"],
                hand_xyxy_px=data["rows"][k]["hand_box_px"],
            )
            for k in sorted(ANCHORS)
        ],
    )


def initialize(spec, manifest_path, frames):
    if manifest_path.exists():
        current = read(manifest_path)
        if current["spec"] != spec:
            raise ValueError("Source or quality settings changed. Refusing to mix renders.")
        return current
    if frames.exists() and any(frames.glob("*.png")):
        raise ValueError("Existing frames have no source manifest")
    frames.mkdir(exist_ok=True)
    current = dict(spec=spec, complete=False, completed=0, frames={})
    write_json(manifest_path, current)
    return current


def check_pose(actor, can, i, row):
    target, arm = actor.place(can, motion.sample(i))
    if math.dist(target, row["gaze_target_m"]) > 0.00001:
        raise ValueError(f"Gaze changed at {i}")
    for joint in ("wrist_m", "elbow_m", "shoulder_m"):
        if math.dist(arm[joint], row["arm"][joint]) > 0.00001:
            raise ValueError(f"Arm changed at {i}")
    if abs(math.degrees(can.rotation_euler.z) - row["can_spin_deg"]) > 0.0001:
        raise ValueError(f"Can spin changed at {i}")


def run(scene, actor, can, output):
    frames = output / "frames"
    manifest_path = output / "manifest.json"
    temporary = output / "scratch" / "rendering.png"
    order, sources = motion.poses()
    data = read(output / "AB_checks.json")
    for filename, expected in validation.reports(data).items():
        if read(output / filename) != expected:
            raise ValueError(f"Stale geometry map {filename}")
    manifest = initialize(specification(scene, sources, output), manifest_path, frames)
    items = manifest["frames"]
    for i in order:
        start = perf_counter()
        path = frames / f"{i:04d}.png"
        key = str(i)
        source = sources[i]
        if i == source:
            # Recreate the same pose history even when a job resumes.
            check_pose(actor, can, i, data["rows"][i])
        # Regenerate a copied hold if its source had to be rendered again.
        up_to_date = i == source or items.get(key, {}).get("sha256") == items[str(source)]["sha256"]
        if up_to_date and resume(path, items, key):
            continue
        manifest["complete"] = False
        if i == source:
            render.render(scene, temporary)
        else:
            shutil.copyfile(frames / f"{source:04d}.png", temporary)
        checksum = check_png(temporary)
        if i != source and checksum != items[str(source)]["sha256"]:
            raise ValueError("Hold frame does not match its source")
        temporary.replace(path)
        items[key] = dict(
            file=path.relative_to(output).as_posix(),
            frame=i,
            timestamp_s=i / FPS,
            identical_to=source,
            sha256=checksum,
            bytes=path.stat().st_size,
            elapsed_s=round(perf_counter() - start, 3),
        )
        manifest["completed"] = len(items)
        write_json(manifest_path, manifest)
        print("FRAME", i, "SECONDS", items[key]["elapsed_s"], "COMPLETE", len(items), flush=True)
    if set(map(int, items)) != set(range(motion.LAST + 1)):
        raise ValueError("Incomplete sequence")
    manifest["complete"] = True
    write_json(manifest_path, manifest)
    print("Saved", manifest_path, flush=True)
