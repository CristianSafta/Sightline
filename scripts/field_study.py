"""Reproduce the private 78-photo camera check. See docs/camera-protocol.md.

After scoring a private panel, compare-group PANEL runs its two cameras through
the installed head review screen using local Gaze-LLE and the saved JSON replies.
This reads the panel without adding new choices or replacing any files. It
prints aggregate checks and discards the temporary libraries and private logs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

from scripts.archives import digest
from scripts.batch_story import read, verify_library, write
from scripts.benchmark_gaze import BASE, CACHE, DEVELOPMENT, ROOT, TEST, Example, examples, layout
from scripts.photo_session import launch
from sightline.gaze.weights import Resource, sha256_file
from sightline.geometry import zone_at

OUT = ROOT / ".local/field"
SPLIT = Resource(
    BASE + "test-00010-of-00013-a9a64e0cbcbef7ac.parquet",
    509_625_026,
    "9540041752021c29e6d2b7186d44bc169a0e5f4ee7ee92333fa80396bf74a61e",
)
DATA = (
    (DEVELOPMENT, CACHE / "first.parquet", "oneshot"),
    (TEST, CACHE / "test.parquet", "testdense"),
    (SPLIT, CACHE / "validation.parquet", "val"),
)
PROTOCOL = "c4295c6d05eee12909851bed7d0ec13cb0bc2fe1210cb559636addfc5548ce0f"
PANEL = "89daebf6ea0021a109b0fc4ac49a0377aacc7b4019ad382e9d5e538b94d8dad6"
SEED = 51209


def verify_protocol():
    raw = (ROOT / "docs/camera-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != PROTOCOL:
        raise ValueError("The frozen camera-check protocol has changed.")


def sample(rows: list[Example]) -> list[int]:
    groups = defaultdict(list)
    for i, photo in enumerate(rows):
        groups[photo.subject, photo.camera].append(i)
    if len(rows) != 512 or len(groups) != 39 or len({p for p, _ in groups}) != 20:
        raise ValueError("Unexpected composition of the validation shard.")
    randomizer = random.Random(SEED)
    order = [i for key in sorted(groups) for i in randomizer.sample(groups[key], 2)]
    randomizer.shuffle(order)
    return order


def selection():
    verify_protocol()
    for source, path, _ in DATA:
        if not source.verified(path):
            raise ValueError(f"Missing or incorrect {path.name}. Use field_study fetch first.")
    previous = {row.subject for _, path, split in DATA[:2] for row, _ in examples(path, split)}
    rows = [row for row, _ in examples(DATA[-1][1], "val")]
    if any(row.subject in previous or row.camera not in (0, 1) for row in rows):
        raise ValueError("Expected distinct participant numbers and known cameras.")
    return rows, sample(rows)


def make_plan(rows, order, *, cols=1):
    groups = []
    for camera in (0, 1):
        grid = layout(camera, 2, cols)
        photos = []
        for pos, i in enumerate(order, 1):
            row = rows[i]
            if row.camera != camera:
                continue
            code = f"p{pos:03d}"
            photos.append({"id": code, "path": code + ".jpg", "target": zone_at(grid, *row.target)})
        groups.append(
            {
                "grid": {
                    "schema": "sightline-grid-v1",
                    "width": 1280,
                    "height": 720,
                    "corners": [list(p) for p in grid.corners],
                    "rows": 2,
                    "cols": cols,
                },
                "photos": photos,
            }
        )
    return {"groups": groups}


def extract():
    rows, order = selection()
    OUT.mkdir(parents=True, exist_ok=True)
    base = Path(mkdtemp(dir=OUT, prefix="panel-"))
    print(base, flush=True)
    raw = base / "photos"
    raw.mkdir()
    hashes = {}
    index = {j: f"p{i:03d}" for i, j in enumerate(order, 1)}
    for i, (row, data) in enumerate(examples(DATA[-1][1], "val", images=True)):
        if i not in index:
            continue
        if row != rows[i] or not data.startswith(b"\xff\xd8\xff"):
            raise ValueError("Unexpected row order or image format.")
        code = index[i]
        (raw / (code + ".jpg")).write_bytes(data)
        hashes[code] = hashlib.sha256(data).hexdigest()
    if len(set(hashes.values())) != 78 or digest(hashes) != PANEL:
        raise ValueError("Expected the 78 different photos in the frozen selection.")
    write(base / "plan.json", make_plan(rows, order))
    write(base / "inputs.json", {"protocol": PROTOCOL, "photos": hashes, "panel": digest(hashes)})
    print("Panel", digest(hashes), flush=True)


def verify(base: Path):
    if base.resolve().parent != OUT or not base.name.startswith("panel-"):
        raise ValueError("Choose a field panel inside the ignored local directory.")
    rows, order = selection()
    plan = make_plan(rows, order)
    if read(base / "plan.json") != plan:
        raise ValueError("The operator key no longer matches the planned panel.")
    refs = {f"p{n:03d}": rows[i] for n, i in enumerate(order, 1)}
    hashes = {p: sha256_file(base / "photos" / (p + ".jpg")) for p in refs}
    if digest(hashes) != PANEL or read(base / "inputs.json") != {
        "protocol": PROTOCOL,
        "photos": hashes,
        "panel": PANEL,
    }:
        raise ValueError("Images or experiment metadata changed.")
    return plan, refs


def browser(action, base: Path, *, output: Path | None = None, ui: Path = ROOT / "dist"):
    if action == "prepare" and (base / "readers").exists():
        raise ValueError("Keep the first input set. Extract a fresh panel before preparing again.")
    if action != "prepare" and not (base / "prepare.json").is_file():
        raise ValueError("Run prepare first.")
    if output is not None and (
        action not in ("local", "replay", "paired")
        or output.resolve().parent != OUT
        or not output.resolve().name.startswith("group-")
        or output.resolve() == base.resolve()
    ):
        raise ValueError("Choose a separate temporary directory for the group comparison.")
    if not (ui / "index.html").is_file():
        raise ValueError("Build the UI first.")
    for key in list(os.environ):
        if key.upper().startswith(("OPENAI_", "SIGHTLINE_HOME", "SIGHTLINE_PORT")):
            del os.environ[key]
    os.environ["SIGHTLINE_DEVICE"] = "intel-gpu"
    with TemporaryDirectory(dir=OUT, prefix="library-") as tmp:
        home = Path(tmp) / "home"
        os.environ["SIGHTLINE_HOME"] = str(home)
        paths = (base,) if output is None else (base, output)
        launch("field-browser.mjs", action, ui, *paths, timeout=1200)
        sqlite = verify_library(home, base, False)
    build = {p.relative_to(ui).as_posix(): sha256_file(p) for p in ui.rglob("*") if p.is_file()}
    write((output or base) / (action + "-proof.json"), {"sqlite": sqlite, "ui": digest(build)})
    print("Verified empty photo and shelf reports", flush=True)


def compare_arm(base: Path, output: Path, action: str) -> dict:
    """Check each per-photo choice, then the exact bytes of both exported reports."""
    original = read(base / f"{action}.json")
    grouped = read(output / f"{action}.json")
    totals = {"selected": 0, "confirmed": 0, "review_clicks": 0, "identical_exports": 0}
    if len(original["groups"]) != 2 or len(grouped["groups"]) != 2:
        raise ValueError("Expected two camera groups.")
    for i, (before, after) in enumerate(zip(original["groups"], grouped["groups"], strict=True)):
        if before["photos"] != after["photos"] or before["posts"] != after["posts"]:
            raise ValueError("Head, status, answer, photo order or request count changed.")
        n = sum(p["head"] is not None for p in after["photos"])
        if after["reviewClicks"] != n + 2:
            raise ValueError("Expected one confirmation per accepted head plus open and submit.")
        name = f"{action}-{i}.json"
        if (base / name).read_bytes() != (output / name).read_bytes():
            raise ValueError("The downloaded camera report differs from the individual run.")
        totals["selected"] += len(after["photos"])
        totals["confirmed"] += n
        totals["review_clicks"] += after["reviewClicks"]
        totals["identical_exports"] += 1
    return {"browser": grouped["browser"], **totals}


def compare_group(base: Path, plan: dict, refs: dict, ui: Path) -> dict:
    """Replay a scored panel in disposable libraries, preserving the original evidence."""
    from scripts.field_score import RECORD, collect

    def snapshot():
        return {p.relative_to(base).as_posix(): sha256_file(p) for p in base.rglob("*") if p.is_file()}

    before = snapshot()
    record = collect(base, plan, refs)
    if record != read(base / "results.json"):
        raise ValueError("The individual run must match its saved score before comparison.")
    with TemporaryDirectory(dir=OUT, prefix="group-") as tmp:
        output = Path(tmp)
        results = {}
        for action in ("local", "replay"):
            browser(action, base, output=output, ui=ui)
            results[action] = compare_arm(base, output, action)
        proof = read(output / "local-proof.json")
        if proof != read(output / "replay-proof.json") or results["local"] != results["replay"]:
            raise ValueError("The grouped passes used different inputs, review actions or builds.")
    if snapshot() != before:
        raise ValueError("Original study files changed during comparison.")
    return {
        "study_sha256": digest(record),
        "matches_published": digest(record) == RECORD,
        "group_ui_sha256": proof["ui"],
        "original_files_unchanged": True,
        "photo_reports_saved": proof["sqlite"]["photo_reports"],
        "shelf_reports_saved": proof["sqlite"]["shelf_reports"],
        "methods": results,
    }


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "action", choices=("fetch", "extract", "prepare", "local", "replay", "score", "compare-group")
    )
    parser.add_argument("panel", type=Path, nargs="?")
    parser.add_argument(
        "--ui",
        type=Path,
        help="For compare-group only, use a trusted compiled UI folder instead of dist.",
    )
    args = parser.parse_args()
    if sys.flags.optimize:
        parser.error("Run with checks enabled.")
    if args.ui and args.action != "compare-group":
        parser.error("--ui is only supported with compare-group.")
    if args.action in ("fetch", "extract"):
        if args.panel:
            parser.error("No panel argument for this step.")
        if args.action == "fetch":
            for resource, path, _ in DATA:
                resource.fetch(path)
        else:
            extract()
        return
    if not args.panel:
        parser.error("Supply the panel path printed by extract.")
    base = args.panel.resolve()
    plan, refs = verify(base)
    if args.action == "compare-group":
        print(json.dumps(compare_group(base, plan, refs, (args.ui or ROOT / "dist").resolve())))
        return
    if args.action == "score":
        from scripts.field_score import collect

        record = collect(base, plan, refs)
        write(base / "results.json", record)
        print("Verified camera exports", digest(record))
        return
    browser(args.action, base)


if __name__ == "__main__":
    main()
