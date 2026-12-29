"""Measure the deformed surfaces for every distinct pose before rendering."""

import hashlib
from math import radians
from types import SimpleNamespace

import geometry as g
import motion
import numpy as np
import reach as r
import timing
from mathutils import Quaternion, Vector


def fingerprint(values):
    return hashlib.sha256(np.ascontiguousarray(values).tobytes()).hexdigest()


class OtherCan:
    """Include the neighbouring drink as a possible occluder on each camera ray."""

    def __init__(self, scene, other):
        self.static = scene
        self.other = other
        self.tree = self
        self.names = [*scene.names, "other drink"]

    def ray_cast(self, start, direction, limit):
        a = self.static.tree.ray_cast(start, direction, limit)
        b = self.other.ray_cast(start, direction, limit)
        if b[0] is not None and (a[0] is None or b[3] < a[3]):
            return b[0], b[1], len(self.static.names), b[3]
        return a


def signature(actor, cans):
    return {
        "body": fingerprint(g.sequence(actor.geometry())),
        **{slot: fingerprint(g.sequence(can)) for slot, can in cans.items()},
    }


class Audit:
    def __init__(self, scene, actor, cans):
        self.scene, self.actor, self.cans = scene, actor, cans
        stage = SimpleNamespace(objects=[o for o in scene.objects if o not in cans.values()])
        self.env = g.Environment(stage, actor, None)
        self.person = g.ActorMesh(actor)
        self.matrix = g.view_matrix(scene)
        self.signs = {}
        self.openings = {}
        for slot, z in zip(timing.SLOTS, motion.BASE_Z, strict=True):
            label = scene.objects["Bay label " + slot]
            corners = [label.matrix_world @ Vector(v) for v in label.bound_box]
            centre = sum(corners, Vector()) / 8
            self.signs[slot] = [centre] + [centre.lerp(v, 0.94) for v in corners]
            opening = [
                (x, 0.008, h)
                for x, h in ((0.551, z + 0.161), (0.247, z + 0.161), (0.247, z), (0.551, z))
            ]
            self.openings[slot] = g.project(self.matrix, opening).round(3).tolist()

    def sign_checks(self, items):
        checks = {}
        eye = self.scene.camera.location
        trees = [self.person.tree, *items.values()]
        for slot, points in self.signs.items():
            unobstructed = 0
            for target in points:
                delta = target - eye
                if all(t.ray_cast(eye, delta.normalized(), delta.length)[0] is None for t in trees):
                    unobstructed += 1
            checks[slot] = dict(
                centre_px=g.project(self.matrix, points[0]).round(3).tolist(),
                clear_points=unobstructed,
                total_points=len(points),
            )
        return checks

    def inspect(self, command, arm, target):
        actor, mesh, cans = self.actor, self.person, self.cans
        mesh.evaluate(actor)
        positions = {slot: g.sequence(can) for slot, can in cans.items()}
        items = {
            slot: g.tree(positions[slot], g.tri_faces(can.data).tolist()) for slot, can in cans.items()
        }
        checks = {}
        for slot in timing.SLOTS:
            can = cans[slot]
            item, xyz = items[slot], positions[slot]
            neighbour = "B" if slot == "A" else "A"
            view = OtherCan(self.env, items[neighbour])
            step = command["step"] if command["slot"] == slot else 0
            pose = motion.sample(step, slot + slot)
            local = (actor.orientation(r.WRIST) @ actor.hand_bind).inverted()
            relative = local @ (can.location - actor.position(r.WRIST))
            angle = local @ can.matrix_world.to_quaternion()
            rotation_error = r.qangle(
                angle @ Quaternion((0, 0, 1), radians(motion.SPIN - 180)).inverted()
            )
            gaps = mesh.contacts(np.asarray(can.location), item, pose["spin"])
            coverage = g.camera_coverage(self.scene, self.matrix, view, mesh, item, xyz, 4)
            checks[slot] = dict(
                position_m=r.vec(can.location),
                spin_deg=pose["spin"],
                seat_intersections=self.env.overlap(item),
                body_intersections=len(mesh.tree.overlap(item)),
                bottom_m=float(xyz[:, 2].min()),
                back_m=float(xyz[:, 1].min()),
                grip=pose["openness"] == 0,
                hand_to_can_m=r.vec(relative),
                rotation_error_deg=rotation_error,
                surface_gaps_mm=gaps,
                projection=coverage,
            )
            if slot == command["slot"]:
                eyes = g.gaze(self.scene, self.matrix, view, mesh, actor, item, target)
        return dict(
            signature=signature(actor, cans),
            command=command,
            arm=arm,
            slot_markers=self.sign_checks(items),
            drinks=checks,
            skin=mesh.intersections(),
            fixture_intersections=self.env.overlap(mesh.tree),
            contact_between_cans=len(items["A"].overlap(items["B"])),
            max_link_length_error_mm=g.attachment_errors(actor),
            head_box_px=np.round(g.pixel_box(self.matrix, mesh.coords[mesh.head]), 2).tolist(),
            hand_box_px=np.round(g.pixel_box(self.matrix, mesh.coords[mesh.hand_ids]), 2).tolist(),
            target_m=r.vec(target),
            target_px=g.project(self.matrix, target).round(3).tolist(),
            eyes=eyes,
        )
