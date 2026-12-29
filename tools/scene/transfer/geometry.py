"""Physical contacts, line of sight, attachment lengths and projected can visibility."""

from collections import Counter
from math import ceil, floor, radians
from time import perf_counter

import bpy
import hand
import motion
import numpy as np
import reach as r
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree

WIDTH, HEIGHT = motion.SIZE


def sequence(obj):
    xyz = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    obj.data.vertices.foreach_get("co", xyz)
    mat = np.asarray(obj.matrix_world, dtype=float)
    return xyz.reshape(-1, 3) @ mat[:3, :3].T + mat[:3, 3]


def tri_faces(mesh):
    tri = mesh.loop_triangles
    a = np.empty(len(tri) * 3, dtype=np.int32)
    tri.foreach_get("vertices", a)
    return a.reshape(-1, 3)


def tree(xyz, faces):
    return BVHTree.FromPolygons(xyz.tolist(), faces, all_triangles=True)


class Environment:
    def __init__(self, scene, reader, can):
        deps = bpy.context.evaluated_depsgraph_get()
        xyz, faces, groups = [], [], []
        n = 0
        for obj in scene.objects:
            if obj.type not in ("MESH", "FONT") or obj in (reader.body, can):
                continue
            evaluated = obj.evaluated_get(deps)
            bb = np.array([evaluated.matrix_world @ Vector(v) for v in evaluated.bound_box])
            lo, hi = bb.min(0), bb.max(0)
            # Retain the shelf, trim, labels, floor and nearby stock that
            # could intersect the character, item, or any tested sightline.
            if (hi < [0.075, -0.25, -0.048]).any() or (lo > [1.1, 0.065, 1.91]).any():
                continue
            if obj.type == "FONT":
                mesh = evaluated.to_mesh()
                coords = np.array([evaluated.matrix_world @ v.co for v in mesh.vertices])
                tris = tri_faces(mesh)
                evaluated.to_mesh_clear()
            else:
                coords = sequence(evaluated)
                tris = tri_faces(evaluated.data)
            if not len(tris):
                continue
            xyz.append(coords)
            faces.extend((tris + n).tolist())
            n += len(coords)
            groups.extend([obj.name] * len(tris))
        self.tree = tree(np.vstack(xyz), faces)
        self.names = groups
        print("Fixture", len(set(groups)), "nearby meshes", len(faces), "triangles", flush=True)

    def overlap(self, other):
        return sorted({self.names[i] for i, _ in self.tree.overlap(other)})


class ActorMesh:
    def __init__(self, reader):
        geo = reader.geometry().data
        self.faces = tri_faces(geo).tolist()
        names = {g.index: g.name[6:] for g in reader.body.vertex_groups}
        groups = [
            names[max(v.groups, key=lambda g: g.weight).group] if v.groups else "none"
            for v in geo.vertices
        ]
        self.categories = groups
        self.face_names = [Counter(groups[i] for i in f).most_common(1)[0][0] for f in self.faces]
        self.head = [i for i, n in enumerate(groups) if n in ("Head", "LEye", "REye", "MJaw", "MNose")]
        # Survey the evaluated topology directly, retaining the strongest
        # skinning group and all triangle edges wholly inside the hand.
        labels = {name: i for i, name in enumerate(hand.GROUPS)}
        self.hand_ids = np.array([i for i, name in enumerate(groups) if name in labels])
        indices = {v: i for i, v in enumerate(self.hand_ids)}
        group = np.array([labels[groups[i]] for i in self.hand_ids])
        faces = np.array([[indices[v] for v in f] for f in self.faces if all(v in indices for v in f)])
        edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [0, 2]]])
        edges = np.unique(np.sort(edges, axis=1), axis=0)
        edge_group = np.min(group[edges], axis=1)
        order = np.argsort(edge_group)
        self.edges = self.hand_ids[edges[order]]
        self.intervals = np.searchsorted(edge_group[order], np.arange(len(hand.GROUPS) + 1))
        if np.any(np.diff(self.intervals) == 0):
            raise ValueError("Missing hand contact region")

    def evaluate(self, reader):
        self.coords = sequence(reader.geometry())
        self.tree = tree(self.coords, self.faces)

    def intersections(self):
        counts = Counter()
        for i, j in self.tree.overlap(self.tree):
            if j <= i or not set(self.faces[i]).isdisjoint(self.faces[j]):
                continue
            a, b = sorted((self.face_names[i], self.face_names[j]))
            if any(n[2:].startswith(("Forearm", "UpperArm", "Finger", "Hand")) for n in (a, b)):
                counts[a + "/" + b] += 1
        return dict(counts)

    def contacts(self, centre, can_tree, spin):
        # For every finger include the closest point of each triangulated
        # skin edge to the can axis. Verify using the actual faceted mesh.
        a = self.coords[self.edges[:, 0]]
        b = self.coords[self.edges[:, 1]] - a
        t = np.clip(
            -np.sum((a[:, :2] - centre[:2]) * b[:, :2], axis=1)
            / np.sum(b[:, :2] ** 2, axis=1).clip(1e-15),
            0,
            1,
        )
        edge = a + t[:, None] * b
        rho = np.linalg.norm(edge[:, :2] - centre[:2], axis=1)
        gaps = {}
        for index in (0, 3, 6, 9, 12, 15):
            lo, hi = self.intervals[index : index + 2]
            selected = np.argsort(rho[lo:hi])[:12] + lo
            line = b[selected]
            start = a[selected]
            period = 2 * np.pi / 40
            theta = np.arctan2(edge[selected, 1] - centre[1], edge[selected, 0] - centre[0])
            base = 0.25 + radians(spin)
            angle = base + period * (np.floor((theta - base) / period)[:, None] + np.arange(-1, 3))
            xy = centre[:2] + 0.0305 * np.stack([np.cos(angle), np.sin(angle)], axis=-1)
            proj = ((xy - start[:, None, :2]) * line[:, None, :2]).sum(axis=2)
            f = np.clip(proj / (line[:, :2] ** 2).sum(axis=1)[:, None].clip(min=1e-15), 0, 1)
            points = start[:, None, :] + f[:, :, None] * line[:, None, :]
            samples = np.vstack([edge[selected], start, start + line, points.reshape(-1, 3)])
            gap = min(can_tree.find_nearest(Vector(v))[3] for v in samples)
            gaps[hand.GROUPS[index]] = 1000 * gap
        return gaps


