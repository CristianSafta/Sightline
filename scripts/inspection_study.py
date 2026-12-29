"""Rebuild the five inspection inputs, verify recorded first replies and bind them to the photos."""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path

from PIL import Image

from tools.packs.cases import dump, keep, need, normalized, sha
from tools.packs.score import MODEL, unique

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / ".local/revisit-study"
PLAN = "3ba2da2daf842d81e3ebce64af401866fa01367df68f91f821759bd85bdcd5d9"
ARCHIVE = "880eb3070195bfda8e4512e6e11106cfa7ef567f9a6690a177d4d0acaeff43d0"
MEDIA = "394af4ae37a5bf4688ef27f49938c704df011165f33cf61b0dd3153089080715"
KEYS = ("front-a", "front-b", "side-a", "side-b", "blocked")


def prompt(root):
    text = normalized(root / "docs/inspection-protocol.md")
    need(sha(text) == PLAN, "Changed review question")
    lines = [r[2:] for r in text.decode().splitlines() if r.startswith("> ")]
    need(len(lines) == 2, "Inspection prompt")
    return ("\n\n".join(lines) + "\n").encode("ascii")


def packets(root=ROOT, *, write=False):
    question = prompt(root)
    folder = root / "demo/revisit"
    raw = normalized(folder / "manifest.json")
    need(sha(raw) == MEDIA, "Unexpected inspection manifest")
    views = json.loads(raw, object_pairs_hook=unique)["views"]
    need(set(views) == set(KEYS), "Wrong inspection files")
    items = {}
    for name in KEYS:
        row = views[name]
        path = folder / (name + ".webp")
        payload = path.read_bytes()
        need(row["file"] == path.name and sha(payload) == row["sha256"], "Inspection photo changed")
        with Image.open(io.BytesIO(payload)) as image:
            need(image.format == "WEBP" and image.size == (720, 540), "Unexpected camera")
            clean = Image.frombytes("RGB", image.size, image.convert("RGB").tobytes())
        bytes_ = io.BytesIO()
        clean.save(bytes_, format="PNG")
        picture = bytes_.getvalue()
        digest = sha(picture)
        key = sha(question + bytes.fromhex(digest))[:12]
        if write:
            keep(FOLDER / "images" / key / "read.txt", question)
            keep(FOLDER / "images" / key / "1.png", picture)
        items[key] = dict(
            view=name, file=path.name, webp=sha(payload), png=digest, expected=row["expected"]
        )
    need(len(items) == 5, "Repeated inspection")
    return dict(sorted(items.items()))


def parse(reply):
    try:
        data = json.loads(reply, object_pairs_hook=unique)
        if (
            isinstance(data, dict)
            and set(data) == {"A", "B"}
            and all(v in ("berry", "empty", "unknown") for v in data.values())
        ):
            return data
    except (ValueError, TypeError):
        pass
    return None


def grade(entries, replies):
    need(set(entries) == set(replies), "Missing inspection")
    rows = {}
    for key, entry in entries.items():
        response = parse(replies[key])
        rows[entry["view"]] = dict(
            **entry,
            key=key,
            raw=replies[key],
            observed=response,
            exact=response == entry["expected"],
        )
    return dict(
        version="sightline-revisit/1",
        protocol=PLAN,
        manifest=MEDIA,
        reader="Codex",
        model=MODEL,
        views=rows,
        exact=sum(row["exact"] for row in rows.values()),
    )


def collect():
    entries = packets()
    proof = json.loads((FOLDER / "receipts-5.json").read_bytes(), object_pairs_hook=unique)
    audit = json.loads((FOLDER / "full-log-checks.json").read_bytes(), object_pairs_hook=unique)
    need(len(proof) == len({v["threadId"] for v in proof.values()}) == 5, "Repeated reader")
    answers = {}
    for i, (key, item) in enumerate(entries.items(), 1):
        row = proof[str(i)]
        folder = FOLDER / "images" / key
        need(row["key"] == key and row["model"] == MODEL, "Reader mismatch")
        need((folder / "read.txt").read_bytes() == prompt(ROOT), "Question changed")
        need(sha((folder / "1.png").read_bytes()) == item["png"], "Wrong inspection")
        checks = audit[key]
        valid = row["ok"] and len(row["final"]) == 1 and len(checks) == 6
        answers[key] = row["final"][0] if valid and all(x is True for x in checks.values()) else None
    return grade(entries, answers)


def verify(root=ROOT):
    data = normalized(root / "docs/inspection-readings.json")
    need(sha(data) == ARCHIVE, "Inspection readings changed")
    study = json.loads(data, object_pairs_hook=unique)
    replies = {r["key"]: r["raw"] for r in study["views"].values()}
    entries = packets(root)
    # Source WebPs and the prompt already matched their pinned digests in packets().
    # A different PNG encoder can give identical pixels a different reader key.
    for entry in entries.values():
        need(
            entry["png"] == study["views"][entry["view"]]["png"],
            "Inspection PNG bytes differ from the recorded input. "
            "Use the locked Windows environment for byte-exact replay.",
        )
    need(dump(grade(entries, replies)) == data, "Inspection score mismatch")
    return study["exact"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--stage", action="store_true")
    group.add_argument("--collect", action="store_true")
    args = parser.parse_args()
    if args.stage:
        for i, key in enumerate(packets(write=True), 1):
            print(f"{i:03d} {key} 1")
    elif args.collect:
        result = collect()
        payload = dump(result)
        keep(FOLDER / "results.json", payload)
        print(sha(payload), result["exact"])
    else:
        print(verify())
