"""Rebuild a chosen two-versus-five-picture case from the AiFi Nano Store release.

Pass a directory containing the three unmodified Zenodo files. Only the
ten selected shelf crops and the derived measurements go in the app.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from math import isfinite
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
FILM = "BASELINE-13-9.mp4"
WEIGHT = "BASELINE-13-nodepth-weight.csv"
PLAN = "BASELINE-13-nodepth-product.csv"
DIGESTS = {
    FILM: "c736e6e96266bb9988609409a30d2793d51850faa6e44305d1407622f3d418d9",
    WEIGHT: "022ffed5ba8b40b7ecc0432f56e3fffb89bb707d46036beefc1192b49144674c",
    PLAN: "0a37cdf184e379aabfcabeb0039cbdee9bef10dc84be368ce2c1f9cbd8dbf66d",
}
READINGS = "5cdce8d120d5bfbda3583c5189ae26c3f5338b887670cd693d1f6ba168fff24e"
# CMU's start list supplies a convenient reference for labelling windows
# on the sensor clock. Do not use it to infer an exact camera timestamp.
ORIGIN = 1587514313
SLOTS = {
    "visit": ([8000, 9100, 9600, 10000, 11900], "k49z", "u7co", (4, 10)),
    "earlier": ([2000, 3100, 3600, 4000, 5900], "p2ct", "fr5q", (0, 4)),
}
BOX = (1060, 0, 2020, 540)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(ok, description):
    if not ok:
        raise ValueError(description)


def read_answers(root: Path):
    raw = (root / "tools/shelf_scale/readings.json").read_bytes().replace(b"\r\n", b"\n")
    require(sha(raw) == READINGS, "Archived readings changed")
    panel = json.loads(raw)
    for reading in panel["readings"].values():
        require(sha(panel["prompt"].encode()) == reading["prompt"], "Changed question")
    return panel


def extract(video: Path):
    import av
    from PIL import Image

    times = {t for slots, *_ in SLOTS.values() for t in slots}
    result = {}
    with av.open(video) as decoder:
        stream = decoder.streams.video[0]
        stream.cctx.thread_count = 1
        for frame in decoder.decode(stream):
            exact = frame.pts * frame.time_base * 1000
            if exact > max(times):
                break
            if exact not in times:
                continue
            require(
                exact not in result and (frame.width, frame.height) == (2688, 1520),
                "Changed decoded frame",
            )
            image = frame.to_image().crop(BOX).resize((640, 360), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            result[int(exact)] = buf.getvalue()
    require(set(result) == times, "The required original timestamps are not present")
    return result


def readings(source: Path):
    channels = {k: [] for k in range(1, 13)}
    with (source / WEIGHT).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if float(row["gondola"]) != 3 or float(row["shelf"]) != 5:
                continue
            plate = float(row["plate"])
            t = float(row["timestamp"]) - ORIGIN
            weight = float(row["reading"])
            require(plate in channels and isfinite(t) and isfinite(weight), "Bad sensor reading")
            channels[int(plate)].append((t, weight))
    for points in channels.values():
        require(
            len(points) == 1200
            and all(0 < b[0] - a[0] < 0.05 for a, b in zip(points, points[1:], strict=False)),
            "Sensor gap or reordered observations",
        )
    return channels


def measure(channels, windows):
    def samples(key, start):
        vals = [y for t, y in channels[key] if start <= t < start + 2]
        require(len(vals) == 120, "Incomplete scale window")
        return vals

    changes = []
    for key in range(1, 13):
        x, y = (median(samples(key, t)) for t in windows)
        changes.append(y - x)
    return {
        "starts": list(windows),
        "grams": [[round(x, 4) for x in samples(10, t)] for t in windows],
        "changes": [round(d, 3) for d in changes],
        "delta": round(changes[9], 3),
        "shelf": round(sum(changes), 3),
    }


def reference(source):
    with (source / PLAN).open(encoding="utf-8", newline="") as stream:
        rows = [
            r
            for r in csv.DictReader(stream)
            if tuple(float(r[key]) for key in ("Gondola", "Shelf", "Plate")) == (3, 5, 10)
        ]
    require(
        len(rows) == 1 and rows[0]["Name"] == "Chex Mix Traditional" and float(rows[0]["Weight"]) == 110,
        "Changed scale assignment",
    )
    return {"gondola": 3, "shelf": 5, "plate": 10, "name": rows[0]["Name"], "grams": 110}


def example(key, times, short, full, measurements, panel, frames, media):
    images = []
    for t in times:
        f = f"snack-{t:05d}.png"
        media[f] = frames[t]
        images.append({"file": f, "sha256": sha(frames[t]), "ms": t})
    calls = panel["readings"]
    for packet, idx in ((short, [0, 4]), (full, range(5))):
        require(
            calls[packet]["pictures"] == [images[i]["sha256"] for i in idx],
            f"Different pictures for {key}",
        )
    return {
        "pictures": images,
        "pair": calls[short]["answer"],
        "sequence": calls[full]["answer"],
        "scale": measurements,
    }


def rebuild(source: Path, root: Path = ROOT):
    for name, expected in DIGESTS.items():
        require(sha((source / name).read_bytes()) == expected, "Wrong source file " + name)
    panel = read_answers(root)
    sensors = readings(source)
    frames = extract(source / FILM)
    cases = {}
    media = {}
    for key, (times, short, full, windows) in SLOTS.items():
        cases[key] = example(key, times, short, full, measure(sensors, windows), panel, frames, media)
    data = {
        "schema": "sightline-shelf-scale/1",
        "credit": "Falcão, Ruiz, Hoskeri, Bannis, Pan, Noh & Zhang (2020). Data Visualization of Weight Sensor and Event Detection of Aifi Store. Zenodo. CC BY 4.0. Cropped, resized and sampled by Sightline.",
        "source": "https://doi.org/10.5281/zenodo.4300738",
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "originSource": "https://github.com/AutoCheckout-CMU/AutoCheckout/blob/master/competition/TestCaseStartTime.json",
        "fileHashes": DIGESTS,
        "crop": list(BOX),
        "origin": ORIGIN,
        "scope": "One deliberately selected example and an earlier interval at the same slot. The sensor windows are on a separate clock. No synchronized frame labels, purchase outcome or reliable customer gaze.",
        "reader": panel["reader"],
        "prompt": panel["prompt"],
        "reference": reference(source),
        "cases": cases,
    }
    return data, media


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument(
        "--write", action="store_true", help="Regenerate only the credited crops and public report."
    )
    opts = cli.parse_args()
    data, media = rebuild(opts.source)
    report = ROOT / "docs/shelf-scale.json"
    folder = ROOT / "demo/shelf-scale"
    if opts.write:
        folder.mkdir(exist_ok=True, parents=True)
        for name, raw in media.items():
            (folder / name).write_bytes(raw)
        report.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    require(json.loads(report.read_bytes()) == data, "Scale report differs")
    for name, raw in media.items():
        require(raw == (folder / name).read_bytes(), "Changed crop")
    print("Reproduced", len(media), "pictures, four archived readings and two scale comparisons.")
    for name, case in data["cases"].items():
        print(name, case["pair"], case["sequence"], case["scale"]["delta"], case["scale"]["shelf"])


if __name__ == "__main__":
    main()
