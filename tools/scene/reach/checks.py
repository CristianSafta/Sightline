"""Geometry-only checks against the deformed shopper and the original merchandise."""

from collections import Counter
from math import ceil, degrees
from time import perf_counter

import bpy
import reach as r
import render
import shelf
from mathutils import Vector
from mathutils.bvhtree import BVHTree

CAMERA = Vector(render.CAMERA)
SIZE = (1280, 720)


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def uv_px(scene, point):
    return [round(q * n, 3) for q, n in zip(render.project(scene, point), SIZE, strict=True)]


def pixel_box(scene, points):
    xy = [uv_px(scene, p) for p in points]
    return [pick(p[k] for p in xy) for pick in (min, max) for k in range(2)]


def bounds(vertices):
    return [Vector(tuple(pick(v[i] for v in vertices) for i in range(3))) for pick in (min, max)]


def arm_lengths(reader):
    """Measure attachment centres, not decorative FBX bone tails."""
    errors = {}
    for name in reader.arm_names:
        bone = r.joint(reader, name)
        before = reader.base.to_3x3() @ (bone.bone.head_local - bone.parent.bone.head_local)
        now = reader.rig.matrix_world.to_3x3() @ (bone.head - bone.parent.head)
        errors[name] = 1000 * abs(before.length - now.length)
        translation, scale = reader.original_channels[name]
        require((bone.scale - scale).length == 0, name + " scaled")
        require((bone.location - translation).length == 0, name + " translated")
    return max(errors.values())