def view_matrix(scene):
    deps = bpy.context.evaluated_depsgraph_get()
    cam = scene.camera
    p = cam.calc_matrix_camera(deps, x=WIDTH, y=HEIGHT)
    return np.asarray(p @ cam.matrix_world.inverted(), dtype=float)


def project(M, points):
    q = np.asarray(points) @ M[:, :3].T + M[:, 3]
    xy = q[..., :2] / q[..., 3, None]
    return (xy + [1, -1]) * [WIDTH * 0.5, -HEIGHT * 0.5]


def pixel_box(M, points):
    q = project(M, points)
    return [*q.min(0), *q.max(0)]


def camera_coverage(scene, M, env, person, item, can_xyz, step):
    C = scene.camera.location.copy()
    x0, y0, x1, y1 = pixel_box(M, can_xyz)
    x = np.arange(floor(x0), ceil(x1), step) + 0.5
    y = np.arange(floor(y0), ceil(y1), step) + 0.5
    x, y = np.meshgrid(x, y)
    near = np.column_stack(
        [2 * x.ravel() / WIDTH - 1, 1 - 2 * y.ravel() / HEIGHT, -np.ones(x.size), np.ones(x.size)]
    )
    world = near @ np.linalg.inv(M).T
    dirs = world[:, :3] / world[:, 3, None] - np.asarray(C)
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    base = can_xyz[:, 2].min()
    all_px, visible, label, visible_label = 0, 0, 0, 0
    for v in dirs:
        ray = Vector(v)
        hit, _, _, dist = item.ray_cast(C, ray, 5)
        if hit is None:
            continue
        all_px += 1
        text_height = 0.095 < hit.z - base < 0.124
        label += int(text_height)
        if (
            env.tree.ray_cast(C, ray, dist)[0] is not None
            or person.tree.ray_cast(C, ray, dist)[0] is not None
        ):
            continue
        visible += 1
        visible_label += int(text_height)
    return dict(
        body_box_px=[round(float(v), 2) for v in (x0, y0, x1, y1)],
        sample_step_px=step,
        can_samples=all_px,
        visible_can_samples=visible,
        wordmark_band_samples=label,
        visible_wordmark_band_samples=visible_label,
    )


