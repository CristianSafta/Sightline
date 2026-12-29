"""Keep the native pixels of all study inputs and show the horizontal context."""

from __future__ import annotations

import io
import json

from PIL import Image

from tools.aisle.cases import OUT, ROOT, exact, unroll
from tools.aisle.local import queue
from tools.packs.cases import dump, keep, need, normalized, sha

MANIFEST = "4dde00a8661f5f1a468a5ae4faa1a8c6157051bfa5fc0a836bab16cac63da7f5"
DIR = "demo/aisle"


def filename(number):
    return f"aisle-{number:02d}.webp"


def margin(row):
    # Leave room to illustrate either crop, retaining most of the next facing.
    return (row["box"][2] * 3 + 3) // 4 if "dx" in row else 0


def package(order, folder):
    meta = []
    items = unroll(order["plan"])
    for i, (row, expected) in enumerate(zip(items, order["photos"], strict=True), 1):
        content = (OUT / "photos" / f"{row['image']}.jpeg").read_bytes()
        need(sha(content) == expected["jpeg"], "Source photo changed")
        pad = margin(row)
        x, y, w, h = row["box"]
        with Image.open(io.BytesIO(content)) as source:
            rgb = source.crop((x - pad, y, x + w + pad, y + h)).convert("RGB")
            picture = Image.frombytes("RGB", rgb.size, rgb.tobytes())
        buf = io.BytesIO()
        picture.save(buf, format="WEBP", lossless=True, quality=100, method=6)
        payload = buf.getvalue()
        name = filename(i)
        keep(folder / name, payload)
        meta.append(dict(source=row["image"], file=name, sha=sha(payload), margin=pad))
    return meta


def validate(order, manifest, folder, *, tiles=None):
    n = 0
    for i, (case, img, ref) in enumerate(
        zip(unroll(order["plan"]), order["photos"], manifest, strict=True), 1
    ):
        name = filename(i)
        raw = (folder / name).read_bytes()
        pad = margin(case)
        w, h = case["box"][2:]
        need(
            ref == dict(source=case["image"], file=name, sha=sha(raw), margin=pad),
            "Unexpected display file",
        )
        with Image.open(io.BytesIO(raw)) as web:
            need(
                web.format == "WEBP" and web.size == (2 * pad + w, h) and web.mode == "RGB",
                "Incorrect WebP",
            )
            for arm in ("centre", "shift") if pad else ("centre",):
                tile = exact(web, [pad, 0, w, h], case["dx"] if arm == "shift" else 0)
                need(sha(tile) == img[arm], "Displayed pixels differ from reader")
                if tiles is not None:
                    keep(tiles / (img[arm] + ".png"), tile)
                n += 1
    need(n == 120, "Not all inputs recovered")
    return n


def verify(root=ROOT):
    data = normalized(root / "docs/aisle-media.json")
    need(sha(data) == MANIFEST, "Changed gallery manifest")
    info = json.loads((root / "docs/aisle-results.json").read_bytes())
    return validate(info["order"], json.loads(data), root / DIR)


if __name__ == "__main__":
    folder = OUT / "gallery"
    trial = queue()
    files = package(trial, folder)
    print("Recovered PNGs", validate(trial, files, folder))
    keep(OUT / "aisle-media.json", dump(files))
    print(sha(dump(files)), sum((folder / f["file"]).stat().st_size for f in files))
