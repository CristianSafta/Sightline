"""Offscreen 3D camera with GPU skinning, shadow mapping and textured physical stock."""

import hashlib
import json
import sys
from math import cos, radians, sin

import numpy as np
from PIL import Image

from .director import CACHE, ROOT, SIZE
from .rig import cross, rz, unit
from .store import PRINTS, store, unit_mesh

sys.path.insert(0, str(CACHE / "deps"))
import moderngl as gl  # noqa: E402

VERT = """
#version 330
uniform mat4 camera, model, skin[80];
uniform float blink;
in vec3 position, normal, tint, delta;
in vec2 uv;
in vec4 bones, weights;
in float slot, gloss;
out vec3 p, n, albedo;
out vec2 tex;
flat out int layer;
out float shine;
void main() {
    mat4 m=model;
    vec3 v=position;
    if(slot < -1.5){
        m = weights.x*skin[int(bones.x)]+weights.y*skin[int(bones.y)]
          + weights.z*skin[int(bones.z)]+weights.w*skin[int(bones.w)];
        v += delta*blink;
    }
    p=(m*vec4(v,1)).xyz;
    n=mat3(m)*normal;
    tex=uv;
    shine=gloss;
    layer=int(slot);
    albedo=tint;
    gl_Position=camera*vec4(p,1);
}
"""
FRAG = """
#version 330
uniform sampler2DArray prints;
uniform sampler2D body, face, hair;
uniform sampler2DShadow shadow;
uniform mat4 light;
uniform vec3 eye, grade;
uniform int depth_only;
uniform float object_id;
in vec3 p,n,albedo;
in vec2 tex;
in float shine;
flat in int layer;
layout(location=0) out vec4 color;

float visibility(vec3 normal, vec3 sun) {
    vec3 coord=.5+.5*(light*vec4(p,1)).xyz;
    coord.z-=.00065+.0011*(1.-max(0.,dot(normal,sun)));
    float v=0.;
    for (int i=-1;i<=1;i++) for (int j=-1;j<=1;j++)
        v+=texture(shadow,coord+vec3(i,j,0)*.00175);
    return v/9.;
}
void main() {
    vec3 c=albedo;
    if (layer==-4) {
        vec4 alpha=texture(hair,tex);
        if (alpha.a<.48) discard;
        c=alpha.rgb;
    }
    if (depth_only!=0) return;
    if(layer==-2)c=texture(body,tex).rgb;
    if(layer==-3)c=texture(face,tex).rgb;
    if(layer>=0)c=texture(prints,vec3(tex,layer)).rgb;
    vec3 N=normalize(n);
    vec3 V=normalize(eye-p);
    vec3 L=normalize(vec3(-.53,.69,1.));
    vec3 R=normalize(vec3(1.,.55,.68));
    float sun=visibility(N,L);
    float diffuse=max(0.,dot(N,L));
    float rim=max(0.,dot(N,R));
    float bounce=.45+.11*N.z+.10*max(0.,N.y);
    vec3 lighting = vec3(.89,.94,1.)*bounce + vec3(1.,.93,.83)*(.65*diffuse*sun+.38*rim);
    float highlight=pow(max(0.,dot(N,normalize(V+L))),32.)*sun;
    highlight+=.4*pow(max(0.,dot(N,normalize(V+R))),55.);
    float edge=pow(1.-max(0.,dot(N,V)),4.);
    if(layer>=-1){
        float recess=clamp(-p.y*2.2,0.,.43);
        float above=mod(p.z-1.22+.0002,.212);
        float ao=1.-.29*exp(-above*60.);
        lighting*=mix(1.,ao,1.-abs(N.z))*(1.-recess);
        lighting+=vec3(.20,.225,.235)*smoothstep(.04,.16,above)*max(0.,N.y);
        if(shine>.5) highlight+=.22*pow(abs(dot(N,normalize(vec3(-.6,.8,.02)))),12.);
    }
    vec3 lin=c*c*lighting+max(shine,0.)*(.25*highlight+.058*edge);
    if(shine<0.) lin=c*c*1.35;
    lin*=grade;
    vec2 edge_xy=(gl_FragCoord.xy/vec2(960.,540.))-.5;
    lin*=1.-.19*dot(edge_xy,edge_xy);
    color=vec4(sqrt(max(lin,vec3(.0))),object_id);
}
"""


def view(at, look):
    back = unit(np.array(at) - look)
    right = unit(cross(Z_AXIS, back))
    m = np.eye(4)
    m[:3, :3] = np.stack([right, cross(back, right), back])
    m[:3, 3] = -m[:3, :3] @ at
    return m


Z_AXIS = np.array([0, 0, 1.0])


class Camera:
    def __init__(self, v):
        yaw, el = radians(v.yaw), radians(v.elevation)
        tall = v.rig.startswith("Male")
        aim = np.array([0.53, 0.086, 1.378 if v.basket else 1.407 + 0.034 * tall])
        self.eye = aim + 2.42 * np.array([-sin(yaw) * cos(el), cos(yaw) * cos(el), sin(el)])
        height = 0.995 if v.basket else (0.928, 0.874, 0.931, 1.022, 0.954, 0.889)[v.camera]
        if v.basket and tall:
            height += 0.105
        sy = 2 * 2.42 / height
        sx = sy * SIZE[1] / SIZE[0] * (-1 if v.mirror else 1)
        self.matrix = np.array(
            [[sx, 0, 0, 0], [0, sy, 0, 0], [0, 0, -1.05, -0.41], [0, 0, -1, 0]]
        ) @ view(self.eye, aim)

    def project(self, xyz):
        u, v, _, w = self.matrix @ [*xyz, 1]
        return [round(float(0.5 + 0.5 * u / w), 6), round(float(0.5 - 0.5 * v / w), 6)]


