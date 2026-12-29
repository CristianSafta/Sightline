"""Animate a generic adult rig. Torso, neck, head and eyes each have a different response."""

import math
from math import atan2, cos, sin
from math import radians as rad

import bpy
from design import CACHE, TARGETS, transition
from mathutils import Matrix, Quaternion, Vector
from shelf import box, material, obj

SCREEN_SIZE = (0.069, 0.001, 0.143)
SCREEN_Y = 0.0056


def smoothstep(v):
    v = max(0.0, min(v, 1.0))
    return v * v * v * (10 - 15 * v + 6 * v * v)


def clamp(a, n):
    return max(-n, min(n, a))


def desired(t, delay, speed):
    # Interpolate points in world space so close products move more on the retina.
    last = Vector(TARGETS[0][2:])
    for i, (_, _, *xyz) in enumerate(TARGETS[1:], 1):
        dt = t - TARGETS[i - 1][1] - delay
        if dt <= 0:
            break
        last = last.lerp(Vector(xyz), smoothstep(dt / transition(i) / speed))
    return last


def aim(point, source):
    x, y, z = point - source
    return atan2(x, -y), -atan2(z, math.hypot(x, y))


def angle(yaw=0.0, pitch=0.0, roll=0.0):
    return Quaternion((0, 0, 1), yaw) @ Quaternion((1, 0, 0), pitch) @ Quaternion((0, -1, 0), roll)


def hand_frame(forward, across):
    f = Vector(forward).normalized()
    palm = f.cross(Vector(across)).normalized()
    return Matrix((palm, f, palm.cross(f))).transposed().to_quaternion()


def handset():
    phone = obj("Shopping list", None, (0, 0, 0))

    def part(dims, where, finish, softness=0):
        thing = box(dims, where, finish, softness)
        thing.parent = phone

    case = material("181b20", 0.28, 0.22)
    part((0.077, 0.011, 0.154), (0, 0, 0), case, 0.005)
    part(SCREEN_SIZE, (0, SCREEN_Y, 0), material("dcf3ff", 0.23, glow=0.66), 0.0004)
    accent = material("2d7062", 0.24, glow=0.18)
    ink = material("32373c", 0.23)
    part((0.016, 0.001, 0.003), (0, 0.006, -0.068), case)
    part((0.018, 0.001, 0.003), (0, 0.006, 0.068), case)
    part((0.066, 0.001, 0.018), (0, 0.0062, 0.053), accent)
    part((0.043, 0.0005, 0.004), (0.005, 0.007, 0.053), material("fffcf0", glow=0.4))
    for i in range(5):
        z = 0.033 - i * 0.0175
        part((0.007, 0.001, 0.007), (0.023, 0.0062, z), accent if i < 2 else ink)
        part((0.031 - 0.004 * (i % 3), 0.001, 0.003), (-0.005, 0.0062, z), ink)
        part((0.018, 0.001, 0.0015), (0.001, 0.0062, z - 0.005), ink)
    return phone


def materials(body):
    for m in body.data.materials:
        kind = m.name.rsplit("_", 1)[-1]
        m.use_nodes = True
        tree = m.node_tree
        tree.nodes.clear()
        output = tree.nodes.new("ShaderNodeOutputMaterial")
        skin = tree.nodes.new("ShaderNodeBsdfPrincipled")
        skin.inputs["Roughness"].default_value = 0.74 if kind == "body" else 0.52
        skin.inputs["Specular IOR Level"].default_value = 0.115 if kind == "body" else 0.24
        tree.links.new(skin.outputs[0], output.inputs["Surface"])

        def img(key, tree=tree, kind=kind):
            t = tree.nodes.new("ShaderNodeTexImage")
            t.image = bpy.data.images.load(str(CACHE / f"f011_{kind}_{key}.tga"), check_existing=True)
            return t

        color = img("color")
        tree.links.new(color.outputs["Color"], skin.inputs["Base Color"])
        if kind == "opacity":
            tree.links.new(color.outputs["Alpha"], skin.inputs["Alpha"])
        else:
            tex = img("normal")
            tex.image.colorspace_settings.name = "Non-Color"
            normal = tree.nodes.new("ShaderNodeNormalMap")
            normal.inputs["Strength"].default_value = 0.48
            tree.links.new(tex.outputs["Color"], normal.inputs["Color"])
            tree.links.new(normal.outputs["Normal"], skin.inputs["Normal"])
    for poly in body.data.polygons:
        poly.use_smooth = True
    smooth = body.modifiers.new("Soft features", "SUBSURF")
    smooth.levels = 1
    smooth.render_levels = 1


