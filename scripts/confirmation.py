"""A six-cell follow-up to the private camera exercise, with a frozen selection.

Use scripts.field_study fetch first. See docs/confirmation-protocol.md.
"""

from __future__ import annotations

import argparse
import hashlib
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

from scripts.archives import digest
from scripts.batch_story import read, write
from scripts.benchmark_gaze import ROOT, Example, examples
from scripts.field_study import DATA, OUT, PANEL, browser, make_plan, selection
from sightline.gaze.weights import sha256_file

PROTOCOL = "afafe7d63c12677e9827c5aca60fdef813ab05f9a93265126972d6a9c729caa6"
SEED = 731526
SAMPLE = "fd1e09d5652a3153d61f7844145db8c5c63737224d65a6c54ff4c3087e356f13"


def verify_protocol():
    raw = (ROOT / "docs/confirmation-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != PROTOCOL:
        raise ValueError("The frozen follow-up protocol has changed.")


def sample(rows: list[Example], previous: list[int]) -> list[int]:
    groups = defaultdict(list)
    excluded = set(previous)
    for i, row in enumerate(rows):
        if i not in excluded:
            groups[row.subject, row.camera].append(i)
    if len(excluded) != 78 or len(groups) != 39 or min(map(len, groups.values())) < 4:
        raise ValueError("The validation groups differ from the protocol.")
    rng = random.Random(SEED)
    order = [i for pair in sorted(groups) for i in rng.sample(groups[pair], 4)]
    rng.shuffle(order)
    if Counter(rows[j].camera for j in order) != {0: 80, 1: 76} or len(set(order)) != 156:
        raise ValueError("Unexpected number of pictures per camera.")
    return order


def index(order):
    return {j: f"p{i:03d}" for i, j in enumerate(order, 1)}


def inputs(hashes):
    return {"protocol": PROTOCOL, "photos": hashes, "panel": digest(hashes)}


def extract():
    rows, previous = selection()
    order = sample(rows, previous)
    current, earlier = index(order), index(previous)
    OUT.mkdir(parents=True, exist_ok=True)
    base = Path(mkdtemp(dir=OUT, prefix="check-"))
    print(base, flush=True)
    raw = base / "photos"
    raw.mkdir()
    hashes, seen = {}, {}
    for i, (row, data) in enumerate(examples(DATA[-1][1], "val", images=True)):
        if i not in current and i not in earlier:
            continue
        if row != rows[i] or not data.startswith(b"\xff\xd8\xff"):
            raise ValueError("Unexpected row order or image format.")
        if i in earlier:
            seen[earlier[i]] = hashlib.sha256(data).hexdigest()
        else:
            (raw / (current[i] + ".jpg")).write_bytes(data)
            hashes[current[i]] = hashlib.sha256(data).hexdigest()
    if digest(seen) != PANEL or len(set(hashes.values()) | set(seen.values())) != 234:
        raise ValueError("The 156 + 78 sources must all be distinct.")
    if digest(hashes) != SAMPLE:
        raise ValueError("Expected the 156 photos in the frozen selection.")
    write(base / "plan.json", make_plan(rows, order, cols=3))
    write(base / "inputs.json", inputs(hashes))
    print("Verified 234 distinct sources. Follow-up panel", digest(hashes), flush=True)


def verify(base: Path):
    verify_protocol()
    if base.resolve().parent != OUT or not base.name.startswith("check-"):
        raise ValueError("Choose a check folder in the ignored local field directory.")
    rows, previous = selection()
    order = sample(rows, previous)
    plan = make_plan(rows, order, cols=3)
    if read(base / "plan.json") != plan:
        raise ValueError("The target key has changed.")
    refs = {code: rows[i] for i, code in index(order).items()}
    hashes = {p: sha256_file(base / "photos" / (p + ".jpg")) for p in refs}
    if digest(hashes) != SAMPLE or read(base / "inputs.json") != inputs(hashes):
        raise ValueError("The pictures or experiment metadata have changed.")
    return plan, refs


def run_paired(base: Path, ui: Path, *, compare: bool):
    """Never replace the first run. Discard partial reports if a browser test stops."""
    filenames = ("paired.json", "paired-0.json", "paired-1.json", "joint-0.json", "joint-1.json")
    proof = "paired-proof.json"
    for filename in (*filenames, proof):
        if (base / filename).is_file() != compare:
            raise ValueError("Use paired once, then compare to recheck completed runs.")
    with TemporaryDirectory(dir=OUT, prefix="group-") as tmp:
        out = Path(tmp)
        browser("paired", base, output=out, ui=ui)
        if not compare:
            for name in (*filenames, proof):
                with (base / name).open("xb") as f:
                    f.write((out / name).read_bytes())
            return
        for name in filenames:
            if (base / name).read_bytes() != (out / name).read_bytes():
                raise ValueError("Different camera assignments, browser version or exported counts.")
        after = read(out / proof)
        if after["sqlite"] != read(base / proof)["sqlite"]:
            raise ValueError("Unexpected library contents.")
        print("All paired inputs, choices and four reports match. Tested build", after["ui"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("extract", "prepare", "paired", "score", "compare"))
    parser.add_argument("panel", type=Path, nargs="?")
    parser.add_argument("--ui", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    if sys.flags.optimize:
        parser.error("Run with checks enabled.")
    verify_protocol()
    if args.action == "extract":
        if args.panel:
            parser.error("The extract step creates a new directory.")
        extract()
        return
    if args.panel is None:
        parser.error("Supply the path printed by extract.")
    base = args.panel.resolve()
    plan, refs = verify(base)
    if args.action in ("paired", "compare"):
        run_paired(base, args.ui.resolve(), compare=args.action == "compare")
        return
    if args.action == "score":
        from scripts.confirm_score import collect

        result = collect(base, plan, refs)
        write(base / "results.json", result)
        print("Verified the paired reports", digest(result))
        return
    browser(args.action, base, ui=args.ui.resolve())


if __name__ == "__main__":
    main()