def pack(m):
    return np.ascontiguousarray(m.swapaxes(-1, -2), dtype="f").tobytes()


def diffuse(path, scale=None):
    with Image.open(path) as im:
        tex = im.convert("RGBA")
        if scale:
            tex = tex.resize(scale, Image.Resampling.LANCZOS)
        return tex.size, tex.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes()


class Renderer:
    def __init__(self):
        c = self.ctx = gl.create_standalone_context()
        print(c.info["GL_RENDERER"], flush=True)
        c.enable(gl.DEPTH_TEST)
        p = self.program = c.program(vertex_shader=VERT, fragment_shader=FRAG)
        art = ROOT / ".local/art-subtle"
        pins = json.loads((ROOT / "tools/scene/transfer/assets.json").read_text())
        maps = []
        for key in PRINTS:
            path = art / (key + ".png")
            if hashlib.sha256(path.read_bytes()).hexdigest() != pins[path.name]:
                raise ValueError(f"Changed print {key}")
            maps.append(diffuse(path, (512, 512))[1])
        self.prints = c.texture_array((512, 512, len(maps)), 4, b"".join(maps))
        self.prints.build_mipmaps()
        self.prints.anisotropy = 4
        self.prints.use(0)
        for i, key in enumerate(("prints", "body", "face", "hair", "shadow")):
            p[key] = i
        self.target = c.simple_framebuffer(SIZE, components=4, samples=4)
        self.image = c.simple_framebuffer(SIZE, components=4)
        self.shadow = c.depth_texture((1024, 1024))
        self.shadow.repeat_x = self.shadow.repeat_y = False
        self.shadow_fbo = c.framebuffer(depth_attachment=self.shadow)
        m = np.eye(4)
        m[:3, :3] = np.diag([1.2, 1.2, -0.5])
        m[2, 3] = -1
        aim = np.array([0.51, 0.11, 1.4])
        self.sun = m @ view(aim + np.array([-0.53, 0.69, 1.0]) * 1.5, aim)
        p["light"].write(pack(self.sun))
        self.actor = None
        self.resources = []
        self.scene = []

    def mesh(self, data, resources, skin=False):
        buf = self.ctx.buffer(np.ascontiguousarray(data, dtype="f"))
        layout = "3f 3f 2f 1f 3f 1f"
        names = "position normal uv slot tint gloss".split()
        if skin:
            layout += " 3f 4f 4f"
            names += ["delta", "bones", "weights"]
        vao = self.ctx.vertex_array(self.program, [(buf, layout, *names)])
        resources.extend([vao, buf])
        return vao

    def character(self, actor):
        if self.actor is actor:
            return
        for resource in self.resources:
            resource.release()
        self.resources = []
        self.actor = actor
        m = actor.mesh
        folder = CACHE / "raw" / actor.name / "Textures"
        for i, key in enumerate(("body", "head", "opacity")):
            path = next(folder.glob("*_" + key + "_color.tga"), None)
            size, raw = diffuse(path) if path else ((1, 1), bytes(4))
            tex = self.ctx.texture(size, 4, raw)
            tex.build_mipmaps()
            tex.anisotropy = 4
            tex.use(i + 1)
            self.resources.append(tex)
        idx = m["faces"].ravel()
        slots = np.array([{"body": -2, "head": -3, "opacity": -4}[k] for k in m["materials"]])
        layers = slots[m["material_ids"]].repeat(3)
        data = np.column_stack(
            (
                m["pos"][idx],
                m["normal"][idx],
                m["uv"].reshape(-1, 2),
                layers,
                np.ones((len(idx), 3)),
                np.where(layers == -3, 0.115, 0.055),
                m["blink"][idx],
                m["ids"][idx],
                m["weights"][idx],
            )
        )
        self.human = self.mesh(data, self.resources, True)

    def setup(self, actor, v):
        self.character(actor)
        for item in self.scene:
            item.release()
        self.scene = []
        self.visitor = v
        self.camera = Camera(v)
        self.shelf = self.mesh(store(v), self.scene)
        self.stock = {row: self.mesh(unit_mesh(v, row), self.scene) for row in v.products}
        p = self.program
        p["eye"].value = tuple(self.camera.eye)
        p["grade"].value = {
            "daylight": (1.0, 1.0, 1.0),
            "dim": (0.61, 0.68, 0.75),
            "warm": (1.12, 0.95, 0.78),
            "cool": (0.86, 0.99, 1.11),
        }[v.light]

    def draw(self, pose):
        p = self.program
        p["blink"].value = pose["blink"]
        p["skin"].write(pack(self.actor.transforms))
        props = []
        for row, (pos, yaw) in pose["objects"].items():
            m = np.eye(4)
            m[:3, :3] = rz(radians(yaw))
            m[:3, 3] = pos
            props.append((self.stock[row], pack(m), [79, 179][row]))
        identity = pack(np.eye(4))
        for depth, target, matrix in (
            (1, self.shadow_fbo, self.sun),
            (0, self.target, self.camera.matrix),
        ):
            target.use()
            target.clear(0.66, 0.7, 0.72, 0.0)
            if not depth:
                self.shadow.use(4)
            p["depth_only"] = depth
            p["camera"].write(pack(matrix))
            p["model"].write(identity)
            p["object_id"] = 0.0
            self.shelf.render()
            p["object_id"] = 1.0
            self.human.render()
            for obj, transform, identifier in props:
                p["model"].write(transform)
                p["object_id"] = identifier / 255.0
                obj.render()
        self.ctx.copy_framebuffer(self.image, self.target)
        pixels = self.image.read(components=4)
        return np.frombuffer(pixels, dtype=np.uint8).reshape(SIZE[1], SIZE[0], 4)[::-1]
