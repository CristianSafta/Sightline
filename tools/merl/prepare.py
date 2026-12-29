"""Build the MERL pilot or held-out action study, keeping frames and the reference key private."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import random
import zipfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
BASE = ROOT / ".local" / "merl"
PROTOCOL = "0a7841f7e1f04ad7d2931c330baabca569f1e1e2eb63d650ba770f76e8f68aa0"
LABELS = "2c9e582e87b991da2d459fb108a681318c917bc723d8ce7fb16b84a68cf70041"
LABEL_FILE = "Labels_MERL_Shopping_Dataset"
PANEL = BASE / "pilot"
CLASSES = ("other", "reach", "withdraw", "inside", "product", "shelf")
OFFSETS = (-8, -4, 0, 4, 8)
SEED = 9497121
TEST_SEED = 6126127
TEST_PROTOCOL = "b9d3a73fd8598cb7b5b9a6c0f02c5feaa501b508bab84d069c28a493a1ca6afd"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(obj):
    return sha(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode())


def require(test, message):
    if not test:
        raise ValueError(message)


def save(path, obj):
    target = json.dumps(obj, indent=2, ensure_ascii=False).encode() + b"\n"
    if path.exists():
        require(target == path.read_bytes(), "Reproduction differs from frozen output " + path.name)
    else:
        path.write_bytes(target)


def open_data(folder, subjects=range(21, 27)):
    from scipy.io import loadmat

    raw = (folder / (LABEL_FILE + ".zip")).read_bytes()
    require(sha(raw) == LABELS, "Different MERL Shopping annotations.")
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        for subject in subjects:
            member = f"{LABEL_FILE}/{subject}_1_label.mat"
            with io.BytesIO(zf.read(member)) as f:
                mats = loadmat(f, variable_names=("tlabs",))["tlabs"]
            require(mats.shape == (5, 1), "Wrong action list")
            yield subject, [a.astype(np.int64) for a in mats.flat]


def eligible_runs(groups, subject, n):
    labels = np.zeros((n, 5), np.uint8)
    for i, g in enumerate(groups):
        for a, b in g:
            require(1 <= a <= b <= n, "Check original label timing.")
            labels[a - 1 : b, i] = 1
    count = labels.sum(1)
    merged = np.select([count == 0, count > 1], [0, -1], default=labels.argmax(1) + 1)
    edges = np.r_[0, np.flatnonzero(merged[1:] != merged[:-1]) + 1, n]
    runs = {k: [] for k in range(6)}
    for left, right in zip(edges[:-1], edges[1:], strict=True):
        k = int(merged[left])
        if k < 0 or (k == 0 and (left == 0 or right == n)) or right - left < 21:
            continue
        start, stop = int(left) + 1, int(right)
        runs[k].append([sha(f"merl1/{subject}/{k}/{start}/{stop}".encode("ascii")), start, stop])
    return runs, merged


def sample(groups, subject, n):
    runs, merged = eligible_runs(groups, subject, n)
    for k, choices in runs.items():
        if not choices:
            yield k, None
        else:
            _, a, b = min(choices)
            t = (a + b) // 2
            require(
                t - 8 >= a + 2 and t + 8 <= b - 2 and np.all(merged[t - 9 : t + 8] == k), "Bad interval"
            )
            yield k, (a, t, b)


def images(clip, groups, subject):
    video = cv2.VideoCapture(str(clip), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    require(
        video.isOpened() and video.get(5) == 30 and [video.get(i) for i in [3, 4]] == [920, 680],
        "Wrong source format",
    )
    n = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
    selected = list(sample(groups, subject, n))
    requested = {item[1] + offset for _, item in selected if item for offset in OFFSETS}
    decoded = {}
    for idx in range(1, n + 1):
        require(video.grab(), "Truncated video")
        if idx in requested:
            ok, raw = video.retrieve()
            require(ok and raw.shape == (680, 920, 3), "Bad source frame")
            ok, data = cv2.imencode(".png", raw, [cv2.IMWRITE_PNG_COMPRESSION, 3])
            require(ok, "Could not encode PNG")
            decoded[idx] = data.tobytes()
    require(not video.grab() and requested == set(decoded), "Incorrect frame count")
    video.release()
    return selected, decoded


def cues():
    def task(name, check):
        p = (DOCS / name).read_bytes().replace(b"\r\n", b"\n")
        require(sha(p) == check, "Changed assignment.")
        return [s[2:] for s in p.decode("utf-8").splitlines() if s.startswith("> ")]

    one, five, common = task("action-protocol.md", PROTOCOL)
    (two,) = task("action-test-protocol.md", TEST_PROTOCOL)
    return {
        n: (lead + "\n\n" + common + "\n").encode("ascii") for n, lead in ((1, one), (2, two), (5, five))
    }


def prepare(folder=BASE, output=PANEL, *, test=False):
    require(
        sha((DOCS / "action-protocol.md").read_bytes().replace(b"\r\n", b"\n")) == PROTOCOL,
        "MERL plan changed",
    )
    cv2.setNumThreads(1)
    prompts = cues()
    subjects = range(27, 42) if test else range(21, 27)
    protocol = TEST_PROTOCOL if test else PROTOCOL
    seed = TEST_SEED if test else SEED
    rng = random.Random(seed)
    ids = list(range(1, 1 + len(subjects) * 6))
    rng.shuffle(ids)
    order = []
    plan = {}
    missing = []
    sources = {}
    output.mkdir(exist_ok=True, parents=True)
    trials = output / "images"
    trials.mkdir(exist_ok=True)
    for s, labels in open_data(folder, subjects):
        video = folder / f"{s}_1_crop.mp4"
        sources[s] = sha(video.read_bytes())
        selected, decoded = images(video, labels, s)
        for number, interval in selected:
            item = ids.pop()
            if not interval:
                missing.append([s, CLASSES[number]])
                continue
            a, t, b = interval
            frames = [decoded[t + i] for i in OFFSETS]
            modes = {"still": frames[2:3], "forward": frames}
            if test:
                modes = {"still": frames[2:3], "ends": frames[::4], "forward": frames}
            elif number in (1, 2):
                modes["reverse"] = frames[::-1]
            for mode, seq in modes.items():
                code = bytes(rng.getrandbits(8) for _ in range(6)).hex()
                require(code not in plan, "Duplicate key")
                hashes = [sha(blob) for blob in seq]
                dest = trials / code
                dest.mkdir(exist_ok=True)
                prompt = dest / "read.txt"
                if prompt.exists():
                    require(prompt.read_bytes() == prompts[len(seq)], "Prompt differs.")
                else:
                    prompt.write_bytes(prompts[len(seq)])
                for i, png in enumerate(seq, 1):
                    path = dest / f"{i}.png"
                    if path.exists():
                        require(path.read_bytes() == png, "Different frame bytes")
                    else:
                        path.write_bytes(png)
                plan[code] = dict(
                    item=item,
                    subject=s,
                    source=CLASSES[number],
                    interval=interval,
                    view=mode,
                    expected=CLASSES[3 - number if mode == "reverse" else number],
                    images=hashes,
                    check=digest(hashes),
                )
                order.append([code, len(seq)])
        print(s, len(decoded), "decoded images", flush=True)
    rng.shuffle(order)
    save(
        output / "key.json",
        dict(protocol=protocol, seed=seed, sources=sources, plan=plan, missing=missing),
    )
    save(output / "order.json", order)
    print("Presentations", len(plan), "key", digest(plan), "missing", missing, flush=True)
    print(
        "Order",
        digest(order),
        "unique requests",
        len(set(t["check"] for t in plan.values())),
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=BASE, type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    prepare(args.source, args.output or (BASE / "held" if args.test else PANEL), test=args.test)
