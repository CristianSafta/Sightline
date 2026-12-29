"""A paired question about observed customer activity after withdrawal.

All per-item files, including those produced here, are private research inputs.
"""

from __future__ import annotations

import argparse
import io
import json
import random
from collections import Counter
from zipfile import ZipFile

import cv2
import numpy as np

from tools.merl.prepare import (
    BASE,
    DOCS,
    LABEL_FILE,
    LABELS,
    OFFSETS,
    cues,
    digest,
    require,
    sample,
    save,
    sha,
)
from tools.merl.stream_prepare import encoded, keep

PROTOCOL = "d21e2a926be86125323f45fdaf65d06036cb064080d04ffa21aa7fb71a31e7df"
SEED = 2612409
FOLDER = BASE / "after"
SESSIONS = tuple((p, s) for p in range(27, 42) for s in range(1, 4 if p <= 32 else 3 if p == 41 else 2))
LABEL = {4: "product", 5: "shelf"}
VIEWS = {"still": (30,), "context": (-15, 0, 15, 30)}


def assignment():
    doc = (DOCS / "after-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    require(sha(doc) == PROTOCOL, "Different post-withdrawal protocol")
    leads = [line[2:] for line in doc.splitlines() if line.startswith(b"> ")]
    shared = cues()[1].split(b"\n\n")[1]
    texts = {v: lead + b"\n\n" + shared for v, lead in zip(VIEWS, leads, strict=True)}
    require(texts["still"] == cues()[1], "Still instruction drift")
    return texts


def annotated():
    from scipy.io import loadmat

    data = (BASE / (LABEL_FILE + ".zip")).read_bytes()
    require(sha(data) == LABELS, "Different reference")
    with ZipFile(io.BytesIO(data)) as archive:
        for person, session in SESSIONS:
            key = f"{person}_{session}"
            raw = archive.read(f"{LABEL_FILE}/{key}_label.mat")
            trial = loadmat(io.BytesIO(raw), variable_names=("tlabs",))["tlabs"]
            require(trial.shape == (5, 1), "Different vocabulary")
            yield person, session, [v.astype(np.int64) for v in trial.flat]


def eligible(groups, n, prior, counts):
    clock = np.zeros(n + 1, dtype=np.uint8)
    timeline = []
    for k, group in enumerate(groups, 1):
        for a, b in group.tolist():
            require(1 <= a <= b <= n, "Invalid clock")
            timeline.append((a, b, k))
            clock[a : b + 1] |= 1 << k
    timeline.sort()
    for i, (a, b, label) in enumerate(timeline):
        if label != 2:
            continue
        counts["withdrawals"] += 1
        if i + 1 >= len(timeline):
            counts["terminal"] += 1
            continue
        c, d, k = timeline[i + 1]
        if k not in LABEL:
            counts["other_next"] += 1
        elif c <= b:
            counts["overlap"] += 1
        elif c - b - 1 > 30:
            counts["gap"] += 1
        elif c > b + 20 or d < b + 40 or not np.all(clock[b + 20 : b + 41] == 1 << k):
            counts["unstable_next"] += 1
        elif a > b - 20 or not np.all(clock[b - 20 : b + 1] == 1 << 2):
            counts["unstable_before"] += 1
        elif any(a <= q <= d for q in prior):
            counts["previous"] += 1
        else:
            counts[LABEL[k]] += 1
            yield k, (a, b, c, d)


def choose(groups, person, session, n, counts):
    prior = set()
    if session == 1:
        for _, times in sample(groups, person, n):
            if times:
                prior.update(times[1] + j for j in OFFSETS)
    choices = {k: [] for k in LABEL}
    for k, (a, b, c, d) in eligible(groups, n, prior, counts):
        key = sha(f"inspect1/{person}/{session}/{k}/{a}/{b}/{c}/{d}".encode("ascii"))
        choices[k].append((key, [a, b, c, d]))
    if not all(choices.values()):
        counts["no_pair"] += 1
        return {}
    pair = {LABEL[k]: min(choices[k])[1] for k in LABEL}
    require(abs(pair["product"][1] - pair["shelf"][1]) >= 46, "Overlapping pairs")
    counts["pairs"] += 1
    return pair


def decode(cap, n, frames):
    pictures = {}
    for i in range(1, n + 1):
        require(cap.grab(), "Truncated session")
        if i in frames:
            ok, frame = cap.retrieve()
            require(ok and frame.shape == (680, 920, 3), "Expected original overhead camera")
            pictures[i] = encoded(frame)
    require(set(pictures) == frames and not cap.grab(), "Bad frame count")
    return pictures


def packets(write=False):
    cv2.setNumThreads(1)
    prompts = assignment()
    rng = random.Random(SEED)
    plan, order, seen, sources = {}, [], set(), {}
    summaries = {"first": Counter(), "later": Counter()}
    for person, session, labels in annotated():
        group = f"{person}_{session}"
        path = BASE / (group + "_crop.mp4")
        cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
        try:
            require(
                cap.isOpened() and [cap.get(i) for i in (3, 4, 5)] == [920, 680, 30], "Different camera"
            )
            n = int(cap.get(7))
            sources[group] = dict(sha=sha(path.read_bytes()), frames=n)
            pair = choose(labels, person, session, n, summaries["first" if session == 1 else "later"])
            if not pair:
                continue
            requested = {times[1] + t for times in pair.values() for t in VIEWS["context"]}
            pictures = decode(cap, n, requested)
        finally:
            cap.release()
        for label, times in pair.items():
            for view, offsets in VIEWS.items():
                key = bytes(rng.getrandbits(8) for _ in range(6)).hex()
                require(key not in plan, "Repeated key")
                data = [pictures[times[1] + t] for t in offsets]
                hashes = list(map(sha, data))
                require(tuple(hashes) not in seen, "Duplicated request")
                seen.add(tuple(hashes))
                folder = FOLDER / "images" / key
                if write:
                    folder.mkdir(exist_ok=True, parents=True)
                files = {"read.txt": prompts[view], **{f"{j}.png": png for j, png in enumerate(data, 1)}}
                for name, blob in files.items():
                    if write:
                        keep(folder / name, blob)
                    else:
                        require((folder / name).read_bytes() == blob, "Packet changed")
                require(set(p.name for p in folder.iterdir()) == set(files), "Unexpected packet files")
                plan[key] = dict(
                    person=person,
                    session=session,
                    interval=times,
                    label=label,
                    view=view,
                    images=hashes,
                    instruction=sha(prompts[view]),
                )
                order.append([key, len(data)])
    rng.shuffle(order)
    book = dict(protocol=PROTOCOL, seed=SEED, sources=sources, counts=summaries, plan=plan)
    for name, data in (("key", book), ("order", order)):
        if write:
            save(FOLDER / (name + ".json"), data)
        require(json.loads((FOLDER / (name + ".json")).read_bytes()) == data, "Different trial")
    require({p.name for p in (FOLDER / "images").iterdir()} == set(plan), "Unscheduled folder")
    print("Presentations", len(plan), "book", digest(book), "order", digest(order))
    print(summaries)
    print("People", len({v["person"] for v in plan.values()}))
    return book, order


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    packets(parser.parse_args().write)
