"""Compare enlarged eye views and matched examples on fixed new head tilts."""

from __future__ import annotations

import argparse
import random
from io import BytesIO
from itertools import product

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from tools.customer.score import MODEL, interpret
from tools.customer.trial import ROOT, check, dump, load, sha, write
from tools.glance.packets import EYES, VIEWS, code_for, public_rgb
from tools.glance.packets import WORK as PRIOR
from tools.glance.score import AUDIT, category, group

LOCK = "f2b291afcb19565fa992950ee3bc130d9c0b12e2fb9b86be4ea88b2b7293c9cb"
WORK = ROOT / ".local/closer"
MODES = ("zoom", "examples")
POINTS = {"aisle": (495, 225), "side": (515, 202)}
PAIRS = tuple("-".join(k) for k in product(VIEWS, ("up", "down"), EYES))
NAMES = tuple(f"{p}-{eye}" for p in PAIRS for eye in EYES)
FILTERS = ("source", "block2", "block4", "block8", "jpeg85")


def prompts(root=ROOT):
    plan = (root / "docs/glance-close-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    check(sha(plan) == LOCK, "Changed close-up plan")
    texts = [s[2:] + "\n" for s in plan.decode().splitlines() if s.startswith("> ")]
    return dict(zip(MODES, texts, strict=True))


def anchor(view, target):
    return f"{view}-mid-N-{target}"


def image(root, k, expected):
    pixels = public_rgb(root, k)
    check(sha(pixels) == expected[k]["rgb"], "Changed input pixels")
    return np.frombuffer(pixels, np.uint8).reshape(720, 1280, 3)


def crop(photo, view, x=0, y=0):
    cx, cy = POINTS[view]
    return photo[cy + y - 32 : cy + y + 32, cx + x - 48 : cx + x + 48]


def example_order(key):
    v, tilt, _, _ = key.split("-")
    return EYES if (v == "aisle") == (tilt == "up") else EYES[::-1]


def make_plate(key, photo, examples=None):
    view = key.split("-")[0]
    plate = Image.new("RGB", (1280, 1040), (31, 38, 50))
    plate.paste(Image.fromarray(photo), (0, 0))
    draw = ImageDraw.Draw(plate)
    font = ImageFont.load_default(size=20)

    def put(left, source, label):
        detail = Image.fromarray(crop(source, view))
        plate.paste(detail.resize((384, 256), Image.Resampling.NEAREST), (left, 770))
        draw.text((left + 192, 745), label, font=font, anchor="mm", fill=(241, 245, 252))

    put(448, photo, "NOW")
    if examples is not None:
        for left, code in zip((32, 864), example_order(key), strict=True):
            put(left, examples[code], "EXAMPLE " + code)
    stream = BytesIO()
    plate.save(stream, "PNG", compress_level=3)
    return stream.getvalue()


def panels(root=ROOT, work=None):
    originals = load(root / "docs/glance.json")["frames"]
    texts = prompts(root)
    records = {}
    for view in VIEWS:
        refs = {k: image(root, anchor(view, k), originals) for k in EYES}
        for label in (k for k in NAMES if k.startswith(view + "-")):
            rgb = image(root, label, originals)
            for mode in MODES:
                png = make_plate(label, rgb, refs if mode == "examples" else None)
                code = code_for(sha(png), texts[mode])
                records[code] = dict(id=label, mode=mode, code=code, png=sha(png))
                if work is not None:
                    folder = work / "images" / code
                    write(folder / "read.txt", texts[mode].encode("ascii"))
                    write(folder / "1.png", png)
    check(len(records) == len(NAMES) * 2, "Duplicate plate")
    return records


def order_for(records):
    keys = sorted(records)
    random.Random(27973).shuffle(keys)
    return keys


def prepare():
    records = panels(work=WORK)
    dump(WORK / "records.json", records)
    dump(WORK / "order.json", order_for(records))
    print("Prepared", len(records), "presentations", sha((WORK / "order.json").read_bytes()))


def transform(data, mode):
    if mode == "source":
        return data
    if mode == "jpeg85":
        stream = BytesIO()
        Image.fromarray(data).save(stream, "JPEG", quality=85, subsampling=2)
        with Image.open(stream) as decoded:
            return np.array(decoded)
    check(mode in FILTERS, "Unexpected degradation")
    n = int(mode[-1])
    h, w, _ = data.shape
    grid = data.reshape(h // n, n, w // n, n, 3).mean(axis=(1, 3)).round().astype(np.uint8)
    return grid.repeat(n, axis=0).repeat(n, axis=1)


def compare(photo, examples, view, region="ring"):
    # Registration uses skin and background outside the scoring window.
    core = np.s_[20:44, 20:76]
    ring = np.ones((64, 96), bool)
    ring[core] = False
    check(region in ("ring", "face", "brow"), "Unknown alignment region")
    if region != "ring":
        ring[:, 48:] = False
        ring[20:44, :] = False
    if region == "brow":
        ring[44:, :] = False
    a, b = (crop(examples[k], view).astype(np.float64) for k in EYES)
    template = (a + b) / 2

    def registration(x, y):
        gap = np.abs(crop(photo, view, x, y) - template).sum(axis=2)
        return gap[ring].sum(), x * x + y * y, y, x

    _, _, y, x = min(registration(i, j) for i, j in product(range(-8, 9), repeat=2))

    def at(i, j):
        part = crop(photo, view, i, j)[core]
        return [int(np.sum((part - ref[core]) ** 2)) for ref in (a, b)]

    return dict(offset=[x, y], aligned=at(x, y), fixed=at(0, 0))


def local(root=ROOT, region="ring"):
    originals = load(root / "docs/glance.json")["frames"]
    output = {m: {} for m in FILTERS}
    for view in VIEWS:
        refs = {k: image(root, anchor(view, k), originals) for k in EYES}
        filtered = {m: {k: transform(v, m) for k, v in refs.items()} for m in FILTERS}
        for label in (k for k in NAMES if k.startswith(view + "-")):
            rgb = image(root, label, originals)
            for m in FILTERS:
                data = transform(rgb, m)
                output[m][label] = compare(data, filtered[m], view, region)
    return output


def closest(values):
    a, b = values
    return "A" if a < b else "B" if b < a else "U"


def stats(answers, prior):
    def correct(v=None):
        return sum(
            category(answers[k + "-A"], answers[k + "-B"]) == "tracks"
            for k in PAIRS
            if not v or k.startswith(v + "-")
        )

    return dict(
        **group(answers, NAMES),
        pairs=correct(),
        camera={
            v: dict(**group(answers, [k for k in NAMES if k.startswith(v + "-")]), pairs=correct(v))
            for v in VIEWS
        },
        aligned=group(answers, [k for k in NAMES if k[-1] == k[-3]])["correct"],
        opposed=group(answers, [k for k in NAMES if k[-1] != k[-3]])["correct"],
        changed=sum(answers[k] != prior[k] for k in NAMES),
    )


def analytical(local_results, prior):
    return {
        m: {
            mode: stats({k: closest(v[mode]) for k, v in data.items()}, prior)
            for mode in ("aligned", "fixed")
        }
        for m, data in local_results.items()
    }


def report(readings, templates, root=ROOT, full=True):
    prior = load(root / "docs/glance.json")["answers"]
    records = (
        panels(root)
        if full
        else {v["code"]: {k: v[k] for k in ("id", "mode", "code", "png")} for v in readings}
    )
    answers = {m: {} for m in MODES}
    for code, r in zip(order_for(records), readings, strict=True):
        meta = records[code]
        check(all(r[k] == v for k, v in meta.items()), "Wrong pairing")
        check(type(r["audited"]) is bool and isinstance(r["raw"], str), "Invalid reply")
        answers[meta["mode"]][meta["id"]] = interpret(1, r["raw"], r["audited"])
    check(all(set(v) == set(NAMES) for v in answers.values()), "Incomplete follow-up")
    check(
        set(templates) == set(FILTERS) and all(set(v) == set(NAMES) for v in templates.values()),
        "Incomplete templates",
    )
    return dict(
        schema="sightline-glance-close/1",
        protocol=LOCK,
        model=MODEL,
        prompts=prompts(root),
        centres=POINTS,
        readings=readings,
        answers=answers,
        summary={"original": stats(prior, prior), **{m: stats(d, prior) for m, d in answers.items()}},
        templates=templates,
        methods=analytical(templates, prior),
    )


def publish():
    readings = []
    records = load(WORK / "records.json")
    order = order_for(records)
    texts = prompts()
    check(order == load(WORK / "order.json"), "Different presentation order")
    rows = load(WORK / "receipts.json")
    prior = load(PRIOR / "receipts.json") + load(PRIOR / "repeat-receipts.json")
    check(
        len({r["session"] for r in rows + prior}) == len(prior) + 32 == len(rows + prior),
        "Context reuse",
    )
    for code, row in zip(order, rows, strict=True):
        meta = records[code]
        folder = WORK / "images" / code
        check(row["id"] == code and set(row["audit"]) == AUDIT, "Expected context")
        check(
            (folder / "read.txt").read_bytes() == texts[meta["mode"]].encode("ascii"), "Changed prompt"
        )
        check(sha((folder / "1.png").read_bytes()) == meta["png"], "Changed input")
        audited = row["model"] == MODEL and all(v is True for v in row["audit"].values())
        readings.append(dict(**meta, raw=row["reply"], audited=audited))
    result = report(readings, load(WORK / "templates.json"))
    path = ROOT / "docs/glance-close.json"
    dump(path, result)
    print(sha(path.read_bytes()), result["summary"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "templates", "report"))
    stage = parser.parse_args().stage
    if stage == "prepare":
        prepare()
    elif stage == "templates":
        values = local()
        dump(WORK / "templates.json", values)
        analysis = analytical(values, load(ROOT / "docs/glance.json")["answers"])
        for mode, d in analysis.items():
            print(mode, {n: (x["correct"], x["pairs"]) for n, x in d.items()})
    else:
        publish()
