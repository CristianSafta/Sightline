"""Reconstruct the look and hand answers for the app's two five-frame selections."""

import json
import random
import re
from hashlib import sha256
from pathlib import Path

from scripts.visit_timing import ROOT, need, read, sha
from scripts.visit_timing import verify as timing

PROTOCOL = "49e8fcc76211dbdba9bf5dd9349844e96789d4fee6309855c7e9ca042e64792e"
LOCK = "ca8bac41b9f47e23698a7d6e3cea05ec1f68cbc11039de49b0a599276ac3a6ba"
METHODS = ("poses", "even")
FLAGS = {"single", "model", "tools", "prompt", "paths", "final"}
INSTRUCTIONS = {
    1: "A, B, X, U",
    4: ", ".join(a + b for a in "ABNU" for b in "RHSU"),
}


def prompt(docs, images):
    n = len(images)
    need(n in INSTRUCTIONS, "Unknown packet size")
    part = "look" if n == 1 else "hand"
    start = docs["prompts"][str(n)].split(" Return exactly")[0]
    prefix = (
        start
        + '\n\nReturn only a JSON object with exactly two string fields. Set "choice" to one of '
        + INSTRUCTIONS[n]
        + '. Set "check" to '
    )
    encoded = json.dumps(
        ["visit/1", part, prefix, images], ensure_ascii=False, separators=(",", ":")
    ).encode()
    code = sha256(encoded).hexdigest()[:20]
    return code, prefix + '"' + code + '". No other text.\n'


def answer(row, n):
    flags = row["flags"]
    need(
        set(flags) == FLAGS and all(isinstance(x, bool) for x in flags.values()),
        "Different audit fields",
    )
    need(isinstance(row["views"], int) and row["views"] >= 0, "Missing view count")
    bad = "U" if n == 1 else "UU"
    raw = row.get("first")
    if not all(flags.values()) or row["views"] != n or not isinstance(raw, str):
        return bad
    try:
        pairs = json.loads(raw, object_pairs_hook=list)
        if not isinstance(pairs, list) or len(pairs) != 2 or not raw.strip().startswith("{"):
            return bad
        data = dict(pairs)
        if data.get("check") == row["k"] and data.get("choice") in INSTRUCTIONS[n].split(", "):
            return data["choice"]
    except (ValueError, TypeError):
        pass
    return bad


def reconstruct(manifest, replies, root=ROOT):
    need(sha(root / "docs/visit-replies-protocol.md") == PROTOCOL, "Reply plan changed")
    timing(root)
    known = read(root / "docs/visit-poses.json")
    guide = read(root / "docs/customer.json")
    need(manifest["browser"] == known["report"]["browser"], "Different browser for this study")
    original = {r["id"]: r for r in known["rows"] if not r["before"] and not r["after"]}
    need(list(manifest["index"]) == list(original), "Examples changed")
    tasks = manifest["tasks"]
    order = sorted(tasks)
    random.Random(601941).shuffle(order)
    need([r["k"] for r in replies] == order, "Out of order or incomplete session list")
    reads = {}
    for r in replies:
        k = r["k"]
        task = tasks[k]
        images = task["images"]
        need(all(re.fullmatch("[a-f0-9]{64}", s) for s in images), "Invalid digest")
        need((k, task["prompt"]) == prompt(guide, images), "Task differs from check code")
        reads[k] = answer(r, len(images))
    rows = []
    seen = set()
    for name, picks in manifest["index"].items():
        a, kind = name.split("-")
        reference = a + (
            "NS" if kind == "idle" else kind[-1] + ("R" if kind.startswith("reach") else "S")
        )
        row = dict(id=name, reference=reference)
        need(tuple(picks) == METHODS, "Selection changed")
        for method in METHODS:
            visit = picks[method]
            clock = original[name][method]
            need(visit["frames"] == clock["frames"], "Different decoded moments")
            look, hand = visit["keys"]
            need(
                len(tasks[look]["images"]) == 1 and len(tasks[hand]["images"]) == 4,
                "Packet roles changed",
            )
            seen.update((look, hand))
            row[method] = reads[look] + reads[hand]
        rows.append(row)
    need(seen == set(tasks), "Extraneous task")
    pulls = [r for r in rows if r["reference"][2] == "R"]
    other = [r for r in rows if r["reference"][2] == "S"]

    def score(m):
        return dict(
            exact=sum(r[m] == r["reference"] for r in rows),
            exact_pull=sum(r[m] == r["reference"] for r in pulls),
            supported_pull=sum(
                r[m] == r["reference"] and original[r["id"]][m]["complete"] for r in pulls
            ),
            false_lift=sum(r[m][2] in "RH" for r in other),
            unknown_control=sum(r[m][2] == "U" for r in other),
            unknown_fields=sum(r[m].count("U") for r in rows),
        )

    return dict(
        schema="visit-replies/1",
        protocol=PROTOCOL,
        model="gpt-6.3-astra",
        manifest=manifest,
        replies=replies,
        rows=rows,
        views=sum(r["views"] for r in replies),
        summary={m: score(m) for m in METHODS},
    )


def verify(root: Path = ROOT):
    source = root / "docs/visit-replies.json"
    need(sha(source) == LOCK, "Answers changed")
    saved = read(source)
    need(saved == reconstruct(saved["manifest"], saved["replies"], root), "Answers do not reproduce")
    return saved["summary"]


def collect(work: Path):
    manifest = read(work / "manifest.json")
    for key, t in manifest["tasks"].items():
        path = work / "images" / key
        need((path / "read.txt").read_text(encoding="utf8") == t["prompt"], "Different prompt")
        for i, h in enumerate(t["images"], 1):
            need(sha256((path / f"{i}.png").read_bytes()).hexdigest() == h, "Changed image")
    result = reconstruct(manifest, read(work / "first.json"))
    output = ROOT / "docs/visit-replies.json"
    if output.exists():
        need(read(output) == result, "First replies already exist")
    else:
        with output.open("xb") as f:
            f.write((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode())
    print(sha(output), result["views"], result["summary"])


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", type=Path)
    args = parser.parse_args()
    if args.collect:
        collect(args.collect)
    else:
        print(verify())