class Topology:
    def __init__(self, reader):
        geo = reader.geometry().data
        names = {g.index: g.name[6:] for g in reader.body.vertex_groups}
        self.faces = [tuple(p.vertices) for p in geo.polygons]
        self.groups = []
        self.untouched = []
        self.hand = []
        self.head = []
        face_groups = {"Head", "REye", "LEye", "MJaw", "MNose"}
        for v in geo.vertices:
            weights = [(g.weight, names[g.group]) for g in v.groups]
            name = max(weights)[1] if weights else "none"
            self.groups.append(name)
            if name.startswith(("R Hand", "R Finger")):
                self.hand.append(v.index)
            if any(n in face_groups and w > 0.5 for w, n in weights):
                self.head.append(v.index)
            if not any(n in reader.arm_names and w > 0 for w, n in weights):
                self.untouched.append(v.index)
        self.face_group = [Counter(self.groups[i] for i in f).most_common(1)[0][0] for f in self.faces]
        # One Catmull-Clark subdivision follows skinning. A shoulder vertex
        # with zero direct arm weight can still move if a neighbour is
        # weighted. Track that boundary explicitly and verify the remainder.
        affected = set(range(len(self.groups))).difference(self.untouched)
        for _ in range(2):
            affected |= {i for f in self.faces if not affected.isdisjoint(f) for i in f}
        self.boundary = affected.intersection(self.untouched)
        self.independent = set(self.untouched).difference(affected)
        self.arm_faces = [f for f in self.faces if any(self.groups[i] in reader.arm_names for i in f)]
        self.tip_faces = [
            f for f, g in zip(self.faces, self.face_group, strict=True) if g == "R Finger12"
        ]
        self.arm_overlap = None
        self.first_head = {}
        self.first_arm = {}
        self.first_body = None

    def compare(self, reader, scene, head, arm, verts):
        """Treat each rest condition as the reference for that head pose."""
        bone = {n: r.joint(reader, n).matrix.copy() for n in reader.rest if n not in reader.arm_names}
        bone["camera"] = scene.camera.matrix_world.copy()
        bone["root"] = reader.rig.matrix_world.copy()
        stable = {
            n: bone[n]
            for n in (
                "Spine",
                "Spine1",
                "Spine2",
                "Pelvis",
                "Neck",
                "R Clavicle",
                "L Clavicle",
                "L UpperArm",
                "L Forearm",
                "L Hand",
                "R Foot",
                "L Foot",
                "root",
                "camera",
            )
        }
        self.first_body = self.first_body or stable
        ref, prior = self.first_head.setdefault(head, (bone, verts))
        arm_joints = [reader.position(n) for n in reader.arm_names]
        same_arm = self.first_arm.setdefault(arm, arm_joints)

        def drift(reference, current):
            return max(
                abs(a - b)
                for n, m in reference.items()
                for i in range(4)
                for a, b in zip(m[i], current[n][i], strict=True)
            )

        result = {
            "frame_transforms_max_abs": drift(ref, bone),
            "body_and_camera_transforms_max_abs": drift(self.first_body, stable),
            "head_mesh_mm": 1000 * max((prior[i] - verts[i]).length for i in self.head),
            "outside_arm_and_subdivision_boundary_mm": 1000 * max((prior[i] - verts[i]).length for i in self.independent),
            "same_arm_across_head_poses_mm": 1000
            * max((a - b).length for a, b in zip(arm_joints, same_arm, strict=True)),
        }
        require(max(result.values()) < 0.001, f"Drift in {head}/{arm}: {result}")
        result["unweighted_boundary_mm"] = 1000 * max((prior[i]-verts[i]).length for i in self.boundary)
        result["boundary_moved_count_over_0_01_mm"] = sum((prior[i]-verts[i]).length>0.00001 for i in self.boundary)
        return result

    def collisions(self, tree):
        # Ignore triangles sharing vertices, then check actual intersecting
        # face pairs on the deformed mesh. The source has internal contacts
        # within each hand. Verify that the exact set stays unchanged.
        pairs = set()
        summary = Counter()
        for i, j in tree.overlap(tree):
            if i >= j or not set(self.faces[i]).isdisjoint(self.faces[j]):
                continue
            names = tuple(sorted((self.face_group[i], self.face_group[j])))
            if not any(part[2:].startswith(("UpperArm", "Forearm", "Hand", "Finger")) for part in names):
                continue
            pairs.add((i, j))
            summary[" / ".join(names)] += 1
        if self.arm_overlap is None:
            self.arm_overlap = pairs
        added = pairs - self.arm_overlap
        removed = self.arm_overlap - pairs
        print(
            "Overlapping arm faces", dict(summary), "new", len(added), "gone", len(removed), flush=True
        )
        require(not added and not removed, "Arm pose changed internal mesh overlaps")
        for key in summary:
            parts = key.split(" / ")
            require(
                parts[0][0] == parts[1][0] and all(n[2:].startswith(("Hand", "Finger")) for n in parts),
                f"Arm-body contact: {key}",
            )
        return dict(summary)

    def visible_patch(self, scene, tree, verts):
        # The landmark can project onto the exact silhouette. Sample the
        # centroids of the actual distal index faces to check visibility.
        samples = []
        for f in self.tip_faces:
            p = sum((verts[i] for i in f), Vector()) / len(f)
            v = p - CAMERA
            hit, _, _, _ = tree.ray_cast(CAMERA, v.normalized(), v.length + 0.001)
            if hit is not None and (hit - p).length < 0.00005:
                samples.append(p)
        require(bool(samples), "The index is completely obscured")
        return {
            "visible_face_centres": len(samples),
            "tested_faces": len(self.tip_faces),
            "visible_face_centres_box_px": pixel_box(scene, samples),
        }


