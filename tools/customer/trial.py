"""Prepare isolated packets from the locked customer experiment. No model calls here."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from io import BytesIO
from pathlib import Path

from PIL import Image

from tools.scene.customer.timing import PREFIX, SLOTS, branch, controls, file

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / ".local/customer-render"
WORK = ROOT / ".local/customer"
PUBLIC = ROOT / "demo/customer"
LOCK = "9ae67277055e7254427896795389704e8c0e809d12f938ee3e827f33f6a20edc"
MOMENTS = (12, 55, 68, 100, 162)
TAILS = tuple(controls())


def check(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        check(path.read_bytes() == data, f"Different bytes in {path.name}. Use a fresh location.")
    else:
        path.write_bytes(data)


def dump(path, data):
    write(path, (json.dumps(data, indent=2) + "\n").encode())


def prompts(root=ROOT):
    source = (root / "docs/customer-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    check(sha(source) == LOCK, "Different protocol")
    lines = [line[2:] + "\n" for line in source.decode().splitlines() if line.startswith("> ")]
    return dict(zip((1, 4, 5), lines, strict=True))


def pictures():
    return {k: [file("look" + k, MOMENTS[0])] for k in SLOTS} | {
        k: [file(*branch(k)[i - PREFIX]) for i in MOMENTS[1:]] for k in TAILS
    }


def plan():
    segments = pictures()
    return segments | {
        f"{opening}-{t}": segments[opening] + segments[t] for opening in SLOTS for t in TAILS
    }


def picture_index():
    return {p: f"moment-{i:02d}" for i, p in enumerate(sorted(set(sum(pictures().values(), []))), 1)}


def key(prompt, hashes):
    return sha(prompt.encode("ascii") + b"".join(bytes.fromhex(h) for h in hashes))[:12]


def schedule(inputs, instructions):
    codes = {p: key(instructions[len(images)], images) for p, images in inputs.items()}
    check(len(codes) == len(set(codes.values())) == 23, "Unexpected packet count")
    order = sorted([code, len(inputs[p])] for p, code in codes.items())
    random.Random(913572).shuffle(order)
    return order, codes


def canonical(pixels, kind):
    buf = BytesIO()
    clean = Image.frombytes("RGB", (1280, 720), pixels)
    if kind == "PNG":
        clean.save(buf, "PNG", compress_level=3)
    else:
        clean.save(buf, "WEBP", lossless=True, method=3)
    data = buf.getvalue()
    with Image.open(BytesIO(data)) as decoded:
        check(decoded.mode == "RGB" and decoded.tobytes() == pixels, "Pixel mismatch")
    return data


def prepare(source=SOURCE, work=WORK, public=PUBLIC, partial=False):
    instructions = prompts()
    geometry = load(source / "geometry.json")
    check(geometry["size"] == [1280, 720] and geometry["fps"] == 24, "Wrong camera settings")
    check(load(source / "tails.json") == controls(), "Changed animation schedule")
    views, pngs = {}, {}
    missing = []
    for path, label in picture_index().items():
        if not (source / path).is_file() and partial:
            missing.append(path)
            continue
        with Image.open(source / path) as img:
            check(img.mode == "RGB" and img.size == (1280, 720), "Wrong picture format")
            pixels = img.tobytes()
        pngs[path] = canonical(pixels, "PNG")
        out = public / f"{label}.webp"
        if out.exists():
            data = out.read_bytes()
            with Image.open(out) as decoded:
                check(decoded.mode == "RGB" and decoded.tobytes() == pixels, "Stale WebP")
        else:
            data = canonical(pixels, "WEBP")
            write(out, data)
        row = geometry["frames"][path]
        views[path] = dict(
            file=out.name,
            sha256=sha(data),
            png=sha(pngs[path]),
            rgb=sha(pixels),
            hand=row["hand_box_px"],
            head=row["head_box_px"],
            eye=row["eyes"]["REye"]["pupil_px"],
            point=row["target_px"],
            boxes={k: v["projection"]["body_box_px"] for k, v in row["drinks"].items()},
        )
    if missing:
        print("Waiting for", missing)
        return
    inputs = {p: [views[path]["png"] for path in paths] for p, paths in plan().items()}
    order, codes = schedule(inputs, instructions)
    for p, paths in plan().items():
        folder = work / "images" / codes[p]
        write(folder / "read.txt", instructions[len(paths)].encode("ascii"))
        for i, path in enumerate(paths, 1):
            write(folder / f"{i}.png", pngs[path])
    dump(work / "views.json", dict(openings=geometry["openings"], views=views))
    dump(work / "order.json", order)
    print(len(views), "unique pictures;", len(order), "sessions;", sum(n for _, n in order), "views")
    print("Order digest", sha((work / "order.json").read_bytes()))


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--partial", action="store_true", help="Encode ready stills as rendering proceeds")
    prepare(partial=args.parse_args().partial)
