"""Reconcile the eight public synthetic handoff replies with SQLite export evidence."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from scripts.archives import digest
from sightline.contracts import Layout
from sightline.demo import read_demo
from sightline.examples import batch_study
from sightline.gaze import detector
from sightline.photos import review

RECORD = "89d94d831fab44fba18ff44fae032c4e83f10e998071af5f4da20c4bbdb271f5"
REPLAY = "2e5981120fad27a06246bf1e3a8b87f6fabfe6aedc962cc342044ba292234a87"


def require(ok, message):
    if not ok:
        raise ValueError("Batch rehearsal: " + message)


def sha(binary):
    return hashlib.sha256(binary).hexdigest()


def reconcile(root: Path, archive: dict, evidence: dict):
    demo = root / "demo"
    _, clip, _, labels = read_demo(demo)
    source = json.loads((demo / "stills/demo.json").read_bytes())["cases"]
    require(len(source) == len(archive["cases"]) == 8, "expected eight replies")
    require(archive["version"] == review.VERSION, "different photo protocol")
    require(
        archive["qr_sha256"] == sha((demo / "registration/setup.png").read_bytes()), "changed QR setup"
    )
    plan = (root / "docs/batch-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    require(archive["plan_sha256"] == sha(plan), "changed plan")
    require(
        archive["detector"] == {"version": detector.VERSION, "weights_sha256": detector.MODEL.sha256},
        "changed detector",
    )
    counts, scores = Counter(), Counter()
    ids = []
    checks = set()
    fingerprints = {}
    for index, (entry, original) in enumerate(zip(archive["cases"], source, strict=True), 1):
        name = f"p{index:03}"
        ids.append(name)
        require(name == entry["id"] and entry["ms"] == original["ms"], "wrong photo order")
        require(
            entry["jpeg_sha256"]
            == original["jpeg_sha256"]
            == sha((demo / "stills" / f"demo-{entry['ms']:05}.jpg").read_bytes()),
            "changed photo",
        )
        layout = Layout.model_validate(entry["layout"])
        require(
            layout.rows == 2
            and layout.cols == 1
            and entry["layout"]["corners"] == archive["cases"][0]["layout"]["corners"],
            "changed grid",
        )
        overlap = detector.overlap(layout.head, original["head"])
        require(overlap == entry["overlap"] and overlap > 0.50, "wrong head box")
        check = entry["check"]
        require(
            check not in checks and check != original["check"], "duplicate or original example check"
        )
        checks.add(check)
        require(sha(review.prompt(layout, check).encode()) == entry["prompt_sha256"], "changed prompt")
        fingerprints[name + "/task.txt"] = entry["prompt_sha256"]
        fingerprints[name + "/guide.png"] = entry["guide_sha256"]
        zone, _ = review.parse(layout, check, entry["answer_raw"])
        require(
            zone == entry["zone"] and json.loads(entry["answer_raw"])["choice"] == entry["choice"],
            "wrong answer transcription",
        )
        target = labels[clip.times_ms().index(entry["ms"])]
        if len(target) == 2:
            target = target[0] + "1"
        require(target == entry["target"], "changed target")
        counts[zone] += 1
        if target != "unknown":
            scores["unknown" if zone == "unknown" else "correct" if zone == target else "wrong"] += 1
    require(counts == Counter(archive["counts"]) and scores == Counter(archive["scored"]), "wrong score")
    require(
        digest(fingerprints) == archive["inputs_sha256"] == evidence["inputs_sha256"],
        "changed guides or prompt",
    )
    require(evidence["matched"] == ids[::-1], "replies out of order")
    report = evidence["report"]
    require(
        report
        == {
            "method": "manual",
            "model": "Manual import (unverified)",
            "version": review.VERSION,
            "rows": 2,
            "cols": 1,
            "photos": 8,
            "on_shelf": counts["A1"] + counts["B1"],
            "off": counts["off"],
            "unknown": counts["unknown"],
            "zones": [
                {"id": z, "name": n, "count": counts[z]}
                for z, n in [("A1", "Upper row"), ("B1", "Lower row")]
            ],
            "selection": {
                "selected": 8,
                "pending": 0,
                "duplicate": 0,
                "different_size": 0,
                "unreadable": 0,
            },
        },
        "export differs from replies",
    )
    require(
        sha(json.dumps(report, indent=2).encode()) == evidence["counts_sha256"],
        "changed report download",
    )
    require(
        evidence["posts"] == {"guide": 16, "suggest-head": 8, "predict": 8, "reports": 1}
        and evidence["reopened_posts"] == 0
        and evidence["reopened_identical"] is True
        and evidence["sqlite"]
        == dict(media=3, runs=12, studies=3, pending_files=0, shelf_reports=0, photo_reports=1),
        "inconsistent replay",
    )
    return dict(
        photos=sum(counts.values()),
        scored=sum(scores.values()),
        correct=scores["correct"],
        unknown=counts["unknown"],
    )


def verify(root: Path):
    archive = batch_study(root)
    evidence = archive.pop("replay")
    summary = reconcile(root, archive, evidence)
    require(digest(archive) == RECORD and digest(evidence) == REPLAY, "changed archived evidence")
    return summary