def sightlines(scene, reader, topo, tree, verts, head):
    zone, target_xyz, _ = r.GAZE[head]
    target = Vector(target_xyz)
    origins = {k: reader.position(k) for k in r.EYES}
    rays = {k: (verts[reader.pupil[k]] - p).normalized() for k, p in origins.items()}
    origins["Head"] = sum(origins.values(), Vector()) / 2
    rays["Head"] = reader.orientation("Head") @ r.FORWARD
    local_arm = BVHTree.FromPolygons(verts, topo.arm_faces)
    result = {}
    for name, ray in rays.items():
        origin = origins[name]
        eye = name != "Head"
        point = r.point_on_plane(origin, ray)
        start = verts[reader.pupil[name]] + 0.001 * ray if eye else origin + ray * 0.05
        extent = (target - start).length
        block, _, index, _ = tree.ray_cast(start, ray, extent)
        # The distance to a fixed mesh is 1-Lipschitz. Deduct half a sample
        # interval from the minimum to bound the continuous segment safely.
        steps = ceil(extent / 0.003)
        margin = min(
            local_arm.find_nearest(start + ray * (i * extent / steps))[3] for i in range(steps + 1)
        )
        entry = {
            "origin_m": r.vec(origin),
            "unit_ray": r.vec(ray),
            "plane_m": r.vec(point),
            "cell_xy": r.vec(r.cell_at(point)),
            "plane_px": uv_px(scene, point),
            "cell_margin_mm": 1000 * r.sr.margin(origin, ray, zone),
            "axis_error_mm": 1000 * (target - origin).cross(ray).length,
            "body_blocker": topo.face_group[index] if block else None,
            "arm_clearance_lower_bound_mm": 1000 * (margin - extent / (2 * steps)),
        }
        if eye:
            axis = reader.orientation(name) @ reader.forward[name]
            camera_vector = verts[reader.pupil[name]] - CAMERA
            near, _, ix, _ = tree.ray_cast(
                CAMERA, camera_vector.normalized(), camera_vector.length + 0.003
            )
            entry.update(
                bone_ray=r.vec(axis),
                bone_error_mm=1000 * (target - origin).cross(axis).length,
                eye_from_head_deg=r.separation(ray, rays["Head"]),
                pupil_px=uv_px(scene, verts[reader.pupil[name]]),
                camera_frontmost_group=topo.face_group[ix] if near is not None else None,
                camera_frontmost_depth_difference_mm=1000
                * (camera_vector.length - (near - CAMERA).length)
                if near is not None
                else None,
            )
        else:
            yaw, pitch = r.sr.aim(ray, Vector())
            entry.update(
                yaw_deg=degrees(yaw),
                down_pitch_deg=degrees(pitch),
                view_from_head_forward_deg=r.separation(ray, CAMERA - origin),
            )
        print(
            "Axis",
            name,
            "blocked",
            entry["body_blocker"],
            "arm margin",
            entry["arm_clearance_lower_bound_mm"],
            flush=True,
        )
        require(
            block is None and entry["arm_clearance_lower_bound_mm"] > 0, f"Arm or skin in {name} ray"
        )
        require(
            entry["axis_error_mm"] < 0.15
            and entry.get("bone_error_mm", 0) < 0.15
            and entry["cell_margin_mm"] > 0,
            entry,
        )
        result[name] = entry
    return result


def inspect_actor(scene, reader, topo, head, arm, solve):
    mesh = reader.geometry()
    vertices = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
    tree = BVHTree.FromPolygons(vertices, topo.faces)
    hand = [vertices[i] for i in topo.hand]
    tip = vertices[r.INDEX_VERTEX]
    shoulder, elbow, wrist = (reader.position(n) for n in r.RIGHT)
    lengths = arm_lengths(reader)
    require(lengths < 0.003, f"Attachment lengths changed by {lengths} mm")
    projected = r.point_on_plane(CAMERA, (tip - CAMERA).normalized())
    hand_box = pixel_box(scene, hand)
    print("Hand box", hand_box, "length error", lengths, flush=True)
    row = {
        "pose": head,
        "arm": arm,
        "gaze_cell": r.GAZE[head][0],
        "solve": solve,
        "shoulder_m": r.vec(shoulder),
        "elbow_m": r.vec(elbow),
        "wrist_m": r.vec(wrist),
        "humerus_mm": 1000 * (elbow - shoulder).length,
        "forearm_mm": 1000 * (wrist - elbow).length,
        "max_attachment_length_error_mm": lengths,
        "arm_elevation_deg": r.separation(elbow - shoulder, -r.Z),
        "elbow_flex_deg": r.separation(elbow - shoulder, wrist - elbow),
        "wrist_px": uv_px(scene, wrist),
        "elbow_px": uv_px(scene, elbow),
        "index_tip_m": r.vec(tip),
        "index_tip_px": uv_px(scene, tip),
        "index_on_camera_plane_m": r.vec(projected),
        "index_camera_cell_xy": r.vec(r.cell_at(projected)),
        "hand_bbox_px": hand_box,
        "index_visibility": topo.visible_patch(scene, tree, vertices),
        "head_box_uv": reader.head_box(lambda p: render.project(scene, p)),
        "invariant_errors": topo.compare(reader, scene, head, arm, vertices),
        "internal_arm_contacts": topo.collisions(tree),
        "rays": sightlines(scene, reader, topo, tree, vertices, head),
    }
    require(0 < hand_box[0] < hand_box[2] < 704 and 0 < hand_box[1] < hand_box[3] < 720, "Hand cropped")
    if solve:
        # Widths at the last joint are geometry for planning a future grip.
        # They say nothing about the forces needed to hold a package.
        axis = (tip - reader.position("R Finger12")).normalized()
        radial = reader.orientation("R Hand") @ reader.radial
        dorsal = axis.cross(radial).normalized()
        index = [vertices[i] for i in topo.hand if topo.groups[i] == "R Finger12"]
        thickness = [v.dot(dorsal) for v in index]
        row["distal_index_dorsal_span_mm"] = 1000 * (max(thickness) - min(thickness))
        row["tip_target_error_mm"] = 1000 * (tip - Vector(solve["target_m"])).length
        row["reach_cell"] = r.REACH[arm][0]
        require(row["tip_target_error_mm"] < 0.02, "Index not at solved location")
        require(r.sr.margin(CAMERA, projected - CAMERA, row["reach_cell"]) > 0, "Wrong camera zone")
    return row, (tree, bounds(vertices), hand)


