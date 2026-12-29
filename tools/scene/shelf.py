"""Model a refrigerated bay with physically sized merchandise and price tags."""

from functools import lru_cache
from math import cos, sin, tau
from random import Random

import bpy
from design import BAY, CACHE, PITCH, TOP, source_col
from mathutils import Vector


def rgb(code):
    raw = bytes.fromhex(code.strip("#"))
    return tuple((c / 255 / 12.92 if c <= 10 else ((c / 255 + 0.055) / 1.055) ** 2.4) for c in raw)


def obj(name, data, at):
    thing = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(thing)
    thing.location = at
    return thing


@lru_cache(None)
def material(color, rough=0.44, metal=0.0, image=None, glow=0):
    mat = bpy.data.materials.new(image or color)
    mat.use_nodes = True
    tree = mat.node_tree
    shader = tree.nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Base Color"].default_value = (*rgb(color), 1)
    if image:
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(CACHE / f"{image}.png"), check_existing=True)
        tree.links.new(tex.outputs["Color"], shader.inputs["Base Color"])
    if glow:
        shader.inputs["Emission Color"].default_value = (*rgb(color), 1)
        shader.inputs["Emission Strength"].default_value = glow
    return mat


def lamp(name, at, target, watts, width, height, tint):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = watts
    data.color = rgb(tint)
    data.shape = "RECTANGLE"
    data.size, data.size_y = width, height
    light = obj(name, data, at)
    light.rotation_euler = (Vector(target) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    return light


def key_lights():
    lamp("Ceiling softbox", (-0.66, 1.01, 2.98), (0, 0.28, 1.35), 48, 1.70, 0.52, "fff1de")
    lamp("Fixture light", (0.48, 0.26, 2.4), (0.2, 0.75, 1.42), 32, 1.4, 0.19, "ffeabf")
    lamp("Front bounce", (-1.7, 1.08, 1.81), (0.3, 0.48, 1.2), 17, 1.4, 1.6, "f9f5ee")
    lamp("Window", (1.6, 1.9, 2.22), (0, 0.8, 1.3), 63, 1.6, 0.84, "fff0d3")
    lamp("End strip", (-1.02, 0.44, 1.49), (0.04, 0, 1.4), 6, 0.10, 1.3, "fff9f2")


def geometry(name, verts, faces, materials, indices, uvs=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    for m in materials:
        mesh.materials.append(m)
    if uvs:
        layer = mesh.uv_layers.new(name="Print")
    for i, f in enumerate(mesh.polygons):
        f.material_index = indices[i]
        if uvs:
            for key, uv in zip(f.loop_indices, uvs[i], strict=True):
                layer.data[key].uv = uv
    mesh.update()
    return mesh


@lru_cache(None)
def block(size, mats, indices):
    x, y, z = [a / 2 for a in size]
    verts = [(s * x, t * y, h * z) for h in [-1, 1] for s, t in [(1, 1), (-1, 1), (-1, -1), (1, -1)]]
    faces = [(n, (n + 1) % 4, (n + 1) % 4 + 4, n + 4) for n in range(4)] + [(4, 5, 6, 7), (3, 2, 1, 0)]
    uv = [(0, 0), (1, 0), (1, 1), (0, 1)]
    return geometry("Panel", verts, faces, mats, indices, [uv] * 6)


def place(mesh, where, twist=0.0, bevel=0.0, name=None):
    o = obj(name or mesh.name, mesh, where)
    o.rotation_euler.z = twist
    if bevel:
        m = o.modifiers.new("Soft edge", "BEVEL")
        m.width, m.segments, m.harden_normals = bevel, 2, True
    return o


def box(size, where, mat, bevel=0, twist=0, name="Fitting"):
    return place(block(tuple(size), (mat,), (0,) * 6), where, twist, bevel, name)


def lathe(profile, mats, seg=40, name="Bottle"):
    # Rings use physical heights in metres. The second item is radius.
    verts, faces, uv, index = [], [], [], []
    for n, (height, radius, slot, v) in enumerate(profile):
        for j in range(seg):
            angle = tau * j / seg + 0.25
            verts.append((radius * cos(angle), radius * sin(angle), height))
            if not n:
                continue
            a, b = (n - 1) * seg + j, (n - 1) * seg + (j + 1) % seg
            faces.append((a, b, b + seg, a + seg))
            u1, u2, v0 = j / seg, (j + 1) / seg, profile[n - 1][3]
            uv.append([(u1, v0), (u2, v0), (u2, v), (u1, v)])
            index.append(int(slot))
    mesh = geometry(name, verts, faces, mats, index, uv)
    for f in mesh.polygons:
        f.use_smooth = True
    return mesh


@lru_cache(None)
def container(i, can, outside=False):
    alloy = material("b4bdc4", 0.29, 0.88)
    wrap = f"margin{i}" if outside else f"fruit{i}_{int(can)}"
    if can:
        return lathe(
            [
                (0, 0.001, 0, 0),
                (0, 0.025, 0, 0),
                (0.001, 0.027, 0, 0),
                (0.003, 0.028, 0, 0),
                (0.006, 0.03, 0, 0),
                (0.009, 0.0305, 1, 0.005),
                (0.134, 0.0305, 1, 0.995),
                (0.139, 0.0298, 1, 1),
                (0.144, 0.027, 0, 1),
                (0.145, 0.027, 0, 1),
                (0.146, 0.028, 0, 1),
                (0.148, 0.028, 0, 1),
                (0.149, 0.026, 0, 1),
                (0.146, 0.025, 0, 1),
                (0.146, 0.0001, 0, 1),
            ],
            [alloy, material("ffffff", 0.32, 0.28, wrap)],
            name="Sparkling fruit",
        )
    drink = material(
        (["ab7041", "829047", "562719"] if outside else ["a9c348", "ee8921", "a71739"])[i], 0.23
    )
    cap = material("413025" if outside else "faf3e4", 0.28)
    return lathe(
        [
            (0, 0.001, 0, 0),
            (0, 0.024, 0, 0),
            (0.002, 0.028, 0, 0),
            (0.006, 0.03, 0, 0),
            (0.012, 0.03, 0, 0),
            (0.015, 0.029, 0, 0),
            (0.019, 0.03, 0, 0),
            (0.026, 0.03, 0, 0),
            (0.104, 0.03, 1, 1),
            (0.108, 0.03, 0, 1),
            (0.109, 0.029, 0, 1),
            (0.111, 0.03, 0, 1),
            (0.116, 0.03, 0, 1),
            (0.123, 0.027, 0, 1),
            (0.138, 0.017, 0, 1),
            (0.141, 0.015, 0, 1),
            (0.145, 0.0165, 2, 1),
            (0.149, 0.0165, 2, 1),
            (0.150, 0.0155, 0, 1),
            (0.151, 0.0165, 2, 1),
            (0.161, 0.0165, 2, 1),
            (0.163, 0.015, 2, 1),
            (0.163, 0.0001, 2, 1),
        ],
        [drink, material("ffffff", 0.34, 0.03, wrap), cap],
    )


@lru_cache(None)
def carton(i):
    face = material("ffffff", 0.46, 0.02, f"carton{i}")
    side = material("ffffff", 0.46, 0.02, f"side{i}")
    top = material(["a4c9d7", "ecd9ad", "92cbbe"][i])
    body = block((0.072, 0.062, 0.147), (face, side, top), (0, 1, 0, 1, 2, 2))
    cap = lathe(
        [
            (0, 0.001, 0, 0),
            (0, 0.018, 0, 0),
            (0.002, 0.018, 0, 0),
            (0.003, 0.014, 0, 0),
            (0.005, 0.014, 0, 0),
            (0.006, 0.0135, 0, 0),
            (0.007, 0.014, 0, 0),
            (0.017, 0.014, 0, 0),
            (0.018, 0.013, 0, 0),
            (0.018, 0.0001, 0, 0),
        ],
        [material("fff5da", 0.37)],
        name="Milk cap",
    )
    return body, cap


def merchandise(bay, idx, rng, rotated=False):
    for row in range(4):
        z = TOP - (row + 1) * PITCH + 0.012
        for sector in range(3):
            # Keep stock depth, cap position, random draws and shelf geometry
            # fixed. Only the central bay's package material and shelf tag move.
            i = source_col(sector, rotated) if idx == 0 else (sector + idx) % 3
            x0 = bay + BAY * (1 / 3 - sector / 3)
            qty = 7 if row < 2 else 6
            spacing = (BAY - 0.042) / 3 / qty
            for facing in range(qty):
                xf = x0 + spacing * (facing - (qty - 1) / 2)
                # Keep most stock flush with the shelf lip, with occasional gaps.
                setback = rng.choice([0.0, 0.0, 0.0, 0.0, 0.004, 0.012])
                if (row, sector, facing) in [(0, 0, 2), (0, 2, 5), (1, 1, 3), (2, 2, 2), (3, 0, 0)]:
                    setback += 0.035
                for depth in range(3 if idx == 0 else 1):
                    x = xf + rng.uniform(-0.001, 0.001)
                    y = -0.046 - depth * 0.075 - setback
                    if row < 2:
                        spin = rng.uniform(-0.2, 0.32)
                        place(container(i, row == 0, idx != 0), (x, y, z), spin)
                    else:
                        spin = rng.uniform(-0.06, 0.072)
                        body, lid = carton(i)
                        place(body, (x, y, z + 0.0735), spin, 0.0014, "Dairy carton")
                        place(lid, (x - 0.013, y + 0.008, z + 0.147))
            x = x0 + 0.014 * rng.uniform(-1, 1)
            metal = material("384147", 0.3, 0.52)
            box((0.086, 0.011, 0.031), (x, 0.019, z - 0.012), metal, 0.002)
            display = material("ffffff", 0.48, 0.01, f"tag{i + (3 if row >= 2 else 0)}")
            box((0.081, 0.0006, 0.026), (x, 0.025, z - 0.012), display)


def refrigerator(rotated=False):
    rng = Random(25032026)
    rail = material("d2d4d2", 0.27, 0.43)
    edge = material("293739", 0.36, 0.35)
    back = material("34484b", 0.39, 0.18)
    white = material("faf5e7", 0.32, 0.22)
    lit = material("fff6df", 0.40, 0.1, glow=2.4)
    for idx in (0, 1, 2, -1):
        bay = (BAY + 0.015) * idx
        box((BAY, 0.045, 2.27), (bay, -0.279, 1.16), back, 0.002)
        for n in range(5):
            z = TOP - PITCH * n
            box((BAY, 0.28, 0.020), (bay, -0.124, z - 0.001), rail, 0.0015)
            box((BAY, 0.008, 0.021), (bay, 0.015, z - 0.002), edge, 0.001)
            box((BAY, 0.008, 0.002), (bay, 0.019, z + 0.009), white)
            box((BAY, 0.008, 0.0016), (bay, 0.017, z - 0.013), lit)
            if n < 4:
                lamp(
                    "Shelf LED",
                    (bay, 0.04, z - 0.017),
                    (bay, -0.06, z - 0.167),
                    1.23,
                    1.43,
                    0.016,
                    "fff4df",
                )
            if idx == 0:
                for facing in range(6):
                    x = bay + (0.5 - (2 * facing + 1) / 12) * BAY
                    box((0.009, 0.001, 0.005), (x, 0.019, z - 0.004), rail)
        box((0.019, 0.32, 2.28), (bay + BAY * 0.5 + 0.007, -0.126, 1.18), edge, 0.004)
        box((0.007, 0.012, 2.28), (bay + BAY * 0.5 + 0.004, 0.034, 1.18), rail, 0.001)
        box((BAY, 0.30, 0.058), (bay, -0.134, TOP + 0.034), edge, 0.005)
        box((BAY, 0.292, 0.05), (bay, -0.14, TOP - PITCH * 4 - 0.043), edge, 0.005)
        box((BAY, 0.30, 0.026), (bay, -0.135, TOP - PITCH * 4 - 0.264), rail, 0.003)
        box((BAY, 0.29, 0.51), (bay, -0.14, TOP - PITCH * 4 - 0.515), edge, 0.004)
        merchandise(bay, idx, rng, rotated)
        # A warmer line of jars fills the upper shelf above the frame.
        for xslot in range(17):
            x = bay + (8 - xslot) * 0.082
            body = container((xslot // 5 + idx) % 3, False, True)
            glass = place(body, (x, -0.073, TOP + 0.063), rng.uniform(0.1, 1.2))
            glass.scale = (1.17, 1.17, 1.51)
            bottle = place(
                container((xslot // 5 + idx) % 3, True, True),
                (x, -0.073, TOP - PITCH * 4 - 0.251),
                rng.uniform(-0.9, 0.4),
            )
            bottle.scale = (1.20, 1.20, 1.22)
    box((12.0, 0.15, 3.1), (0, -0.62, 1.44), material("cabfa9"))
    box((11, 8, 0.06), (0, 1.2, -0.045), material("bcb4a8", 0.29))
    box((11, 8, 0.06), (0, 1.2, 3.4), material("eeefe9"))
    box((3.0, 0.08, 3.1), (0, 3.45, 1.44), material("e0d8b9"))
