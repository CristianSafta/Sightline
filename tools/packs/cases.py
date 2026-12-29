"""Choose balanced, non-repeating store photographs for incomplete catalogues."""

from __future__ import annotations

import io
import json
import random
from collections import Counter
from pathlib import Path

from PIL import Image

from tools.packs.classify import FAMILIES
from tools.packs.embed import DATA, OUT, ROOT, read, sha

PLAN = "1da48b7147e178476ae4ae2c264c9580552ae2b1e274a85ce115b5ccf26f3a13"
EXTRACT = "272dde27cf0f6ec0ee5ba323d27b7892ee7f3101fccac99d7545352dcc3701bb"
LOCAL = "e7269eff18857dd26ef8b7dd499cd9810511a853058c7ac99cc9be617cafb9cd"
TEST = "9a464934780665c0024db405571c0dd2d149488a245f476557de7f1c31cf8a93"
FOLDER = OUT / "trial"
LETTERS = "ABC"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def dump(item):
    return (json.dumps(item, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def normalized(path: Path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def keep(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        need(path.read_bytes() == data, "A previous file differs: " + path.name)
    else:
        with path.open("xb") as output:
            output.write(data)


def terms(root: Path = ROOT):
    raw = normalized(root / "docs/cartons-protocol.md")
    need(sha(raw) == PLAN, "Catalogue protocol changed")
    need(sha(normalized(root / "tools/packs/embed.py")) == EXTRACT, "Embedding implementation changed")
    need(sha(normalized(root / "tools/packs/classify.py")) == LOCAL, "Classifier changed")
    names = {}
    prompts = []
    families = {}
    for row in raw.decode().splitlines():
        if row.startswith("> "):
            prompts.append(row[2:])
        if row.startswith(("| God Morgon ", "| Tropicana ", "| Arla ")):
            _, label, numbers, words, _ = row.split("|")
            ids = tuple(map(int, numbers.split(",")))
            need(ids in FAMILIES, "Unexpected family")
            for category, name in zip(ids, words.strip().split(" / "), strict=True):
                families[category] = label.strip()
                names[category] = name
    need(len(prompts) == 2 and len(names) == 15, "Missing question or products")
    return ("\n\n".join(prompts) + "\n"), families, names


def cue(spec, omitted, options):
    template, groups, names = spec
    text = " | ".join(f"{LETTERS[i]} = {names[label]}" for i, label in enumerate(options))
    return template.replace("FAMILY", groups[omitted]).replace("OPTIONS", text).encode("ascii")


def draw(labels):
    need(len(labels) == 781 and set(labels) == set(range(28, 59)), "Expected original package labels")
    rng = random.Random(2638711)
    letter = random.Random(2638712)
    banks = {}
    for family in FAMILIES:
        for label in family:
            rows = [j for j, t in enumerate(labels) if t == label]
            rng.shuffle(rows)
            banks[label] = rows
    deck = []
    for k in sorted(banks):
        options = [i for fam in FAMILIES if k in fam for i in fam if i != k]
        letter.shuffle(options)
        positive = [i for i in options for _ in range(1 if len(options) == 3 else 2)]
        for target in positive + [k] * len(positive):
            need(len(banks[target]) > 0, "Insufficient examples")
            deck.append(dict(index=banks[target].pop(0), omitted=k, target=target, options=options))
    random.Random(2638713).shuffle(deck)
    need(len(set(x["index"] for x in deck)) == len(deck) == 96, "Queue size")
    need(sum(t["omitted"] == t["target"] for t in deck) == 48, "Incorrect balance")
    return deck


def select():
    need(sha(normalized(DATA / "test.txt")) == TEST, "Test manifest changed")
    rows = read(DATA, "test")
    labels = [label for _, label, _ in rows]
    return rows, labels, draw(labels)


def png_bytes(jpeg):
    with Image.open(io.BytesIO(jpeg)) as image:
        need(image.format == "JPEG" and max(image.size) <= 2048, "Unexpected original")
        rgb = image.convert("RGB")
        data = rgb.tobytes()
        output = io.BytesIO()
        Image.frombytes("RGB", rgb.size, data).save(output, format="PNG")
        return output.getvalue(), list(rgb.size), sha(data)


def key_for(prompt, digest):
    return sha(prompt + bytes.fromhex(digest))[:12]


def verify_order(deck):
    for field in ("key", "source", "png", "pixels", "index"):
        need(len({c[field] for c in deck}) == len(deck) == 96, "Repeated " + field)


def create():
    spec = terms()
    rows, labels, deck = select()
    known = {sha((DATA / p).read_bytes()) for split in ("train", "val") for p, _, _ in read(DATA, split)}
    for row in deck:
        jpeg = (DATA / rows[row["index"]][0]).read_bytes()
        source = sha(jpeg)
        need(source not in known, "Overlapping training photograph")
        data, size, pixels = png_bytes(jpeg)
        prompt = cue(spec, row["omitted"], row["options"])
        key = key_for(prompt, sha(data))
        row.update(key=key, source=source, png=sha(data), size=size, pixels=pixels)
        keep(FOLDER / "images" / key / "1.png", data)
        keep(FOLDER / "images" / key / "read.txt", prompt)
    verify_order(deck)
    raw = dump(dict(cases=deck, test_labels=labels))
    keep(FOLDER / "order.json", raw)
    print(len(deck), sha(raw), Counter(tuple(row["size"]) for row in deck).most_common(5))


if __name__ == "__main__":
    create()