def shelf_mesh(obj):
    """A BVH in metres for evaluated merchandise, including carton bevels."""
    points = [obj.matrix_world @ v.co for v in obj.data.vertices]
    return BVHTree.FromPolygons(points, [tuple(f.vertices) for f in obj.data.polygons])


def disjoint(a, b):
    return any(a[1][i] < b[0][i] or b[1][i] < a[0][i] for i in range(3))


def box(obj):
    return bounds([obj.matrix_world @ Vector(v) for v in obj.bound_box])


def nearest_fixture(hand, objects):
    """Measure hand-vertex clearance against all nearby evaluated meshes."""
    lo, hi = bounds(hand)
    radius = Vector((0.12, 0.12, 0.12))
    neighborhood = (lo - radius, hi + radius)
    names, faces, points = [], [], []
    for obj, region in objects:
        if disjoint(neighborhood, region):
            continue
        base = len(points)
        points.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        for f in obj.data.polygons:
            names.append(obj.name)
            faces.append(tuple(base + i for i in f.vertices))
    require(bool(points), "No shelf near hand")
    combined = BVHTree.FromPolygons(points, faces)
    nearest = min((combined.find_nearest(v) for v in hand), key=lambda h: h[3])
    require(nearest[3] < 0.12, "The closest point may be beyond the search bounds")
    return {
        "name": names[nearest[2]],
        "vertex_to_mesh_mm": 1000 * nearest[3],
        "surface_m": r.vec(nearest[0]),
    }


