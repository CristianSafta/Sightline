"""Verify the two camera checks and recompute paired uncertainty without photographs."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from scripts.archives import digest
from scripts.field_study import PANEL, PROTOCOL, SEED, SPLIT, verify_protocol
from sightline.contracts import Layout
from sightline.gaze import detector
from sightline.photos import review

TARGETS = ("A1", "B1", "off")
CHOICES = (*TARGETS, "unknown")
METHODS = ("astra", "gaze")
DRIVERS = {"astra": "replay", "gaze": "local"}
RECORD = "e292158bacd15d4a86fcfb2d516a9043d4f48c8a665aceff85f34284f246bc03"


def read(path):
    return json.loads(path.read_bytes())


def require(check, message):
    if not check:
        raise ValueError("Camera check: " + message)


def paired(records):
    """Rows are [photos, correct imported, correct local] per participant."""
    data = np.array(records, dtype=np.int64)
    rng = np.random.default_rng(SEED)
    sums = data[rng.integers(0, len(data), size=(10_000, len(data)))].sum(axis=1)
    lo, hi = np.percentile((sums[:, 1] - sums[:, 2]) / sums[:, 0], [2.5, 97.5])
    total, astra, gaze = data.sum(axis=0).tolist()
    return {
        "selected": total,
        "astra": astra,
        "gaze": gaze,
        "difference": (astra - gaze) / total,
        "interval": [float(lo), float(hi)],
    }


def browser_score(matrix, skipped, targets=TARGETS):
    """Count only completed checks within each camera. Match every exported field."""

    def scores(keys):
        n = sum(sum(matrix[t].values()) for t in keys)
        correct = sum(matrix[t][t] for t in keys)
        unknown = sum(matrix[t]["unknown"] for t in keys)
        return {"scorable": n, "correct": correct, "wrong": n - correct - unknown, "withheld": unknown}

    result = scores(targets)
    result.update(
        {
            "total": result["scorable"] + skipped,
            "pending": skipped,
            "unscorable": 0,
            "shelf": scores(targets[:-1]),
            "outside": scores(["off"]),
            "falseShelf": sum(matrix["off"][zone] for zone in targets[:-1]),
            "zones": [
                {
                    "id": t,
                    "intended": sum(matrix[t].values()),
                    "predicted": sum(matrix[x][t] for x in targets),
                    "matched": matrix[t][t],
                    "withheld": matrix[t]["unknown"],
                }
                for t in targets
            ],
            "matrix": matrix,
        }
    )
    return result


def totals(matrix, skipped):
    """Include every original target in the main study, even without a head."""
    s = browser_score(matrix, sum(skipped.values()))
    return {
        "correct": s["correct"],
        "wrong": s["wrong"],
        "withheld": s["withheld"],
        "unprocessed": s["pending"],
        "lower": {
            "intended": s["zones"][1]["intended"] + skipped["B1"],
            "assigned": s["zones"][1]["predicted"],
            "matched": s["zones"][1]["matched"],
        },
        "outside": s["outside"]["scorable"] + skipped["off"],
        "false_shelf": s["falseShelf"],
    }


def make_matrix(observations):
    counts = Counter(observations)
    return {t: {p: counts[t, p] for p in CHOICES} for t in TARGETS}


def sum_matrix(matrices):
    return {t: {p: sum(m[t][p] for m in matrices) for p in CHOICES} for t in TARGETS}


def rollup(cameras):
    skipped = {t: sum(c["skipped"][t] for c in cameras) for t in TARGETS}
    return {m: totals(sum_matrix([c[m]["matrix"] for c in cameras]), skipped) for m in METHODS}


def check_export(path, method, matrix, skipped):
    s = browser_score(matrix, skipped)
    raw = path.read_bytes()
    actual = json.loads(raw)
    local = method == "gaze"
    require(
        actual
        == {
            "schema": "sightline-camera-check-v1",
            "source": "operator",
            "rows": 2,
            "cols": 1,
            "method": "gaze" if local else "manual",
            "model": "Gaze-LLE" if local else "Manual import (unverified)",
            "version": (
                "dinov2_vitb14_inout@v1.0.0 / Intel GPU OpenVINO FP16 / photo-grid-v1 / min score 0.14"
                if local
                else review.VERSION
            ),
            "selection": {
                "selected": s["total"],
                "pending": skipped,
                "duplicate": 0,
                "different_size": 0,
                "unreadable": 0,
            },
            "score": s,
        },
        "The downloaded check does not match the observations.",
    )
    return hashlib.sha256(raw).hexdigest()


def confirm_reply(base, item, grid, files, replies):
    code = item["id"]
    folder = base / "readers" / code
    raw = (folder / "answer.json").read_bytes()
    task = (folder / "task.txt").read_bytes()
    image = (folder / "guide.png").read_bytes()
    setup = Layout(corners=grid["corners"], rows=2, cols=1, head=item["head"])
    check = re.search(rb'Set "check" to "([0-9a-f]{16})"', task)
    require(check and image.startswith(b"\x89PNG\r\n\x1a\n"), "Unexpected guide format.")
    key = check[1].decode()
    require(review.prompt(setup, key).encode() == task, "Changed instructions.")
    zone, _ = review.parse(setup, key, raw.decode("utf-8-sig"))
    require(zone == item["zone"], "Different recorded and imported answer.")
    files[code] = [hashlib.sha256(b).hexdigest() for b in (image, task)]
    replies[code] = hashlib.sha256(raw).hexdigest()


def collect(base: Path, plan: dict, refs: dict):
    checks = ["prepare", "local", "replay"]
    browser = [read(base / (action + ".json")) for action in checks]
    proof = [read(base / (action + "-proof.json")) for action in checks]
    require(proof[0] == proof[1] == proof[2], "Mixed app builds or saved reports.")
    require([v["browser"] for v in browser].count(browser[0]["browser"]) == 3, "Browser mismatch.")
    require(
        proof[0]["sqlite"]["photo_reports"] == proof[0]["sqlite"]["shelf_reports"] == 0,
        "Unexpected saved report.",
    )
    cameras, guides, answers = [], {}, {}
    participants = defaultdict(lambda: [0, 0, 0])
    for i, group in enumerate(plan["groups"]):
        observations = {method: [] for method in METHODS}
        logged = [v["groups"][i]["photos"] for v in browser]
        skipped = dict.fromkeys(TARGETS, 0)
        status = Counter()
        overlaps = 0
        for photo, initial, local, manual in zip(group["photos"], *logged, strict=True):
            code, target = photo["id"], photo["target"]
            baseline = initial | {"zone": None}
            require(
                initial["id"] == code
                and initial["zone"] is None
                and all((r | {"zone": None}) == baseline for r in (manual, local)),
                "Head or selection changed between sessions.",
            )
            status[initial["status"]] += 1
            person = participants[refs[code].subject]
            person[0] += 1
            if initial["head"] is None:
                require(
                    initial["status"] in {"missing", "invalid", "multiple"}
                    and manual["zone"] is None
                    and local["zone"] is None,
                    "Estimate for skipped photo.",
                )
                skipped[target] += 1
                continue
            require(initial["status"] == "suggested", "Unexpected head source.")
            overlaps += int(detector.overlap(refs[code].head, initial["head"]) > 0.50)
            confirm_reply(base, manual, group["grid"], guides, answers)
            for j, (method, row) in enumerate(zip(METHODS, [manual, local], strict=True), 1):
                require(row["zone"] in CHOICES, "Unknown choice.")
                person[j] += int(row["zone"] == target)
                observations[method].append((target, row["zone"]))

        camera = {
            "camera": i,
            "selected": len(group["photos"]),
            "status": dict(status),
            "above_half_iou": overlaps,
            "skipped": skipped,
        }
        for method, values in observations.items():
            matrix = make_matrix(values)
            report = base / (DRIVERS[method] + "-" + str(i) + ".json")
            camera[method] = {
                "matrix": matrix,
                "summary": totals(matrix, skipped),
                "export_sha256": check_export(report, method, matrix, sum(skipped.values())),
            }
        cameras.append(camera)
    grouped = sorted(participants.values())
    record = {
        "schema": "sightline-field-study-v1",
        "protocol_sha256": PROTOCOL,
        "shard_sha256": SPLIT.sha256,
        "panel_sha256": read(base / "inputs.json")["panel"],
        "guides_sha256": digest(guides),
        "answers_sha256": digest(answers),
        "guides": len(guides),
        "parsed": len(answers),
        "browser": browser[0]["browser"],
        "ui_sha256": proof[0]["ui"],
        "reports_saved": 0,
        "reader": "GPT-6.3 Astra in Codex",
        "prompt": review.VERSION,
        "detector": detector.VERSION,
        "detector_sha256": detector.MODEL.sha256,
        "cameras": cameras,
        "participants": grouped,
        "paired": paired(grouped),
        "totals": rollup(cameras),
    }
    validate(record)
    return record


def validate(data):
    """Public recalculation. Reject camera histories that cannot share the same panel."""
    verify_protocol()
    require(data["schema"] == "sightline-field-study-v1", "Unknown study format.")
    require(
        data["protocol_sha256"] == PROTOCOL
        and data["shard_sha256"] == SPLIT.sha256
        and data["panel_sha256"] == PANEL,
        "Changed panel.",
    )
    require(
        data["detector"] == detector.VERSION
        and data["detector_sha256"] == detector.MODEL.sha256
        and data["prompt"] == review.VERSION
        and data["reports_saved"] == 0,
        "Unexpected workflow.",
    )
    panels = data["participants"]
    require(
        len(panels) == 20
        and panels == sorted(panels)
        and all(n in (2, 4) and 0 <= a <= n and 0 <= g <= n for n, a, g in panels),
        "Unexpected participant grouping.",
    )
    cameras = data["cameras"]
    require([c["camera"] for c in cameras] == [0, 1], "Expected two cameras.")
    require([c["selected"] for c in cameras] == [40, 38], "Unexpected panel size.")
    for c in cameras:
        selected, skipped, status = c["selected"], c["skipped"], c["status"]
        n = status["suggested"]
        require(
            set(status) <= {"suggested", "multiple", "invalid", "missing"}
            and all(type(k) is int and k >= 0 for k in status.values())
            and sum(status.values()) == selected
            and n + sum(skipped.values()) == selected
            and 0 <= c["above_half_iou"] <= n,
            "Detector count mismatch.",
        )
        require(
            set(skipped) == set(TARGETS) and all(type(k) is int and k >= 0 for k in skipped.values()),
            "Skipped targets are missing.",
        )
        for m in METHODS:
            table = c[m]["matrix"]
            require(
                set(table) == set(TARGETS)
                and all(set(v) == set(CHOICES) for v in table.values())
                and all(type(x) is int and x >= 0 for v in table.values() for x in v.values())
                and sum(sum(v.values()) for v in table.values()) == n,
                "Invalid table.",
            )
            require(totals(table, skipped) == c[m]["summary"], "Total differs from table.")
        for t in TARGETS:
            require(
                len({sum(c[m]["matrix"][t].values()) for m in METHODS}) == 1, "Different target sets."
            )

    require(
        sum(c["status"]["suggested"] for c in cameras) == data["guides"] == data["parsed"],
        "Replies do not account for the guided pictures.",
    )
    require(rollup(cameras) == data["totals"], "The pooled counts do not reconcile.")
    result = paired(panels)
    require(
        result == data["paired"]
        and result["selected"] == 78
        and all(result[m] == data["totals"][m]["correct"] for m in METHODS),
        "Paired counts differ.",
    )
    return result


def verify(root):
    record = read(root / "docs/camera-results.json")
    require(digest(record) == RECORD, "The archived record has changed.")
    return validate(record)
