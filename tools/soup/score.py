"""Evidence for the tabletop experiment, with independent withholding and visibility decisions."""

from __future__ import annotations

import argparse
import base64
import json
import math
import zlib
from itertools import groupby

import cv2
import numpy as np

from tools.soup.cases import BASE, PLAN, REF_SHA, SCENES, cases, cue, keep, sequence, sha, token
from tools.soup.evidence import SOURCE_PATCH, Film
from tools.soup.source import CACHE, CAN, ROOT, need

METHODS = ("fixed", "color", "dino", "astra", "fallback", "agreement", "color_dino", "color_astra")
SUBSETS = ("solo", "held")
FINDER = "4dc587975432813b852f155793e2694a0387be158faff0ccd6660084332899a6"
REPORT = "f8174688aa12fb293527bfa08a5e396cb44633f20d9dd93fa3adee9670c6bde6"


def dump(data):
    return (json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def unique(pairs):
    need(len(dict(pairs)) == len(pairs), "Repeated field")
    return dict(pairs)


def inside(x, y):
    return type(x) is int and type(y) is int and 0 <= x < 640 and 0 <= y < 480


def parse(reply):
    try:
        obj = json.loads(reply, object_pairs_hook=unique)
        need(isinstance(obj, dict) and set(obj) == {"x", "y"}, "Incorrect schema")
        x, y = obj["x"], obj["y"]
        if x is None and y is None:
            return None
        need(inside(x, y), "Outside picture")
        return [x, y]
    except (TypeError, ValueError):
        return "invalid"


def inputs(subset):
    folder = CACHE / subset / "trial"
    prompt = cue()
    deck = json.loads((folder / "order.json").read_bytes())
    need(len(deck) == len(set(deck)) == len(cases(subset)), "Missing query")
    for key, (scene, i) in zip(deck, sequence(subset), strict=True):
        path = folder / "images" / key
        source = (path / "1.png").read_bytes()
        query = (path / "2.png").read_bytes()
        need(sha(source) == REF_SHA and token(prompt, sha(query)) == key, "Changed picture")
        need((path / "read.txt").read_bytes() == prompt, "Changed query")
        yield (scene, i), key, source, query


def decode(data):
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    need(image.shape == (480, 640, 3), "Image size")
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)


def freeze_readers(subset):
    trial = CACHE / subset / "trial"
    n = len(cases(subset))
    records = json.loads((trial / f"receipts-{n}.json").read_bytes())
    need(len({r["threadId"] for r in records.values()}) == len(records) == n, "One reading per context")
    result = {}
    for j, (_, key, _, query) in enumerate(inputs(subset), 1):
        r = records[str(j)]
        need(r["key"] == key and r["model"] == "gpt-6.3-astra", "Changed context")
        result[key] = dict(
            query=sha(query), text=r["final"][0] if r["ok"] and len(r["final"]) == 1 else None
        )
    data = dump(result)
    keep(trial / "replies.json", data)
    print(
        subset,
        len(result),
        sha(data),
        sum(parse(r["text"]) == "invalid" for r in result.values()),
        "invalid",
    )


def check_finder(root=ROOT):
    need(
        sha((root / "tools/soup/finder.py").read_bytes().replace(b"\r\n", b"\n")) == FINDER,
        "Local methods changed",
    )
    need(SOURCE_PATCH == {"left": 316, "top": 306, "w": 32, "h": 22}, "Reference print changed")


def freeze_local(subset):
    check_finder()
    from tools.soup.finder import ColorFinder, DinoFinder

    cv2.setNumThreads(1)
    trial = CACHE / subset / "trial"
    results = {}
    finders = None
    for idx, (_, key, reference, query) in enumerate(inputs(subset)):
        if finders is None:
            img = decode(reference)
            finders = {"color": ColorFinder(img, SOURCE_PATCH), "dino": DinoFinder(img, SOURCE_PATCH)}
        out = results[key] = {"query": sha(query)}
        for name, finder in finders.items():
            pred = finder.predict(decode(query))
            out[name] = {
                "point": list(pred.point) if pred.point is not None else None,
                "score": round(float(pred.score), 7),
            }
        if not (idx + 1) % 8:
            print(idx + 1, flush=True)
    data = dump(results)
    keep(trial / "local.json", data)
    print(subset, len(results), sha(data), flush=True)