def gaze(scene, M, env, person, reader, item, target):
    out = {}
    C = scene.camera.location.copy()
    for name, k in reader.pupil.items():
        source = reader.position(name)
        pupil = Vector(person.coords[k])
        ray = (pupil - source).normalized()
        bone = reader.orientation(name) @ reader.forward[name]
        start = pupil + ray * 0.001
        h, _, _, d = item.ray_cast(start, ray, 0.95)
        hb = item.ray_cast(source, bone, 0.95)[0]
        aim = C - pupil
        face = person.tree.ray_cast(C, -aim.normalized(), aim.length + 0.001)[2]
        record = dict(
            origin_m=r.vec(source),
            ray=r.vec(ray),
            bone_ray=r.vec(bone),
            camera_front=person.face_names[face] if face is not None else None,
            pupil_px=project(M, pupil).round(2).tolist(),
            target_from_head_deg=r.separation(reader.orientation("Head") @ r.FORWARD, ray),
            surface_m=r.vec(h) if h else None,
            bone_error_mm=1000 * (hb - target).length if hb else None,
            pupil_error_mm=1000 * (h - target).length if h else None,
            blocker=None,
        )
        if h is not None:
            fi = person.tree.ray_cast(start, ray, d)[2]
            si = env.tree.ray_cast(start, ray, d)[2]
            if fi is not None:
                record["blocker"] = person.face_names[fi]
            elif si is not None:
                record["blocker"] = env.names[si]
        else:
            record["blocker"] = "missed"
        out[name] = record
    return out


def attachment_errors(reader):
    errors = []
    for n in reader.arm_names:
        b = r.joint(reader, n)
        pos, scale = reader.original_channels[n]
        if (b.location - pos).length or (b.scale - scale).length:
            raise ValueError(n + " was translated or scaled")
        bind = reader.base.to_3x3() @ (b.bone.head_local - b.parent.bone.head_local)
        pose = reader.rig.matrix_world.to_3x3() @ (b.head - b.parent.head)
        errors.append(abs(bind.length - pose.length))
    return 1000 * max(errors)


def measure(scene, reader, can):
    start = perf_counter()
    mesh = ActorMesh(reader)
    env = Environment(scene, reader, can)
    M = view_matrix(scene)
    phases = range(motion.LAST + 1)
    indices = motion.KEYS.values()
    route = "AB"
    results = []
    for frame in phases:
        p = motion.sample(frame, route)
        target, stats = reader.place(can, p)
        mesh.evaluate(reader)
        cmesh = can.evaluated_get(bpy.context.evaluated_depsgraph_get())
        can_xyz = sequence(cmesh)
        item = tree(can_xyz, tri_faces(cmesh.data).tolist())
        centre = p["can"]
        touch = mesh.contacts(centre, item, p["spin"])
        area = camera_coverage(scene, M, env, mesh, item, can_xyz, 4 if frame in indices else 8)
        eyes = gaze(scene, M, env, mesh, reader, item, target)
        skin = mesh.intersections()
        body = env.overlap(mesh.tree)
        contacts = env.overlap(item)
        hand_item = len(mesh.tree.overlap(item))
        local = (reader.orientation(r.WRIST) @ reader.hand_bind).inverted()
        relative = local @ (can.location - reader.position(r.WRIST))
        turn = local @ can.matrix_world.to_quaternion()
        turn_error = r.qangle(turn @ Quaternion((0, 0, 1), radians(motion.SPIN - 180)).inverted())
        label_visibility = {}
        for marker in "AB":
            text = scene.objects["Bay label " + marker]
            point = sum((text.matrix_world @ Vector(v) for v in text.bound_box), Vector()) / 8
            axis = point - scene.camera.location
            blocker = mesh.tree.ray_cast(scene.camera.location, axis.normalized(), axis.length)[0]
            can_before = item.ray_cast(scene.camera.location, axis.normalized(), axis.length)[0]
            label_visibility[marker] = dict(
                centre_px=project(M, point).round(3).tolist(),
                foreground_clear=blocker is None and can_before is None,
            )
        record = dict(
            frame=frame,
            route=route,
            arm=stats,
            can_m=centre.tolist(),
            can_spin_deg=p["spin"],
            opening=p["openness"],
            gripped=p["openness"] == 0,
            hand_to_can_m=r.vec(relative),
            can_in_hand_rotation_error_deg=turn_error,
            max_link_length_error_mm=attachment_errors(reader),
            body_shelf=body,
            can_shelf=contacts,
            body_can_intersections=hand_item,
            skin=skin,
            hand_gaps_mm=touch,
            projection=area,
            head_box_px=[round(float(v), 2) for v in pixel_box(M, mesh.coords[mesh.head])],
            hand_box_px=[round(float(v), 2) for v in pixel_box(M, mesh.coords[mesh.hand_ids])],
            gaze_target_m=r.vec(target),
            eyes=eyes,
            slot_markers=label_visibility,
            can_nearest_y_m=float(can_xyz[:, 1].min()),
            can_bottom_m=float(can_xyz[:, 2].min()),
        )
        results.append(record)
        if frame in indices or frame == motion.LAST:
            print(f"Measured frame {frame} at {perf_counter() - start:.1f} s", flush=True)
    return dict(
        route=route,
        camera=r.vec(scene.camera.location),
        lens=scene.camera.data.lens,
        source_size=[WIDTH, HEIGHT],
        rows=results,
    )