def package_screening(scene, obj, shoulder, target, limit):
    """Screen possible future take/return geometry, without moving stock."""
    verts = [obj.matrix_world @ v.co for v in obj.data.vertices]
    lo, hi = bounds(verts)
    centre = (lo + hi) / 2
    height = 0.018 if obj.name.startswith("Dairy") else 0
    # Measure the nearest presentation lane on both sides. Distances along
    # x concern available lateral room only, not fully articulated grasping.
    neighbors = []
    for other in scene.objects:
        if (
            other.type != "MESH"
            or other.name == obj.name
            or other.name.partition(".")[0] != obj.name.partition(".")[0]
        ):
            continue
        if abs(other.location.z - obj.location.z) > 0.01 or other.location.y < -0.100:
            continue
        if abs(other.location.x - obj.location.x) > 0.10:
            continue
        left, right = bounds([other.matrix_world @ v.co for v in other.data.vertices])
        neighbors.append(
            dict(
                name=other.name,
                lateral_gap_mm=1000 * max(left.x - hi.x, lo.x - right.x),
                front_setback_mm=1000 * (hi.y - right.y),
            )
        )
    # The ceiling is the underside of the next rail in the source scene.
    rail = r.sr.TOP if obj.name.startswith("Sparkling") else r.sr.TOP - 3 * r.sr.PITCH
    return {
        "package": obj.name,
        "body_box_px": pixel_box(scene, verts),
        "package_body_dimensions_mm": r.vec(1000 * (hi - lo)),
        "cap_above_box_mm": 1000 * height,
        "top_to_shelf_underside_mm": 1000 * (rail - 0.011 - hi.z - height),
        "neighbors": neighbors,
        "shoulder_to_front_point_mm": 1000 * (target - shoulder).length,
        "shoulder_to_body_centre_mm": 1000 * (centre - shoulder).length,
        "finger_path_length_limit_mm": 1000 * limit,
        "centre_px": uv_px(scene, centre),
        "centre_if_pulled_150mm_toward_aisle_px": uv_px(scene, centre + Vector((0, 0.15, 0))),
    }


def verify_shelf(scene, reader, poses, meshes):
    # The real refrigerator is needed only for geometric validation. As in
    # the original study, remove the character from these *static* casts.
    reader.body.hide_set(True)
    shelf.refrigerator()
    r.update()
    graph = bpy.context.evaluated_depsgraph_get()
    stock = [
        (obj.evaluated_get(graph)) for obj in scene.objects if obj.type == "MESH" and obj != reader.body
    ]
    bounds_by_obj = [(obj, box(obj)) for obj in stock]
    world_bvh = {}

    def cached(obj):
        if obj.name not in world_bvh:
            world_bvh[obj.name] = shelf_mesh(obj)
        return world_bvh[obj.name]

    def hit(origin, direction, expected=None):
        ok, p, _, _, obj, _ = scene.ray_cast(graph, origin, direction.normalized(), distance=4.0)
        require(ok, f"No shelf hit from {origin} toward {direction}")
        if expected:
            require(obj.name == expected, f"Expected {expected}, first hit was {obj.name} at {p}")
        return p, obj.evaluated_get(graph)

    future = {}
    hand_gaps = {}
    for row, (tree, body_bounds, hand) in zip(poses, meshes, strict=True):
        head, arm = row["pose"], row["arm"]
        print("Checking real shelf for", head, arm, flush=True)
        close = [obj for obj, b in bounds_by_obj if not disjoint(body_bounds, b)]
        contacts = [obj.name for obj in close if cached(obj).overlap(tree)]
        row["fixture_audit"] = dict(
            scene_meshes=len(stock), overlapping_bounds=len(close), intersecting_meshes=contacts
        )
        require(not contacts, f"Shopper intersects {contacts}")
        _, target_xyz, expected = r.GAZE[head]
        for name, ray in row["rays"].items():
            origin, direction = Vector(ray["origin_m"]), Vector(ray["unit_ray"])
            surface, obj = hit(origin, direction, expected)
            ray["shelf_object"] = obj.name
            ray["surface_hit_m"] = r.vec(surface)
            ray["surface_error_mm"] = 1000 * (surface - Vector(target_xyz)).length
            require(ray["surface_error_mm"] < 0.25, f"{name} missed its package point")
            if name in r.EYES:
                bone_hit, _ = hit(origin, Vector(ray["bone_ray"]), expected)
                ray["bone_surface_error_mm"] = 1000 * (bone_hit - Vector(target_xyz)).length
                require(ray["bone_surface_error_mm"] < 0.25, f"{name} bone missed its package point")
        sight_target = Vector(target_xyz)
        toward = sight_target - CAMERA
        row["camera_to_gaze_shopper_blocked"] = (
            tree.ray_cast(CAMERA, toward.normalized(), toward.length)[0] is not None
        )
        row["camera_to_gaze_shelf_frontmost"] = hit(CAMERA, toward)[1].name
        tip = Vector(row["index_tip_m"])
        behind, frontmost = hit(CAMERA, tip - CAMERA)
        row["camera_behind_fingertip"] = dict(surface_m=r.vec(behind), object=frontmost.name)
        if arm == "rest":
            continue
        _, approach_xyz, expected = r.REACH[arm]
        front, obj = hit(tip, r.FORWARD, expected)
        target = Vector(approach_xyz)
        solid = cached(obj)
        row["empty_hand"] = {
            "package": obj.name,
            "front_point_m": r.vec(front),
            "index_to_front_along_y_mm": 1000 * (tip - front).length,
            "index_to_nearest_surface_mm": 1000 * solid.find_nearest(tip)[3],
            "nearest_hand_vertex_to_package_mm": 1000 * min(solid.find_nearest(v)[3] for v in hand),
        }
        if arm not in hand_gaps:
            hand_gaps[arm] = nearest_fixture(hand, bounds_by_obj)
        row["empty_hand"]["nearest_fixture"] = hand_gaps[arm]
        require((front - target).length < 0.0001, "Reach target no longer on the chosen package")
        if arm not in future:
            future[arm] = package_screening(
                scene,
                obj,
                Vector(row["shoulder_m"]),
                front,
                reader.upper.length + reader.fore.length + reader.tip.length,
            )
    return future


