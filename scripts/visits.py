"""Prepare the two synthetic visits and replay first answers through the installed application.

Run `prepare` before collecting fresh blinded replies or `replay --frozen`
to exercise the original responses. Only synthetic inputs are supported.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from zipfile import ZipFile

from scripts.photo_examples import jpeg_samples, sha
from scripts.photo_session import launch
from sightline.app import ROOT
from sightline.contracts import Layout
from sightline.demo import read_demo
from sightline.files import exclusive_home
from sightline.gaze import detector
from sightline.photos import Photo, _check, _digest, _guide, review

OUT = ROOT / ".local/visits"
PLAN = ROOT / "docs/visits-protocol.md"
FROZEN = ROOT / "docs/visits.json"


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def fingerprint(data):
    return sha(json.dumps(data, sort_keys=True, separators=(",", ":")).encode())


def extract(out: Path):
    plan = []
    originals = read(ROOT / "demo/stills/demo.json")["cases"]
    for day, (name, folder) in enumerate([("Original", "demo"), ("Rotated", "demo/rotation")], 1):
        _, clip, _, _ = read_demo(ROOT / folder)
        files = []
        for (ms, image), case in zip(jpeg_samples(clip), originals, strict=True):
            assert ms == case["ms"]
            if day == 1:
                assert sha(image) == case["jpeg_sha256"]
            filename = f"{name.lower()}-{ms:05}.jpg"
            (out / filename).write_bytes(image)
            files.append(filename)
        plan.append(
            {
                "id": name.lower(),
                "display": name,
                "names": clip.layout.names,
                "start": f"2026-06-0{day}T09:00",
                "end": f"2026-06-0{day}T09:01",
                "files": files,
            }
        )
    assert len(originals) == 8
    write(out / "plan.json", plan)
    return plan


def verify_inputs(out: Path, plan, records, prepare):
    cases = read(ROOT / "demo/stills/demo.json")["cases"]
    corners = read(ROOT / "docs/batch-results.json")["cases"][0]["layout"]["corners"]
    manifest = {}
    checks = set()
    archives = {}
    if prepare:
        (out / "readers").mkdir()
    for visit, row in zip(plan, records[:2], strict=True):
        name = visit["id"]
        assert name == row["visit"] and row["method"] == "manual"
        archive = out / (name + ".zip")
        archives[name] = sha(archive.read_bytes())
        photos = []
        with ZipFile(archive) as z:
            assert len(z.infolist()) == 17 and z.testzip() is None and not z.comment
            for i, (filename, case, obs) in enumerate(
                zip(visit["files"], cases, row["observations"], strict=True), 1
            ):
                normalized = (out / ("decoded-" + filename)).read_bytes()
                assert sha(normalized) == obs["normalized"]
                photo = Photo(
                    image=base64.b64encode(normalized).decode(), layout=obs["layout"], permission=True
                )
                layout = photo.layout
                assert layout.names == visit["names"] and (layout.rows, layout.cols) == (2, 3)
                assert obs["layout"]["corners"] == corners
                overlap = detector.overlap(layout.head, case["head"])
                assert overlap > 0.50, (name, i, overlap)
                pixels = photo.decode()
                assert pixels.shape[:2] == (720, 1280)
                check = _check(layout, _digest(pixels))
                assert check not in checks
                checks.add(check)
                guide = z.read(f"p{i:03}/guide.png")
                prompt = z.read(f"p{i:03}/task.txt")
                assert guide == base64.b64decode(_guide(pixels, layout))
                assert prompt == review.prompt(layout, check).encode()
                for hidden in [*visit["names"].values(), filename, "Demo drinks"]:
                    assert hidden.encode() not in prompt
                if prepare:
                    reader = out / "readers" / check
                    reader.mkdir()
                    (reader / "guide.png").write_bytes(guide)
                    (reader / "task.txt").write_bytes(prompt)
                photos.append(
                    {
                        "ms": case["ms"],
                        "check": check,
                        "head": list(layout.head),
                        "overlap": overlap,
                        "image_sha256": sha((out / filename).read_bytes()),
                        "normalized_sha256": sha(normalized),
                        "guide_sha256": sha(guide),
                        "prompt_sha256": sha(prompt),
                    }
                )
        manifest[name] = photos
    assert len(checks) == 16
    return {
        "plan_sha256": sha(PLAN.read_bytes()),
        "setup_sha256": sha((ROOT / "demo/registration/setup.png").read_bytes()),
        "archives": archives,
        "images": manifest,
    }


def verify_database(home, records):
    with exclusive_home(home), closing(sqlite3.connect(home / "sightline.sqlite3")) as db:
        data = db.execute("SELECT id,title,report FROM photo_reports").fetchall()
        assert len(data) == len(records)
        assert {k: (t, json.loads(r)) for k, t, r in data} == {
            s["id"]: (s["title"], s["report"]) for s in (r["saved"] for r in records)
        }
        sizes = {
            t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            for t in ("media", "studies", "runs", "pending_files", "shelf_reports")
        }
        assert sizes == dict(media=3, studies=3, runs=12, pending_files=0, shelf_reports=0)
        assert not any(
            p.suffix.lower() in {".jpg", ".jpeg", ".png"} for p in home.rglob("*") if p.is_file()
        )


def verify_counts(plan, records, inputs, answers):
    assert len(records) == 4
    clean = []
    for idx, row in enumerate(records):
        visit = plan[idx % 2]
        base = records[idx % 2]
        choices = []
        assert (row["method"], row["visit"]) == ("manual" if idx < 2 else "gaze", visit["id"])
        report = row["saved"]["report"]
        for obs, paired, src in zip(
            row["observations"], base["observations"], inputs["images"][visit["id"]], strict=True
        ):
            assert obs["normalized"] == paired["normalized"] and obs["layout"] == paired["layout"]
            assert obs["zone"] in {*visit["names"], "unknown", "off"}
            if row["method"] == "manual":
                layout = Layout.model_validate(obs["layout"])
                zone, _ = review.parse(layout, src["check"], answers[src["check"]])
                assert zone == obs["zone"]
            choices.append(obs["zone"])
        counts = Counter(choices)
        assert report["method"] == row["method"]
        assert report["model"] == ("Gaze-LLE" if idx >= 2 else "Manual import (unverified)")
        assert report["version"] == records[idx - idx % 2]["saved"]["report"]["version"]
        assert report["zones"] == [
            {"id": z, "name": name, "count": counts[z]} for z, name in visit["names"].items()
        ]
        assert report["on_shelf"] == 8 - counts["off"] - counts["unknown"]
        assert (report["photos"], report["off"], report["unknown"]) == (
            8,
            counts["off"],
            counts["unknown"],
        )
        assert report["selection"] == dict(
            selected=8, pending=0, duplicate=0, different_size=0, unreadable=0
        )
        assert report["period"] == dict(
            view="Demo drinks",
            display=visit["display"],
            start=visit["start"],
            end=visit["end"],
            width=1280,
            height=720,
            corners=obs["layout"]["corners"],
        )
        expected = json.dumps(report, indent=2, ensure_ascii=False).encode()
        assert sha(expected) == row["file_hash"]
        clean.append({"report": report, "counts_sha256": row["file_hash"], "choices": choices})
    return clean


def run(mode: str, ui: Path, source: Path | None):
    if not (ui / "index.html").is_file():
        raise ValueError("Build the UI first.")
    OUT.mkdir(exist_ok=True, parents=True)
    out = Path(mkdtemp(dir=OUT, prefix="trial-"))
    print(out, flush=True)
    plan = extract(out)
    for key in list(os.environ):
        if key.upper().startswith(("OPENAI_", "SIGHTLINE_HOME", "SIGHTLINE_PORT")):
            del os.environ[key]
    os.environ["SIGHTLINE_DEVICE"] = "intel-gpu"

    def call(phase):
        launch("visit-browser.mjs", phase, ui, out, timeout=420)
        return read(out / f"{phase}.json")

    with TemporaryDirectory(prefix="library-", dir=OUT) as store:
        home = Path(store)
        os.environ["SIGHTLINE_HOME"] = store
        if mode == "prepare":
            record = call("prepare")
            verify_database(home, [])
            inputs = verify_inputs(out, plan, record["reports"], True)
            write(out / "inputs.json", inputs)
            print("Prepared guides", fingerprint(inputs))
            return
        if source == FROZEN:
            data = read(FROZEN)
            inputs, answers = data["inputs"], data["answers"]
        else:
            if not source or source.resolve().parent != OUT or not source.name.startswith("trial-"):
                raise ValueError("Choose an original preparation directory.")
            inputs = read(source / "inputs.json")
            answers = {}
            for row in inputs["images"].values():
                for photo in row:
                    check = photo["check"]
                    if len(check) != 16 or any(c not in "0123456789abcdef" for c in check):
                        raise ValueError("Invalid guide identifier")
                    raw = (source / "readers" / check / "answer.json").read_bytes()
                    assert len(raw) <= 2048
                    answers[check] = raw.decode("utf-8-sig")
        assert len(answers) == 16 and inputs["plan_sha256"] == sha(PLAN.read_bytes())
        write(out / "answers.json", answers)
        write(out / "archives.json", inputs["archives"])
        execution = call("run")
        records = execution["reports"]
        assert verify_inputs(out, plan, records, False) == inputs
        reports = verify_counts(plan, records, inputs, answers)
        verify_database(home, records)
        reopened = call("reopen")
        verify_database(home, records)
        assert reopened["browser"] == execution["browser"]
        result = {
            "schema": "sightline-photo-visits/1",
            "synthetic": True,
            "dates": "fictional",
            "reader": "GPT-6.3 Astra in Codex",
            "browser": execution["browser"],
            "inputs": inputs,
            "answers": answers,
            "reports": reports,
            "queries": read(out / "retrieval.json"),
        }
        write(out / "result.json", result)
        if source == FROZEN:
            assert result == read(FROZEN)
        print("Matched 4 reports and 7 queries", fingerprint(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "replay"])
    parser.add_argument("source", nargs="?", type=Path)
    parser.add_argument("--frozen", action="store_true")
    parser.add_argument("--ui", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    if sys.flags.optimize:
        parser.error("Run with checks enabled.")
    if (args.source and args.frozen) or bool(args.source or args.frozen) != (args.action == "replay"):
        parser.error("Only replay needs a prepare folder or --frozen.")
    run(args.action, args.ui.resolve(), FROZEN if args.frozen else args.source)
