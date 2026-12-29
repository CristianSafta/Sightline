"""Prepare one anonymous, metadata-free picture per reader. No model calls."""

from __future__ import annotations

import argparse
import random
from io import BytesIO
from itertools import product
from pathlib import Path

import numpy as np
from PIL import Image

from tools.customer.trial import (
    ROOT,
    SOURCE,
    canonical,
    check,
    dump,
    file,
    load,
    prompts,
    sha,
    write,
)

LOCK = "ad65668a91ebbe388068b010878ff6ddd19692a22bde841c4a277910fe902fa6"
WORK = ROOT / ".local/glance"
SCENE = ROOT / "tools/scene/glance"
VIEWS = ("aisle", "side")
HEADS = ("up", "mid", "down")
HANDS = ("N", "A", "B")
EYES = ("A", "B")
CASES = tuple(product(VIEWS, HEADS, HANDS, EYES))
NAMES = tuple("-".join(x) for x in CASES)
LATE = tuple("film-" + k for k in EYES)
ALL = NAMES + LATE
SIZE = (1280, 720)
LATE_FRAME = 61
LATE_BRANCH = 25


def instructions(root=ROOT):
    plan = (root / "docs/glance-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    check(sha(plan) == LOCK, "Changed gaze protocol")
    question = prompts(root)[1]
    check(
        [line[2:] + "\n" for line in plan.decode().splitlines() if line.startswith("> ")] == [question],
        "Different task",
    )
    return question


def code_for(png_sha, question):
    return sha(question.encode("ascii") + bytes.fromhex(png_sha))[:12]


def order_for(items, question):
    check(set(items) == set(ALL), "Missing or extra picture")
    ids = {name: code_for(row["png"], question) for name, row in items.items()}
    check(len(set(ids.values())) == len(ALL), "Duplicate packet")
    order = sorted(ids.values())
    random.Random(27519).shuffle(order)
    return order, ids


def late_frames(root=ROOT):
    prior = load(root / "tools/scene/customer/audit.json")
    result = {}
    for k in EYES:
        take = "reach" + k
        check(prior["events"]["cases"][take][k]["closed_grip"][0][0] == 67, "Grip moved")
        idx = prior["order"][take][LATE_BRANCH]
        row = prior["poses"][idx]
        check(not row["drinks"][k]["grip"] and min(row["drinks"][k]["gap_mm"]) > 0, "Grip began earlier")
        result["film-" + k] = row
    return result


def references(root=ROOT, audit=None):
    if audit is None:
        audit = load(root / "tools/scene/glance/audit.json")
    rows = audit["rows"]
    check(set(rows) == set(NAMES), "Different gaze rig")
    return rows | late_frames(root)


def base_for(name):
    # Channel differences wrap modulo 256. Only the decoded sum is a photograph.
    return name[:-1] + "A" if name in NAMES and name.endswith("-B") else None


def combine(x, y, add):
    a, b = (np.frombuffer(v, dtype=np.uint8) for v in (x, y))
    return (a + b if add else a - b).tobytes()


def filename(name):
    return f"cues-{ALL.index(name) + 1:02}.webp"


def read_pixels(raw, format_name):
    with Image.open(BytesIO(raw)) as image:
        check(
            image.mode == "RGB" and image.size == SIZE and image.format == format_name, "Picture format"
        )
        return image.tobytes()


def public_rgb(root, name):
    data = (root / "demo/glance" / filename(name)).read_bytes()
    pixels = read_pixels(data, "WEBP")
    if base := base_for(name):
        return combine(public_rgb(root, base), pixels, True)
    return pixels


def validate(items, root=ROOT, full=True):
    refs = references(root)
    order, ids = order_for(items, instructions(root))
    for name in ALL:
        row = items[name]
        check(row["file"] == filename(name) and row["base"] == base_for(name), "Incorrect asset name")
        path = root / "demo/glance" / filename(name)
        check(sha(path.read_bytes()) == row["sha256"], "Changed asset")
        check(row["rgb"] == refs[name]["rgb_sha256"], "Changed render")
        if full:
            pixels = public_rgb(root, name)
            check(sha(pixels) == row["rgb"], "Changed pixels")
            check(sha(canonical(pixels, "PNG")) == row["png"], "Changed encoding")
    return order, ids


def prepare(render: Path, work=WORK, source=SOURCE, public=ROOT / "demo/glance"):
    question = instructions()
    audit = load(render / "audit.json")
    refs = references(audit=audit)
    frames = {}
    for name in ALL:
        rawpath = (
            source / file("reach" + name[-1], LATE_BRANCH)
            if name in LATE
            else render / "frames" / (name + ".png")
        )
        raw = rawpath.read_bytes()
        check(sha(raw) == refs[name]["sha256"], "Changed source")
        pixels = read_pixels(raw, "PNG")
        check(sha(pixels) == refs[name]["rgb_sha256"], "Changed source pixels")
        png = canonical(pixels, "PNG")
        code = code_for(sha(png), question)
        folder = work / "images" / code
        write(folder / "read.txt", question.encode("ascii"))
        write(folder / "1.png", png)
        stored = pixels
        base = base_for(name)
        if base:
            source_pixels = read_pixels((public / filename(base)).read_bytes(), "WEBP")
            stored = combine(pixels, source_pixels, False)
            check(combine(source_pixels, stored, True) == pixels, "Pair reconstruction")
        body = canonical(stored, "WEBP")
        write(public / filename(name), body)
        frames[name] = dict(
            file=filename(name), base=base, sha256=sha(body), rgb=sha(pixels), png=sha(png)
        )
    order, _ = order_for(frames, question)
    dump(work / "frames.json", frames)
    dump(work / "order.json", order)
    print(len(order), "packets prepared", sha((work / "order.json").read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", type=Path, default=ROOT / ".local/glance-render")
    args = parser.parse_args()
    prepare(args.render)
