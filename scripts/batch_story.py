"""Exercise the installed photo handoff with eight synthetic photos and a temporary library.

Run with `prepare` to get a new folder under .local/batch-proof. Keep each reader's
original UTF-8 reply in its pNNN/answer.json, then use `replay <folder>`. To reuse
the published review, run `replay --frozen docs/batch-results.json`.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from zipfile import ZipFile

from PIL import Image

from scripts.photo_session import launch
from sightline.app import ROOT
from sightline.files import exclusive_home
from sightline.gaze import detector
from sightline.photos import Photo, _check, _digest, _guide, review

OUT = ROOT / ".local" / "batch-proof"
TAGS = [f"p{i:03}" for i in range(1, 9)]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read(path: Path):
    return json.loads(path.read_bytes())


def write(path: Path, obj):
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8", newline="\n")


def verify_guides(out: Path, scratch: Path, browser: dict):
    cases = read(ROOT / "demo/stills/demo.json")["cases"]
    assert len(cases) == len(browser["photos"]) == len(TAGS)
    expected = [f"{tag}/{name}" for tag in TAGS for name in ("guide.png", "task.txt")]
    archive = (out / "guides.zip").read_bytes()
    hashes = {}
    checks = set()
    with ZipFile(BytesIO(archive)) as z:
        assert sorted(z.namelist()) == sorted(["README.txt", *expected])
        assert z.testzip() is None and not z.comment
        assert b"task.txt" in z.read("README.txt") and b"guide.png" in z.read("README.txt")
        forbidden = [b"Upper row", b"Lower row", b"demo-", b"setup.png", b".jpg"]
        assert all(word not in archive for word in forbidden)
        for name in z.namelist():
            data = z.read(name)
            assert all(word not in data for word in forbidden)
        for tag, source, row in zip(TAGS, cases, browser["photos"], strict=True):
            assert row["id"] == tag and row["ms"] == source["ms"]
            assert row["jpeg_sha256"] == source["jpeg_sha256"]
            normalized = (scratch / (tag + ".jpg")).read_bytes()
            assert sha(normalized) == row["normalized_sha256"]
            photo = Photo(
                image=base64.b64encode(normalized).decode(), permission=True, layout=row["layout"]
            )
            overlap = detector.overlap(photo.layout.head, source["head"])
            assert overlap == row["overlap"] and overlap > 0.50
            rgb = photo.decode()
            check = _check(photo.layout, _digest(rgb))
            assert check == row["check"] and check not in checks and check != source["check"]
            checks.add(check)
            png = z.read(f"{tag}/guide.png")
            prompt = z.read(f"{tag}/task.txt")
            assert prompt == review.prompt(photo.layout, check).encode()
            assert png == base64.b64decode(_guide(rgb, photo.layout))
            with Image.open(BytesIO(png), formats=["PNG"]) as image:
                assert image.size == (rgb.shape[1], rgb.shape[0]) and not image.info
                image.verify()
            assert sha(png) == row["guide_sha256"] and sha(prompt) == row["prompt_sha256"]
            hashes[f"{tag}/guide.png"] = sha(png)
            hashes[f"{tag}/task.txt"] = sha(prompt)
        if browser["action"] == "prepare":
            for tag in TAGS:
                (out / tag).mkdir()
            for name in expected:
                (out / name).write_bytes(z.read(name))
    digest = sha(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode())
    assert sha(archive) == browser["zip_sha256"]
    return {"inputs_sha256": digest, "inputs": hashes, "zip_sha256": sha(archive)}


def verify_frozen(source: Path, manifest: dict, report: dict):
    """Check any published calibration and aggregate fields independently of the replies."""
    frozen = read(source)
    for field in ("detector", "qr_sha256", "inputs_sha256", "zip_sha256"):
        if field in frozen:
            assert frozen[field] == manifest[field], field
    for actual, saved in zip(manifest["browser"]["photos"], frozen["cases"], strict=True):
        for key, value in actual.items():
            if key in saved:
                assert saved[key] == value, (actual["id"], key)
    if "counts" in frozen:
        counts = {z["id"]: z["count"] for z in report["zones"]}
        counts.update(off=report["off"], unknown=report["unknown"])
        assert Counter(counts) == Counter(frozen["counts"])
    if "version" in frozen:
        assert frozen["version"] == report["version"]


def verify_library(home: Path, out: Path, saved: bool):
    with exclusive_home(home), closing(sqlite3.connect(home / "sightline.sqlite3")) as db:
        tables = ("media", "runs", "studies", "pending_files", "shelf_reports", "photo_reports")
        counts = {table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in tables}
        assert list(counts.values()) == [3, 12, 3, 0, 0, int(saved)], counts
        if saved:
            title, report = db.execute("SELECT title,report FROM photo_reports").fetchone()
            assert title == read(out / "replay.json")["title"]
            assert json.loads(report) == read(out / "counts.json")
        assert not any(p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") for p in home.rglob("*"))
        return counts


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("action", choices=("prepare", "replay"))
    parser.add_argument("source", nargs="?", type=Path, help="The prepare output folder for replay.")
    parser.add_argument(
        "--frozen", type=Path, help="Replay a saved JSON review instead of a prepare folder."
    )
    parser.add_argument("--ui", type=Path, default=ROOT / "dist", help="Compiled application folder.")
    parser.add_argument(
        "--group-review",
        action="store_true",
        help="Review the same eight boxes together in the installed app.",
    )
    args = parser.parse_args()
    if sys.flags.optimize:
        parser.error("Run without -O.")
    if (args.source and args.frozen) or bool(args.source or args.frozen) != (args.action == "replay"):
        parser.error("Replay requires a prepare folder or a frozen review.")
    if args.frozen and not args.frozen.is_file():
        parser.error("Frozen review unavailable.")
    if args.source and not (args.source / "manifest.json").is_file():
        parser.error("Choose a completed prepare folder.")
    ui = args.ui.resolve()
    if not (ui / "index.html").is_file():
        parser.error("Build the installed app first.")
    OUT.mkdir(parents=True, exist_ok=True)
    out = Path(mkdtemp(prefix=args.action + "-", dir=OUT))
    source = (args.source or args.frozen or out).resolve()
    print(out, flush=True)
    for key in list(os.environ):
        if key.upper().startswith(("OPENAI_", "SIGHTLINE_HOME", "SIGHTLINE_PORT")):
            del os.environ[key]
    os.environ["SIGHTLINE_DEVICE"] = "intel-gpu"
    os.environ["SIGHTLINE_REVIEW_MODE"] = "group" if args.group_review else "individual"
    ui_arg = "" if ui == ROOT / "dist" else f' --ui "{ui.relative_to(ROOT, walk_up=True).as_posix()}"'
    if args.group_review:
        ui_arg += " --group-review"
    replay = (
        "--frozen " if args.frozen else ""
    ) + f'"{source.relative_to(ROOT, walk_up=True).as_posix()}"'
    command = ".venv/Scripts/python.exe -m scripts.batch_story"
    manifest = {
        "schema": "sightline-batch-proof-v1",
        "commands": [
            command + " prepare" + ui_arg,
            command + " replay " + replay + ui_arg,
        ],
        "ui": {
            p.relative_to(ui).as_posix(): sha(p.read_bytes())
            for p in sorted(ui.rglob("*"))
            if p.is_file()
        },
        "detector": {"version": detector.VERSION, "weights_sha256": detector.MODEL.sha256},
        "qr_sha256": sha((ROOT / "demo/registration/setup.png").read_bytes()),
    }
    with TemporaryDirectory(prefix="work-", dir=OUT) as directory:
        scratch = Path(directory)
        home = scratch / "home"
        os.environ["SIGHTLINE_HOME"] = str(home)
        launch("batch-proof.mjs", args.action, ui, out, scratch, source)
        browser = read(out / (args.action + ".json"))
        manifest["browser"] = browser
        manifest["sqlite"] = verify_library(home, out, args.action == "replay")
        manifest.update(verify_guides(out, scratch, browser))
        if args.action == "replay":
            assert browser["inputs_sha256"] == manifest["inputs_sha256"]
            report = read(out / "counts.json")
            if args.frozen:
                verify_frozen(source, manifest, report)
            launch("batch-proof.mjs", "reopen", ui, out, scratch, source)
            reopened = read(out / "reopen.json")
            assert browser["counts_sha256"] == reopened["counts_sha256"]
            assert not reopened["posts"]
            assert verify_library(home, out, True) == manifest["sqlite"]
            manifest["reopened"] = reopened
            summary = {
                "inputs_sha256": manifest["inputs_sha256"],
                "zip_sha256": manifest["zip_sha256"],
                "counts_sha256": browser["counts_sha256"],
                "matched": [entry["id"] for entry in browser["submitted"]],
                "posts": Counter(browser["posts"]),
                "reopened_posts": len(reopened["posts"]),
                "reopened_identical": True,
                "sqlite": manifest["sqlite"],
                "report": report,
            }
            write(out / "summary.json", summary)
            print(json.dumps(summary), flush=True)
    manifest["screenshots"] = {p.name: sha(p.read_bytes()) for p in sorted(out.glob("*.png"))}
    write(out / "manifest.json", manifest)
    if args.frozen and source == ROOT / "docs/batch-results.json" and ui == ROOT / "dist":
        assert read(out / "summary.json") == read(ROOT / "docs/batch-replay.json")
        verified = "last-group.txt" if args.group_review else "last-verified.txt"
        (OUT / verified).write_text(out.name + "\n", encoding="utf-8")
    print("Verified guides", manifest["inputs_sha256"], flush=True)


if __name__ == "__main__":
    main()
