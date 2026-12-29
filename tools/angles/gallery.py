"""Post-hoc sensitivity to the first picture, plus reviewed, lossless shelf-only excerpts."""

from __future__ import annotations

import argparse
import io
from collections import deque

import av
import cv2
import numpy as np
from PIL import Image

from tools.angles import measure, readings, score, source, trial
from tools.packs.cases import dump, keep, need, normalized, sha
from tools.packs.embed import ROOT

CASES = (
    ("P07_P08", 51, 3, "edge"),
    ("P17_P18", 36, 1, "rim"),
    ("P17_P18", 146, 3, "fold"),
    ("P07_P08", 16, 1, "pot"),
    ("P07_P08", 61, 3, "wait"),
)
STARTS = {"earlier": -15, "before": 0, "after": 180}
# Do not export the earlier image of the pot, where the participant is initially in frame.
ORIGIN = "https://doi.org/10.5281/zenodo.7895500"
MANIFEST = "ee392d82db8a14c43392620e020683197a10e87ea5cf7459a2c8a7440b8ee5f6"


def openings(state, regions, start):
    """Check if the same pixels also differ from the shelf half a second earlier."""

    def persistent(offset):
        return np.logical_and.reduce(
            [
                measure.changed(
                    state[start + s + offset], state[start + s + 150], state[start + s + 180]
                )
                for s in measure.SHIFT
            ]
        )

    original = persistent(0)
    early = persistent(-15)
    return dict(
        original=measure.fractions(regions, original),
        earlier=measure.fractions(regions, early),
        intersection=measure.fractions(regions, original & early),
    )


def slots(pair):
    return {
        30 * (t - 5) + delta: (key, time)
        for p, t, _, key in CASES
        if p == pair
        for time, delta in STARTS.items()
        if key != "pot" or time != "earlier"
    }


def run(member):
    source.verify(member, member.path)
    pair, camera = member.pair, member.camera
    regions = measure.patches(pair, camera)
    relevant = np.any(regions, axis=0)
    means = {}
    geometry = measure.clip_geometry(camera)
    initial = measure.starts(pair)
    points = {t + u + s for t in initial for s in measure.SHIFT for u in (-15, 0, 150, 180)}
    wants = {x - i for x in points for i in range(7)}
    need(min(wants) >= 0, "Early comparison needs pre-roll")
    saved = slots(pair)
    frames = {}
    history = deque(maxlen=7)
    count = 0
    with av.open(str(member.path)) as container:
        stream = container.streams.video[0]
        codec = stream.cctx if hasattr(stream, "cctx") else stream.codec_context
        codec.thread_count = 2
        codec.thread_type = "AUTO"
        for i, f in enumerate(container.decode(stream)):
            need(f.pts * f.time_base * 30 == i, "Unexpected frame")
            count += 1
            if i not in saved and (camera == 1 or i not in wants):
                continue
            image = f.to_ndarray(format="bgr24")
            if i in saved:
                frames[saved[i]] = measure.crop(image, geometry)
            if camera == 1 or i not in wants:
                continue
            small = cv2.resize(image, (640, 360), interpolation=cv2.INTER_AREA)
            history.append((i, small[relevant]))
            if i in points:
                need(history[0][0] == i - 6, "Gapped median")
                means[i] = np.zeros_like(small)
                means[i][relevant] = np.median(np.stack([x for _, x in history]), axis=0).astype(
                    np.uint8
                )
    need(count == measure.FRAMES[pair] and len(frames) == len(saved), "Incomplete roll")
    metrics = {i // 30 + 5: openings(means, regions, i) for i in initial} if camera == 2 else {}
    return frames, metrics


def webp(array):
    buffer = io.BytesIO()
    rgb = cv2.cvtColor(array, cv2.COLOR_BGR2RGB)
    image = Image.fromarray(rgb)
    image.save(buffer, format="WEBP", lossless=True, method=6, exact=True)
    value = buffer.getvalue()
    with Image.open(io.BytesIO(value)) as check:
        need(np.array_equal(np.asarray(check), rgb), "Lossy conversion")
    return value


def render(root=ROOT, *, write=False):
    cv2.setNumThreads(1)
    entries = {}
    comparison = {}
    for (pair, camera), member in trial.SOURCES.items():
        images, calculated = run(member)
        for time, result in calculated.items():
            comparison[pair, time] = result
        for index, (label, moment) in slots(pair).items():
            image = images[label, moment]
            binary = webp(image)
            name = f"angle-{label}-{camera}-{moment}.webp"
            if write:
                keep(root / "demo/angles" / name, binary)
            entries[name] = dict(
                pair=pair,
                camera=camera,
                index=index,
                width=image.shape[1],
                height=image.shape[0],
                bytes=len(binary),
                sha256=sha(binary),
                pixels=sha(image.tobytes()),
            )
    rows = [dict(pair=p, t=t, **data) for (p, t), data in sorted(comparison.items())]
    result = dict(
        version="sightline-angles-media/1",
        source=ORIGIN,
        license="https://creativecommons.org/licenses/by/4.0/",
        adaptation="Masked native shelf regions from decoded RGB frames, lossless WebP. No audio.",
        readouts=readings.OBSERVATIONS,
        frames=entries,
        comparison=rows,
        cases=[dict(pair=p, t=t, row=row, key=key) for p, t, row, key in CASES],
    )
    if write:
        keep(root / "docs/angles-media.json", dump(result))
    return result


def verify(root=ROOT):
    raw = normalized(root / "docs/angles-media.json")
    need(sha(raw) == MANIFEST, "Gallery changed")
    data = readings.read(root / "docs/angles-media.json")
    need(data["readouts"] == readings.OBSERVATIONS, "Wrong study")
    rows = score.verify(root)["rows"]
    for x, y in zip(rows, data["comparison"], strict=True):
        need((x["pair"], x["t"]) == (y["pair"], y["t"]), "Incorrect clock")
        need(x["pixels"]["stable"] == y["original"], "Original measurement mismatch")
        for a, b, c in zip(y["original"], y["earlier"], y["intersection"], strict=True):
            need(0 <= c <= min(a, b) <= max(a, b) <= 1, "Inconsistent change mask")
    expected = {(s.pair, s.camera, index) for s in source.MEMBERS for index in slots(s.pair)}
    need(len(expected) == len(data["frames"]) == 28, "Incomplete gallery")
    for name, record in data["frames"].items():
        pair, camera, index = (record[k] for k in ("pair", "camera", "index"))
        expected.remove((pair, camera, index))
        image = (root / "demo/angles" / name).read_bytes()
        need(len(image) == record["bytes"] and sha(image) == record["sha256"], "Wrong shelf bytes")
        with Image.open(io.BytesIO(image)) as src:
            need(
                src.format == "WEBP" and src.size == (record["width"], record["height"]),
                "Wrong shelf image",
            )
            bgr = cv2.cvtColor(np.asarray(src), cv2.COLOR_RGB2BGR)
            mask = measure.clip_geometry(camera)[1]
            need(not np.any(bgr[mask == 0]), "Unmasked background")
            need(sha(bgr.tobytes()) == record["pixels"], "Changed shelf pixels")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true")
    group.add_argument("--local", action="store_true")
    args = parser.parse_args()
    if args.write:
        result = render(write=True)
        print(sha(dump(result)), sum(v["bytes"] for v in result["frames"].values()))
    else:
        result = verify()
        if args.local:
            need(result == render(), "Could not reproduce shelf gallery")
        print(
            "Verified", len(result["frames"]), "masked crops and", len(result["comparison"]), "rechecks"
        )