def audit(scene, reader):
    start = perf_counter()
    topo = Topology(reader)
    poses, meshes = [], []
    for head in r.POSES:
        reader.look(head)
        for arm in r.ARMS:
            print("Checking", head, arm, flush=True)
            solution = reader.reach(arm)
            row, mesh = inspect_actor(scene, reader, topo, head, arm, solution)
            poses.append(row)
            meshes.append(mesh)
    camera_ray = Vector(render.AIM) - CAMERA
    yaw, pitch = r.sr.aim(camera_ray, Vector())
    camera = dict(
        position_m=r.vec(CAMERA),
        aim_m=list(render.AIM),
        lens_mm=scene.camera.data.lens,
        yaw_from_negative_y_deg=degrees(yaw),
        down_pitch_deg=degrees(pitch),
        image_wh_px=SIZE,
        shelf_corners_uv=render.corners(scene),
    )
    future = verify_shelf(scene, reader, poses, meshes)
    summary = {
        "conditions": len(poses),
        "pupil_hits": 2 * len(poses),
        "head_hits": len(poses),
        "head_separation_deg": r.separation(
            Vector(poses[0]["rays"]["Head"]["unit_ray"]), Vector(poses[-1]["rays"]["Head"]["unit_ray"])
        ),
        "max_gaze_surface_error_mm": max(
            q["surface_error_mm"] for p in poses for q in p["rays"].values()
        ),
        "max_attachment_length_error_mm": max(p["max_attachment_length_error_mm"] for p in poses),
        "max_imported_arm_channel_offset_mm": max(
            1000 * (reader.base.to_3x3() @ reader.original_channels[n][0]).length
            for n in reader.arm_names
        ),
        "translation_and_scale_channels_identical_to_import": True,
        "min_sightline_arm_clearance_mm": min(
            q["arm_clearance_lower_bound_mm"] for p in poses for q in p["rays"].values()
        ),
        "min_plane_cell_margin_mm": min(q["cell_margin_mm"] for p in poses for q in p["rays"].values()),
        "max_head_mesh_change_mm": max(p["invariant_errors"]["head_mesh_mm"] for p in poses),
        "intersecting_fixture_meshes": sum(
            len(p["fixture_audit"]["intersecting_meshes"]) for p in poses
        ),
    }
    print("Verified", summary, "in", round(perf_counter() - start, 2), "seconds", flush=True)
    return dict(
        blender=bpy.app.version_string,
        camera=camera,
        coordinates="Metres, +x screen left, +y aisle, +z up. Pixels from top left. Plane y=0.015.",
        projection="index_on_camera_plane_m extends camera through the finger. Eye rays are independent.",
        gaze_landmarks=dict(reader.pupil),
        index_landmark=r.INDEX_VERTEX,
        root_xy_m=r.ROOT_XY,
        summary=summary,
        poses=poses,
        grasp_screening=future,
    )