class Shopper:
    def __init__(self):
        bpy.ops.import_scene.fbx(filepath=str(CACHE / "Female_Adult_11_facial.fbx"), use_anim=False)
        self.rig = bpy.data.objects["Bip01"]
        self.body = bpy.data.objects["f011_hipoly_81_bones_opacity"]
        materials(self.body)
        self.bones = self.rig.pose.bones
        self.base = self.rig.matrix_world.copy()
        self.rest = {b.name[6:]: (self.base @ b.matrix).to_quaternion() for b in self.bones}
        self.keys = self.body.data.shape_keys.key_blocks
        self.phone = handset()
        a = hand_frame((-0.053, -0.035, -0.069), (-0.005, 0.06, -0.01))
        target = hand_frame((0, -0.8, 0.6), (0, -0.6, -0.8))
        self.grip = target @ a.inverted()
        # Curl the finger joints in the palm plane around the handset.
        axis = a @ Vector((0, 0, -1))
        for finger in range(1, 5):
            for segment, delta in zip(("", "1", "2"), (50, 26, 22), strict=True):
                self.rotate(f"R Finger{finger}{segment}", Quaternion(axis, rad(delta)))
        # Relax lowered arms. Each delta is measured against the unposed FBX.
        for sign, side in ((1, "L"), (-1, "R")):
            upper = Vector((sign * 0.187, 0.002, -0.170)).normalized()
            hanging = Vector((sign * 0.13, 0.11, -1)).normalized()
            a = upper.rotation_difference(hanging)
            self.rotate(side + " UpperArm", a)
            forearm = Vector((sign * 0.166, -0.093, -0.147)).normalized()
            bent = Vector((sign * 0.015, -0.44, -1.0)).normalized()
            f = (a @ forearm).rotation_difference(bent)
            self.rotate(side + " Forearm", a.inverted() @ f @ a)

    def raise_phone(self, t):
        lift = smoothstep((t - 8.51) / 0.97) - smoothstep((t - 11.05) / 0.90)
        dip = 0.009 * sin(4 * t)
        upper = Vector((-0.187, 0.002, -0.170)).normalized()
        forearm = Vector((-0.166, -0.093, -0.147)).normalized()
        a = upper.rotation_difference(
            Vector((-0.18, 0.08 - 0.66 * lift + dip, -1.0 + 0.15 * lift)).normalized()
        )
        self.rotate("R UpperArm", a)
        b = (a @ forearm).rotation_difference(
            Vector((-0.02 + 0.46 * lift, -0.49 - 0.33 * lift, -1.0 + 1.14 * lift + dip)).normalized()
        ) @ a
        self.rotate("R Forearm", a.inverted() @ b)
        screen = angle(rad(-33 + 56 * lift), rad(83 - 60 * lift), rad(12 - 7 * lift))
        self.rotate("R Hand", b.inverted() @ screen @ self.grip)
        bpy.context.view_layer.update()
        frame = (
            self.rig.matrix_world @ self.bones["Bip01 R Clavicle"].matrix
        ).to_quaternion() @ self.rest["R Clavicle"].inverted()
        orientation = frame @ screen
        self.phone.rotation_mode = "QUATERNION"
        self.phone.rotation_quaternion = orientation
        self.phone.location = self.position("R Hand") + orientation @ Vector((0.049, -0.053, 0.069))

    def rotate(self, name, q):
        bone = self.bones["Bip01 " + name]
        bone.rotation_mode = "QUATERNION"
        bone.rotation_quaternion = self.rest[name].inverted() @ q @ self.rest[name]

    def position(self, name):
        return self.rig.matrix_world @ self.bones["Bip01 " + name].head

    def pose(self, t):
        # Breathing and weight transfer move the pelvis by a few centimetres.
        sx = 0.295 + 0.020 * sin(1.52 * t - 0.2) + 0.010 * sin(2.16 * t)
        sy = 0.865 + 0.010 * cos(1.45 * t)
        self.rig.location = (sx, sy, self.base.translation.z + 0.003 * sin(2.0 * t))
        src = Vector((sx, sy, 1.61))
        body_aim = aim(desired(t, 0.055, 1.60), src)
        base = -rad(19)
        lean = 0.022 + min(0.17, 0.26 * body_aim[1]) + 0.010 * sin(1.82 * t + 0.22)
        twist = base + clamp(0.27 * (body_aim[0] - base), rad(24))
        self.rig.rotation_euler.z = -math.pi / 2 + base
        self.rotate("Spine", angle((twist - base) * 0.24, lean * 0.26, 0.018 * sin(t)))
        self.rotate("Spine1", angle((twist - base) * 0.36, lean * 0.35))
        self.rotate("Spine2", angle((twist - base) * 0.40, lean * 0.39))
        bpy.context.view_layer.update()
        # Leave a small share of the shift to the eyes, which saccade first.
        head = desired(t, 0.010, 0.91)
        neck = self.position("Neck")
        y, p = aim(head, neck + Vector((0.0, -0.045, 0.16)))
        yaw = twist + 0.89 * (y - twist) + 0.011 * sin(t * 3.4)
        pitch = lean + 0.89 * (p - lean) + 0.009 * sin(t * 3.2 + 0.53)
        roll = 0.027 * sin(t * 1.31 + 0.9)
        neck_rel = angle((yaw - twist) * 0.40, (pitch - lean) * 0.46, roll * 0.37)
        self.rotate("Neck", neck_rel)
        bpy.context.view_layer.update()
        current = (self.rig.matrix_world @ self.bones["Bip01 Neck"].matrix).to_quaternion() @ self.rest[
            "Neck"
        ].inverted()
        goal = angle(yaw, pitch, roll)
        self.rotate("Head", current.inverted() @ goal)
        # The source rig parents both clavicles to the neck. Stabilize them
        # against the torso so looking down does not swing the arms behind her.
        for side in ("L", "R"):
            name = side + " Clavicle"
            if self.bones["Bip01 " + name].parent == self.bones["Bip01 Neck"]:
                self.rotate(name, neck_rel.inverted())
        self.raise_phone(t)
        bpy.context.view_layer.update()
        target = desired(t, 0.029, 0.47)
        if 9.5 <= t < 11.0:
            target = self.phone.location.copy()
        target.x += 0.014 * sin(4.72 * t)
        target.z += 0.009 * cos(6.3 * t)
        for eye in ("REye", "LEye"):
            origin = self.position(eye)
            y, p = aim(goal.inverted() @ (target - origin), Vector())
            self.rotate(eye, angle(clamp(y, rad(26)), clamp(p, rad(18))))
        shut = max(
            math.exp(-(((t - s) / 0.064) ** 2)) for s in (1.72, 5.03, 7.56, 9.13, 11.26, 14.76, 17.66)
        )
        self.keys["AU_45_Blink"].value = shut
        self.keys["AU_01_InnerBrowRaiser"].value = 0.03 + 0.025 * sin(1.84 * t)
        self.keys["AU_12_LipCornerPuller"].value = 0.06 + 0.05 * cos(1.61 * t)
        bpy.context.view_layer.update()

    def head_box(self, project):
        # Project the actual deformed head rather than a model-space rectangle.
        deps = bpy.context.evaluated_depsgraph_get()
        geo = self.body.evaluated_get(deps)
        head_idx = {
            g.index
            for g in self.body.vertex_groups
            if g.name in ["Bip01 Head", "Bip01 MJaw", "Bip01 MNose", "Bip01 LEye", "Bip01 REye"]
        }
        pts = [
            project(geo.matrix_world @ v.co)
            for v in geo.data.vertices
            if any(g.group in head_idx and g.weight > 0.5 for g in v.groups)
        ]
        x, y = zip(*pts, strict=True)
        return [
            round(min(x) - 0.004, 6),
            round(min(y) - 0.006, 6),
            round(max(x) + 0.005, 6),
            round(max(y) + 0.006, 6),
        ]