def stored_mask(binary):
    need(binary.shape == (480, 640), "Mask size")
    packed = np.packbits(binary).tobytes()
    return base64.b64encode(zlib.compress(packed, 9)).decode("ascii")


def read_mask(encoded):
    packed = zlib.decompress(base64.b64decode(encoded, validate=True))
    need(len(packed) == 38400, "Mask payload")
    return np.unpackbits(np.frombuffer(packed, np.uint8)).reshape(480, 640)


def reference_row(flag_in, flag_mask, data):
    mask = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    return dict(
        in_image=bool(flag_in), visible=bool(flag_mask), png=sha(data), mask=stored_mask(mask > 0)
    )


def references(subset):
    if subset == "solo":
        with Film("solo") as film:
            a, b = film.flags()
            for _, i in cases(subset):
                yield reference_row(a[i], b[i], film.content(f"masks/{CAN}/{i:06}.png"))
    else:
        for scene, i in cases(subset):
            if CAN not in scene:
                yield None
                continue
            folder = CACHE / "truth" / BASE / scene
            a = np.load(
                folder / "is_obj_in_image_labels" / CAN / "is_obj_in_image.npy", allow_pickle=False
            )
            b = np.load(folder / "is_mask_visible" / CAN / "is_mask_visible.npy", allow_pickle=False)
            need(a.size == b.size == SCENES[scene], "Flags length")
            yield reference_row(
                a.ravel()[i], b.ravel()[i], (folder / "masks" / CAN / f"{i:06}.png").read_bytes()
            )


SECONDARY = "d89056ddc9a98a707d8b721162175ff94347d521c284698f34a23960e343094e"
LOCAL = {
    "solo": "ce723475b0dd70425930c1f8cc0b2b0abecef793c3981ecdf7109e5e1a3c1b39",
    "held": "807ceb356c2eb8d22db661988f2407b0f09b801a08d5a55aeecc303ca4fd8bb5",
}
ORDER = {
    "solo": "bfb826243ca6dfd33bc78b8c74863256a5f5c9d149b780bc518ac4d4a535254b",
    "held": "826418ad693c55e20b3af1de3cf84adc7cc8aa3a77954db047518bba0cd2789a",
}


def decide(color, dino, astra):
    for point in (color, dino):
        need(
            point is None or isinstance(point, list) and len(point) == 2 and inside(*point),
            "Invalid local point",
        )
    agree = None
    if dino is not None:
        if astra == "invalid":
            agree = "invalid"
        elif astra is not None and math.dist(dino, astra) <= 32:
            agree = dino
    return dict(
        fixed=[332, 317],
        color=color,
        dino=dino,
        astra=astra,
        fallback=dino if dino is not None else astra,
        agreement=agree,
        color_dino=color if color is not None else dino,
        color_astra=color if color is not None else astra,
    )


def grade(point, kind, mask):
    if point == "invalid":
        return "invalid"
    if point is None:
        return "withheld"
    if kind == "distractor":
        return "false"
    need(inside(*point), "Invalid coordinate")
    return "hit" if mask[point[1], point[0]] else "off"


def summary(rows):
    stats = {}
    groups = {
        kind: [r for r in rows if r["kind"] == kind] for kind in ("target", "distractor", "excluded")
    }
    for method in METHODS:

        def count(kind, grade, m=method):
            return sum(r["answers"][m]["grade"] == grade for r in groups[kind])

        extra = dict()
        if method in ("fallback", "agreement", "color_dino", "color_astra"):
            first = "dino" if method in ("fallback", "agreement") else "color"
            extra["second_calls"] = sum(
                (r["answers"][first]["point"] is None) != (method == "agreement") for r in rows
            )
        stats[method] = dict(
            hit=count("target", "hit"),
            miss=count("target", "withheld"),
            wrong=count("target", "off"),
            false=count("distractor", "false"),
            absent=count("distractor", "withheld"),
            excluded_on=count("excluded", "hit"),
            excluded_off=count("excluded", "off"),
            invalid=sum(r["answers"][method]["grade"] == "invalid" for r in rows),
            **extra,
        )
    pairs = {}
    for kind, good in [("target", "hit"), ("distractor", "withheld")]:
        pairs[kind] = {}
        for method in ("fixed", "color", "dino"):
            results = {"both": 0, "neither": 0, "astra_only": 0, "local_only": 0}
            for row in groups[kind]:
                a = row["answers"]["astra"]["grade"] == good
                b = row["answers"][method]["grade"] == good
                results[
                    "both" if a and b else "astra_only" if a else "local_only" if b else "neither"
                ] += 1
            pairs[kind][method] = results
    return dict(count={k: len(v) for k, v in groups.items()}, metrics=stats, pairs=pairs)


