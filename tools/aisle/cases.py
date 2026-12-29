"""Build the two matched crop sets and five-file reader inputs for the shelf alignment study."""

from __future__ import annotations

import io
import random
from pathlib import Path

from PIL import Image

from tools.aisle.draw import LABELS, SEED, sample
from tools.aisle.source import OUT, ROOT, acquire, metadata
from tools.packs.cases import dump, keep, need, normalized, sha

PLAN = "c2c9efe852f291b23388a9e6cb1b4d3ee34a5f487ae39e7c83559089d1d3f0c9"
DRAW = "e808a6d43412005b69e435da6cc9ef5d4dc98be3afa6c6c768655b6be3a7646a"
SELECTION = "bb7f145040e1939e5d47f91f4fcc640b53555b622d654aa0bbd8df0b7c4a5a98"
ARMS = ("centre", "shift")
PRIVATE = OUT / "trial"


def cue(root: Path = ROOT):
    data = normalized(root / "docs/aisle-protocol.md")
    need(sha(data) == PLAN and sha(normalized(root / "tools/aisle/draw.py")) == DRAW, "Altered study")
    text = [line[2:] for line in data.decode().splitlines() if line.startswith("> ")]
    need(len(text) == 2, "Bad prompt")
    return ("\n\n".join(text) + "\n").encode("ascii")


def binding(digests, text):
    need(len(digests) == len(set(digests)) == 5, "Need five different images")
    return sha(text + b"".join(bytes.fromhex(p) for p in digests))[:12]


def exact(image, box, dx=0):
    x, y, w, h = box
    x += dx
    need(0 <= x < x + w <= image.width and 0 <= y < y + h <= image.height, "Crop outside image")
    tile = image.crop((x, y, x + w, y + h)).convert("RGB")
    clean = Image.frombytes("RGB", (w, h), tile.tobytes())
    contents = io.BytesIO()
    clean.save(contents, format="PNG")
    return contents.getvalue()


def unroll(plan):
    return plan["cases"] + [r for sku in LABELS for r in plan["references"][str(sku)]]


def photo_list(plan):
    need(sha(dump(plan)) == SELECTION, "Wrong photographs")
    return [r["image"] for r in unroll(plan)]


def schedule(plan, photos, text):
    ids = photo_list(plan)
    need(len(photos) == len(set(ids)) == 72 and {p["id"] for p in photos} == set(ids), "Wrong inputs")
    need(len({p["jpeg"] for p in photos}) == len({p["pixels"] for p in photos}) == 72, "Duplicate photo")
    by_id = {p["id"]: p for p in photos}
    full = [f[arm] for f in photos for arm in ARMS if arm in f]
    need(len(full) == len(set(full)) == 120, "Duplicate crop")
    deck = []
    for i, row in enumerate(plan["cases"]):
        photo = by_id[row["image"]]
        refs = [
            by_id[r["image"]]["centre"] for sku in row["options"] for r in plan["references"][str(sku)]
        ]
        for arm in ARMS:
            pictures = [photo[arm], *refs]
            deck.append(dict(index=i, arm=arm, key=binding(pictures, text), pictures=pictures))
    random.Random(SEED + 3).shuffle(deck)
    need(len(set(r["key"] for r in deck)) == 96, "Duplicate presentation")
    return deck


def stage():
    text = cue()
    plan = sample(*metadata())
    paths = acquire(photo_list(plan))
    images = {}
    evidence = []
    for record in unroll(plan):
        number = record["image"]
        jpeg = paths[number].read_bytes()
        with Image.open(io.BytesIO(jpeg)) as img:
            rgb = img.convert("RGB")
            data = dict(id=number, jpeg=sha(jpeg), pixels=sha(rgb.tobytes()), size=list(img.size))
            for arm in ARMS if "dx" in record else ("centre",):
                contents = exact(rgb, record["box"], record["dx"] if arm == "shift" else 0)
                images[sha(contents)] = contents
                data[arm] = sha(contents)
                data[arm + "_bytes"] = len(contents)
                keep(PRIVATE / "tiles" / (sha(contents) + ".png"), contents)
        evidence.append(data)
    requests = schedule(plan, evidence, text)
    for query in requests:
        folder = PRIVATE / "images" / query["key"]
        keep(folder / "read.txt", text)
        for i, digest in enumerate(query["pictures"], 1):
            keep(folder / f"{i}.png", images[digest])
    output = dump(dict(plan=plan, photos=evidence, requests=requests))
    keep(PRIVATE / "order.json", output)
    print("Trial", sha(output))
    print("Input bytes", sum(len(images[p]) for q in requests for p in q["pictures"]))


if __name__ == "__main__":
    stage()
