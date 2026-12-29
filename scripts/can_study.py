"""Fixed-camera transfer trials and pixel baselines. See docs/can-protocol.md."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = "799ca7cd98a1f71605e18a4e2a5193e8b89ea8d14d3ebefb3ffb1a5f0e122ed1"
REGISTER = (0, 13, 19, 32, 46, 56, 66, 76, 86, 100, 113, 119, 132)
ROUTES = ("AA", "AB", "BA", "BB")
FLAVOURS = ("berry", "apple", "orange")
SLOTS = {"A": (764, 220), "B": (762, 383)}
CROP = (512, 132, 480, 480)
FORMAT = (480, 480, 3)
QUESTIONS = ("position", "return", "direction", "pair", "history")
TOKENS = {
    "return": ("seen", "absent", "unknown"),
    "direction": ("out", "in", "still", "unknown"),
    "history": ("yes", "no", "unknown"),
}
TOKENS["pair"] = TOKENS["direction"]
SEED = 614329


def require(ok, why):
    if not ok:
        raise ValueError(why)


def replay_matches(actual, recorded):
    """Compare archived trials, allowing one unit in a rounded template score only."""
    if actual == recorded:
        return True
    if isinstance(actual, list) and isinstance(recorded, list):
        return len(actual) == len(recorded) and all(
            replay_matches(a, b) for a, b in zip(actual, recorded, strict=True)
        )
    if (
        not isinstance(actual, dict)
        or not isinstance(recorded, dict)
        or actual.keys() != recorded.keys()
    ):
        return False
    for key, value in actual.items():
        if key == "correlation" and {"x", "y"} <= actual.keys():
            # OpenCV CPU paths can round matchTemplate differently at the fifth decimal.
            # Coordinates (including a withheld location) and all decisions still match exactly.
            if not isinstance(value, float) or not isinstance(recorded[key], float):
                return False
            if not abs(value - recorded[key]) <= 0.00001 + 1e-15:
                return False
        elif not replay_matches(value, recorded[key]):
            return False
    return True


def sha(data):
    return hashlib.sha256(data).hexdigest()


def freeze(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        require(path.read_bytes() == data, "Would change a frozen input " + str(path))
    else:
        path.write_bytes(data)


def prompts(root=ROOT):
    protocol = (root / "docs/can-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    require(sha(protocol) == PROTOCOL, "Protocol changed")
    prefix, *leads = [line[2:] for line in protocol.decode().splitlines() if line.startswith("> ")]
    return {
        name: (prefix + "\n\n" + line + "\n").encode()
        for name, line in zip(QUESTIONS, leads, strict=True)
    }


def route(name, i):
    require(name in ROUTES and 0 <= i <= 132, "Unknown trajectory")
    if name == "AB":
        return i
    if name == "BA":
        return 132 - i
    j = min(i, 132 - i, 56)
    return j if name == "AA" else 132 - j


def cases(flavour):
    require(flavour in FLAVOURS, "Unknown flavour")
    for name in ROUTES:
        for count, indices in (("two", [0, 132]), ("five", [0, 32, 66, 100, 132])):
            yield (
                name + "_" + count,
                dict(
                    task="position",
                    route=name,
                    indices=indices,
                    expected=dict(start=name[0], end=name[1], flavour=flavour),
                ),
            )
    for name in ("AA", "BB"):
        visible = [0, 19, 56, 113, 132]
        grip = [0, 19, 32, 19, 0]
        for label, indices in (("pull", visible), ("grip", grip), ("approach", [0, 13, 19, 13, 0])):
            yield (
                name + "_" + label,
                dict(
                    task="return",
                    route=name,
                    indices=indices,
                    expected="seen" if label == "pull" else "absent",
                ),
            )
        for direction, indices in (("out", [0, 32, 46, 56, 132]), ("in", [0, 76, 86, 100, 132])):
            yield (
                name + "_" + direction,
                dict(task="direction", route=name, indices=indices, expected=direction),
            )
            yield (
                name + "_pair_" + direction,
                dict(task="pair", route=name, indices=indices[1:4:2], expected=direction),
            )
        for label, indices in (("witness", visible), ("gap", grip)):
            yield (
                name + "_" + label,
                dict(
                    task="history",
                    route=name,
                    indices=indices,
                    expected="yes" if label == "witness" else "unknown",
                ),
            )


def plan(flavour):
    rng = random.Random(SEED + FLAVOURS.index(flavour))
    tasks = []
    for name, case in cases(flavour):
        code = bytes(rng.getrandbits(8) for _ in range(6)).hex()
        ids = [route(case["route"], i) for i in case["indices"]]
        tasks.append(dict(name=name, code=code, source=ids, **case))
    rng.shuffle(tasks)
    require(len(tasks) == len({r["code"] for r in tasks}) == 26, "Repeated request")
    require(sorted(set(i for r in tasks for i in r["source"])) == list(REGISTER), "Different anchor set")
    return tasks


def filename(flavour, i):
    return f"{flavour}-{i:03}.webp"


def from_webp(path):
    bgr = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    require(bgr is not None and bgr.shape == FORMAT, "Wrong frame size")
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def encode_png(rgb):
    ok, data = cv2.imencode(
        ".png", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_PNG_COMPRESSION, 3]
    )
    require(ok, "PNG encoding failed")
    return data.tobytes()


def build(flavour, src, folder, root=ROOT):
    cv2.setNumThreads(1)
    texts = prompts(root)
    tasks = plan(flavour)
    x, y, w, h = CROP
    frames = {}
    output = {}
    for i in REGISTER:
        source = src / f"{i:04}.png"
        data = source.read_bytes()
        bgr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        require(bgr.shape == (720, 1280, 3), "Input resolution changed")
        crop = bgr[y : y + h, x : x + w]
        name = filename(flavour, i)
        ok, webp = cv2.imencode(".webp", crop, [cv2.IMWRITE_WEBP_QUALITY, 101])
        require(ok, "Could not encode lossless crop")
        dest = root / "demo" / "transfer" / name
        freeze(dest, webp.tobytes())
        rgb = from_webp(dest)
        require(np.array_equal(rgb, cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)), "WebP changed pixels")
        png = encode_png(rgb)
        frames[i] = png
        output[i] = dict(
            file=name,
            source=sha(data),
            rgb=sha(rgb.tobytes()),
            png=sha(png),
            webp=sha(dest.read_bytes()),
        )
    bundle = folder / flavour
    for item in tasks:
        dest = folder / "images" / item["code"]
        freeze(dest / "read.txt", texts[item["task"]])
        for idx, i in enumerate(item["source"], 1):
            freeze(dest / f"{idx}.png", frames[i])
    summary = dict(protocol=PROTOCOL, frames=output, requests=tasks)
    freeze(bundle / "key.json", json.dumps(summary, indent=2).encode() + b"\n")
    queue = [[item["code"], len(item["source"])] for item in tasks]
    freeze(bundle / "order.json", json.dumps(queue, indent=2).encode() + b"\n")
    print(flavour, len(queue), "trials. Key", sha((bundle / "key.json").read_bytes()))


def crop(rgb, x, y, w, h):
    return rgb[y - CROP[1] : y - CROP[1] + h, x - CROP[0] : x - CROP[0] + w]


def label_patch(rgb, slot):
    return crop(rgb, *SLOTS[slot], 44, 30)


def window(rgb, slot):
    h, s, v = cv2.split(cv2.cvtColor(label_patch(rgb, slot), cv2.COLOR_RGB2HSV))
    mask = (s >= 85) & (v >= 70)
    n = int(mask.sum())
    votes = Counter(
        "berry" if x < 7 or x >= 160 else "orange" if x < 35 else "apple" if x < 95 else "unknown"
        for x in h[mask].tolist()
    )
    best = votes.most_common(1)
    modal = best[0][0] if best and sum(k == best[0][1] for k in votes.values()) == 1 else "unknown"
    return dict(
        coverage=n / mask.size, modal=modal, flavour=modal if votes[modal] > n / 2 else "unknown"
    )


def seated(rgb):
    results = {s: window(rgb, s) for s in SLOTS}
    a, b = sorted(SLOTS, key=lambda s: -results[s]["coverage"])
    winner = results[a]
    if winner["coverage"] < 0.25 or winner["coverage"] - results[b]["coverage"] < 0.15:
        return dict(slot="unknown", flavour="unknown", modal="unknown", windows=results)
    return dict(slot=a, flavour=winner["flavour"], modal=winner["modal"], windows=results)


def difference(start, end):
    scores = {s: float(cv2.absdiff(label_patch(start, s), label_patch(end, s)).mean()) for s in SLOTS}
    return dict(mean_absolute=scores, changed=max(scores.values()) > 25)


def locate(template, rgb):
    search = crop(rgb, 660, 200, 186, 331)
    best = (-2.0, 0, 0)
    for scale in (1, 1.05, 1.1):
        w, h = round(44 * scale), round(30 * scale)
        probe = cv2.resize(template, (w, h), interpolation=cv2.INTER_LINEAR)
        response = cv2.matchTemplate(search, probe, cv2.TM_CCOEFF_NORMED)
        _, value, _, (x, y) = cv2.minMaxLoc(response)
        if value > best[0]:
            best = value, x + w / 2 + 660, y + h / 2 + 200
    value, x, y = best
    return dict(
        correlation=round(value, 5), x=x if value >= 0.40 else None, y=y if value >= 0.40 else None
    )


def baseline(task, frames):
    first = seated(frames[0])
    last = seated(frames[-1])
    slot = first["slot"]
    if task == "position":
        return dict(
            answer=dict(start=slot, end=last["slot"], flavour=first["flavour"]),
            modal=first["modal"],
            first=first,
            last=last,
            difference=difference(frames[0], frames[-1]),
        )
    if task == "pair":
        return None
    middle = seated(frames[2])
    diagnostic = "seen" if middle["slot"] == "unknown" else "absent"
    if slot == "unknown":
        return dict(answer="unknown", middle=diagnostic, track=[])
    template = label_patch(frames[0], slot)
    track = [locate(template, rgb) for rgb in frames]
    xs = [v["x"] for v in track]
    choice = "unknown"
    if task == "direction":
        if xs[1] is not None and xs[3] is not None:
            dx = xs[3] - xs[1]
            choice = "out" if dx <= -25 else "in" if dx >= 25 else "unknown"
    elif task in ("return", "history") and last["slot"] == slot:
        dxs = [x - SLOTS[slot][0] - 22 for x in xs[1:-1] if x is not None]
        if any(dx <= -55 for dx in dxs):
            choice = "seen" if task == "return" else "yes"
        elif len(dxs) == 3 and all(abs(dx) <= 15 for dx in dxs) and task == "return":
            choice = "absent"
    return dict(answer=choice, track=track, middle=diagnostic)


def unique(pairs):
    obj = dict(pairs)
    if len(pairs) != len(obj):
        raise ValueError("Duplicate field")
    return obj


def parse(task, answer):
    clean = answer.strip()
    if task == "position":
        try:
            row = json.loads(clean, object_pairs_hook=unique)
            if (
                isinstance(row, dict)
                and set(row) == {"start", "end", "flavour"}
                and all(row[k] in ("A", "B", "unknown") for k in ("start", "end"))
                and row["flavour"] in (*FLAVOURS, "unknown")
            ):
                return row, True
        except (ValueError, RecursionError):
            pass
        return dict(start="unknown", end="unknown", flavour="unknown"), False
    return (clean, True) if clean in TOKENS[task] else ("unknown", False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("flavour", choices=FLAVOURS)
    parser.add_argument("source", type=Path, help="Folder containing the full resolution source poses")
    parser.add_argument("--output", type=Path, default=ROOT / ".local" / "can")
    args = parser.parse_args()
    build(args.flavour, args.source, args.output)