def score(subset, replies, local, ref, root=ROOT):
    prompt = cue(root)
    need(sha(dump(local)) == LOCAL[subset], "Local decisions changed")
    order = [token(prompt, replies[j]["query"]) for j in replies]
    # Rebuild the queue from table order. No scene or expected labels used by inference.
    deck = [token(prompt, ref[item]["query"]) for item in sequence(subset)]
    need(
        len(deck) == len(set(deck)) == len(replies) == len(local) and set(order) == set(deck),
        "Queries mismatch",
    )
    need(sha((json.dumps(deck) + "\n").encode()) == ORDER[subset], "Original queue changed")
    records = []
    for scene, i in cases(subset):
        truth = ref[scene, i]
        key = token(prompt, truth["query"])
        base = local[key]
        astra = replies[key]
        need(base["query"] == astra["query"] == truth["query"], "Image mismatch")
        reference = truth["reference"]
        need((reference is not None) == (CAN in scene), "Absent metadata")
        mask = None
        kind = "distractor"
        if reference is not None:
            mask = read_mask(reference["mask"])
            kind = "target" if reference["in_image"] and reference["visible"] else "excluded"
        replies_for = decide(base["color"]["point"], base["dino"]["point"], parse(astra["text"]))
        answers = {k: dict(point=v, grade=grade(v, kind, mask)) for k, v in replies_for.items()}
        records.append(
            dict(
                scene=scene,
                frame=i,
                key=key,
                raw=astra["text"],
                kind=kind,
                color=base["color"],
                dino=base["dino"],
                answers=answers,
                **truth,
            )
        )
    return dict(
        cases=records,
        totals=summary(records),
        by_scene={
            scene: summary(list(group)) for scene, group in groupby(records, key=lambda r: r["scene"])
        },
    )


def from_run(subset):
    trial = CACHE / subset / "trial"
    raw = json.loads((trial / "replies.json").read_bytes())
    local = json.loads((trial / "local.json").read_bytes())
    ordered = dict(zip(sequence(subset), json.loads((trial / "order.json").read_bytes()), strict=True))
    refs = {
        item: dict(query=raw[ordered[item]]["query"], reference=ref)
        for item, ref in zip(cases(subset), references(subset), strict=True)
    }
    return score(subset, raw, local, refs)


def replay(subset, block, root):
    local = {}
    replies = {}
    refs = {}
    for row in block["cases"]:
        key = row["key"]
        replies[key] = dict(query=row["query"], text=row["raw"])
        local[key] = {k: row[k] for k in ("query", "color", "dino")}
        refs[row["scene"], row["frame"]] = {k: row[k] for k in ("query", "reference")}
    check = score(subset, replies, local, refs, root)
    need(check == block, "Product location replay mismatch")


def verify(root=ROOT):
    check_finder(root)
    need(
        sha((root / "docs/recovery-routing.md").read_bytes().replace(b"\r\n", b"\n")) == SECONDARY,
        "Routing rules changed",
    )
    data = (root / "docs/recovery-results.json").read_bytes().replace(b"\r\n", b"\n")
    need(sha(data) == REPORT, "Location decisions changed")
    report = json.loads(data)
    for s in SUBSETS:
        replay(s, report[s], root)
    return report["held"]["totals"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    opt = parser.add_mutually_exclusive_group()
    opt.add_argument("--local", choices=SUBSETS)
    opt.add_argument("--readers", choices=SUBSETS)
    opt.add_argument("--collect", action="store_true")
    args = parser.parse_args()
    if args.local:
        freeze_local(args.local)
    elif args.readers:
        freeze_readers(args.readers)
    elif args.collect:
        report = dict(
            schema="sightline-relocate/1",
            origin="Codex",
            model="gpt-6.3-astra",
            protocol=PLAN,
            secondary=SECONDARY,
            finder=FINDER,
            reference=REF_SHA,
        )
        for s in SUBSETS:
            report[s] = from_run(s)
            replay(s, report[s], ROOT)
            print(s, report[s]["totals"])
        data = dump(report)
        keep(CACHE / "study.json", data)
        print(sha(data))
    else:
        print(json.dumps(verify(), indent=2))
