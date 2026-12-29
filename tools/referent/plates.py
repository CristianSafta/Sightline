"""Render the fixed photo, close and examples conditions offline. Private packets only."""

from __future__ import annotations

import argparse
import random
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from tools.customer.trial import check, dump, sha, write
from tools.glance.packets import code_for
from tools.referent.sample import CHOICES, MODES, PARQUET, SOURCE, WORK, build, catalogue, prompts


def selected_images(source, sessions):
    import pyarrow.parquet as pq

    ids = {i for s in sessions.values() for i in (*s["ids"].values(), *s["refs"].values())}
    check(len(ids) == 108, "Reference reuse")
    pool = {}
    batches = pq.ParquetFile(source / PARQUET).iter_batches(
        columns=["stimulus_id", "image"], batch_size=8, use_threads=False
    )
    for batch in batches:
        for row in batch.to_pylist():
            i = row["stimulus_id"]
            if i not in ids:
                continue
            obj = row["image"]
            check(obj["path"] == f"gaze_{i}.png", "Wrong embedded ID")
            with Image.open(BytesIO(obj["bytes"])) as photo:
                check(
                    photo.size == (448, 448) and photo.mode == "RGB" and photo.format == "PNG",
                    "Wrong image shape",
                )
                # Round trip through RGB to omit every ancillary chunk.
                pool[i] = Image.frombytes("RGB", photo.size, photo.tobytes())
    check(
        set(pool) == ids and len({sha(p.tobytes()) for p in pool.values()}) == len(ids),
        "Missing or duplicated picture",
    )
    return pool


def plate(query, box, examples=None):
    out = Image.new("RGB", (672, 720), (31, 38, 50))
    out.paste(query, (112, 0))
    pen = ImageDraw.Draw(out)
    font = ImageFont.load_default(size=19)

    def put(img, x, title):
        detail = img.crop(box).resize((208, 208), Image.Resampling.BICUBIC)
        pen.text((x + 104, 477), title, font=font, anchor="mm", fill=(241, 245, 252))
        out.paste(detail, (x, 500))

    put(query, 232, "NOW")
    if examples:
        put(examples["A"], 12, "EXAMPLE A")
        put(examples["B"], 452, "EXAMPLE B")
    return out


def encode(pic):
    stream = BytesIO()
    pic.save(stream, "PNG", compress_level=3)
    return stream.getvalue()


def options(session, rows):
    choices = rows[session["refs"]["A"]]["candidates"].split("+")
    if session["first"] == "B":
        choices.reverse()
    return dict(zip(CHOICES, choices, strict=True))


def sequence(codes):
    order = sorted(codes)
    random.Random(170693).shuffle(order)
    return order


def packets(source=SOURCE, work=None):
    wording = prompts()
    rows = catalogue(source)
    sample, pairs = build(rows)
    settings = sample["settings"]
    pictures = selected_images(source, settings)
    packets = {}
    for setting, s in settings.items():
        refs = {k: pictures[s["refs"][k]] for k in CHOICES}
        names = options(s, rows)
        for key, sid in s["ids"].items():
            check(
                names[key[1]] == rows[sid]["label"] and names[key[0]] == rows[sid]["head_target"],
                "Letter reversal",
            )
            query = pictures[sid]
            views = [query, plate(query, s["box"]), plate(query, s["box"], refs)]
            for mode, img in zip(MODES, views, strict=True):
                png = encode(img)
                prompt = wording[mode].format(**names)
                code = code_for(sha(png), prompt)
                packets[code] = dict(
                    case=setting + key,
                    mode=mode,
                    code=code,
                    png=sha(png),
                    text=sha(prompt.encode("ascii")),
                )
                if work is not None:
                    directory = work / "images" / code
                    write(directory / "read.txt", prompt.encode("ascii"))
                    write(directory / "1.png", png)
    check(len(packets) == 216, "Accidental duplicate")
    return sample, pairs, packets


def prepare(source=SOURCE, work=WORK):
    sample, pairs, records = packets(source, work)
    dump(work / "sample.json", sample)
    dump(work / "pairs.json", pairs)
    dump(work / "records.json", records)
    dump(work / "order.json", sequence(records))
    print(len(records), "picture tasks", sha((work / "order.json").read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--work", type=Path, default=WORK)
    opts = parser.parse_args()
    prepare(opts.source, opts.work)
