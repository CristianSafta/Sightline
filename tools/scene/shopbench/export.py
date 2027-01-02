"""Blender background step. Keep the bind mesh, bone pivots, weights, UVs and blink shape."""

from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
CACHE = HERE.parents[2] / ".local/shopbench"


def extract(source, dest):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(source), use_anim=False)
    rig = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
    body = max(
        (o for o in bpy.context.scene.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices)
    )
    mesh = body.data
    bones = list(rig.data.bones)
    names = [b.name.removeprefix("Bip01 ") for b in bones]
    pivots = np.array([rig.matrix_world @ b.head_local for b in bones])
    parent = [bones.index(b.parent) if b.parent else -1 for b in bones]
    group = {g.index: names.index(g.name[6:]) for g in body.vertex_groups if g.name[6:] in names}
    mat = np.array(body.matrix_world)
    pos = np.array([v.co for v in mesh.vertices]) @ mat[:3, :3].T + mat[:3, 3]
    normal = np.array([v.normal for v in mesh.vertices]) @ np.linalg.inv(mat[:3, :3])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-8)
    blink = mesh.shape_keys.key_blocks.get("AU_45_Blink")
    delta = np.array([v.co for v in blink.data]) @ mat[:3, :3].T + mat[:3, 3] - pos
    ids = np.zeros((len(pos), 4), dtype=int)
    weights = np.zeros_like(ids, dtype=float)
    for i, v in enumerate(mesh.vertices):
        ordered = sorted(
            ((g.weight, group[g.group]) for g in v.groups if g.group in group), reverse=True
        )
        for j, (w, idx) in enumerate(ordered[:4]):
            ids[i, j], weights[i, j] = idx, w
    # Some accessories contain isolated vertices without a skin group.
    bound = np.where(weights.sum(axis=1) > 0)[0]
    if len(bound) < len(pos):
        print("Unbound", body.name, len(pos) - len(bound))
        for i in np.where(weights.sum(axis=1) == 0)[0]:
            j = bound[np.linalg.norm(pos[bound] - pos[i], axis=1).argmin()]
            ids[i], weights[i] = ids[j], weights[j]
    weights /= weights.sum(axis=1, keepdims=True)
    mesh.calc_loop_triangles()
    triangles = list(mesh.loop_triangles)
    faces = np.array([t.vertices for t in triangles])
    uv = np.array([loop.uv for loop in mesh.uv_layers.active.data])
    tex = uv[np.array([t.loops for t in triangles])]
    mats = [m.name.lower().split(".")[0].split("_")[-1] for m in mesh.materials]
    print(source.name, body.name, mats, len(pos), names[:14], pos.min(0), pos.max(0), flush=True)
    np.savez(
        dest,
        names=names,
        parent=parent,
        pivots=pivots,
        pos=pos,
        normal=normal,
        blink=delta,
        ids=ids,
        weights=weights,
        faces=faces,
        uv=tex,
        materials=mats,
        material_ids=[t.material_index for t in triangles],
    )


if __name__ == "__main__":
    (CACHE / "rigs").mkdir(parents=True, exist_ok=True)
    for path in sorted((CACHE / "raw").glob("*/Export/*.fbx")):
        extract(path, CACHE / "rigs" / (path.parents[1].name + ".npz"))
