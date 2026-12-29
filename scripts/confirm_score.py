"""Independently check the paired camera exports and replay the four frozen policies."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from scripts.archives import digest
from scripts.batch_story import read
from scripts.confirmation import PROTOCOL, SAMPLE, SEED, verify_protocol
from scripts.field_policy import verify as check_earlier
from scripts.field_score import browser_score
from scripts.field_study import SPLIT
from sightline.contracts import Layout
from sightline.gaze import detector
from sightline.gaze.weights import sha256_file
from sightline.photos import review

ROOT = Path(__file__).resolve().parents[1]
CELLS = ("A1", "A2", "A3", "B1", "B2", "B3")
TARGETS = (*CELLS, "off")
ANSWERS = (*TARGETS, "unknown")
LEVELS = ("cell", "row", "bay")
METHODS = {
    "local": {
        "model": "Gaze-LLE",
        "version": "dinov2_vitb14_inout@v1.0.0 / Intel GPU OpenVINO FP16 / photo-grid-v1 / min score 0.14",
    },
    "manual": {"model": "Manual import (unverified)", "version": review.VERSION},
}
RECORD = "04d0a942ab69148b015f74931b5b2558a64db72bd609b93caa2ea8ea07a06bfb"


def require(ok, name):
    if not ok:
        raise ValueError("Follow-up camera check failed at " + name)


def grouped(zone, level):
    if zone in ("off", "unknown") or level == "cell":
        return zone
    if level == "row":
        return zone[0]
    if level == "bay":
        return "bay"
    raise ValueError("Unknown level.")


def score(triples, level="cell"):
    """Score a list of individual (target, local, second) observations in Python."""
    require(level in LEVELS, "grid scale")
    decisions = {name: [] for name in ("local", "fill", "check", "manual")}
    same_wrong = same_shelf = removed = lost = 0
    for values in triples:
        require(all(v in ANSWERS for v in values), "labels")
        t, g, a = (grouped(v, level) for v in values)
        decisions["local"].append((t, g, False))
        decisions["manual"].append((t, a, True))
        if g in ("off", "unknown"):
            chosen = a if g == "unknown" else g
            for name in ("fill", "check"):
                decisions[name].append((t, chosen, g == "unknown"))
        else:
            decisions["fill"].append((t, g, False))
            decisions["check"].append((t, g if g == a else "unknown", True))
            if t != "unknown" and g != a:
                lost += int(t == g)
                removed += int(t != g)
        if t != "unknown" and g == a and g not in ("unknown", t):
            same_wrong += 1
            same_shelf += int(g != "off")

    def count(rows):
        kept = [(t, e) for t, e, _ in rows if t != "unknown"]
        errors = [(t, e) for t, e in kept if e != t and e != "unknown"]
        return {
            "correct": sum(t == e for t, e in kept),
            "wrong": len(errors),
            "withheld": sum(e == "unknown" for _, e in kept),
            "falseShelf": sum(t == "off" for t, _ in errors),
            "wrongCell": sum("off" not in pair for pair in errors),
            "missedShelf": sum(e == "off" for _, e in errors),
            "consulted": sum(ask for _, _, ask in rows),
        }

    policies = {key: count(rows) for key, rows in decisions.items()}
    missing = sum(t == "unknown" for t, _, _ in triples)
    require(removed == policies["fill"]["wrong"] - policies["check"]["wrong"], "withheld mistakes")
    require(lost == policies["fill"]["correct"] - policies["check"]["correct"], "lost correct answers")
    return {
        "completed": len(triples),
        "unscorable": missing,
        "scorable": len(triples) - missing,
        "outside": sum(t == "off" for t, _, _ in triples),
        "policies": policies,
        "diagnostics": {
            "extraConsultations": sum(g in CELLS for _, g, _ in triples),
            "wrongRemoved": removed,
            "correctLost": lost,
            "sharedWrong": same_wrong,
            "sharedWrongShelf": same_shelf,
        },
    }


def intervals(frequencies):
    rows = []
    for n, removed, lost, frequency in frequencies:
        require(
            all(type(x) is int for x in (n, removed, lost, frequency)) and 1 <= frequency <= 20,
            "frequency",
        )
        require(n in (4, 8) and min(removed, lost) >= 0 and removed + lost <= n, "participant counts")
        rows.extend([(n, removed, lost)] * frequency)
    require(len(rows) == 20 and sum(n for n, _, _ in rows) == 156, "participant pool")
    data = np.array(sorted(rows), dtype=np.int64)
    draws = np.random.default_rng(SEED).integers(0, 20, size=(10_000, 20))
    sampled = data[draws].sum(axis=1)
    return {
        label: {
            "count": int(data[:, j].sum()),
            "per_selected": float(data[:, j].sum() / 156),
            "interval": np.percentile(sampled[:, j] / sampled[:, 0], (2.5, 97.5)).tolist(),
        }
        for j, label in enumerate(("wrongRemoved", "correctLost"), 1)
    }


def paired_export(triples, skipped):
    counts = Counter(triples)
    n = len(triples) + sum(skipped.values())
    selected = Counter(t for t, _, _ in triples) + Counter(skipped)
    require(set(selected).issubset(TARGETS), "known targets")
    return {
        "schema": "sightline-camera-paired-v1",
        "rows": 2,
        "cols": 3,
        "methods": METHODS,
        "selected": n,
        "selected_known": n,
        "missing": n - len(triples),
        "missing_manual": n - len(triples),
        "missing_local": 0,
        "selected_by_target": {t: selected[t] for t in ANSWERS},
        "missing_by_target": {t: skipped.get(t, 0) for t in ANSWERS},
        "joint": [
            {"target": t, "local": g, "manual": a, "count": count}
            for (t, g, a), count in sorted(counts.items())
        ],
        **score(triples),
    }


def single_export(triples, skipped):
    counts = Counter((t, a) for t, _, a in triples)
    matrix = {t: {v: counts[t, v] for v in ANSWERS} for t in TARGETS}
    return {
        "schema": "sightline-camera-check-v1",
        "source": "operator",
        "rows": 2,
        "cols": 3,
        "method": "manual",
        **METHODS["manual"],
        "selection": {
            "selected": len(triples) + skipped,
            "pending": skipped,
            "duplicate": 0,
            "different_size": 0,
            "unreadable": 0,
        },
        "score": browser_score(matrix, skipped, TARGETS),
    }


def compare_exports(base, index, triples, skipped):
    paths = {"check": base / f"paired-{index}.json", "pairs": base / f"joint-{index}.json"}
    require(read(paths["check"]) == single_export(triples, sum(skipped.values())), "manual export")
    expected = paired_export(triples, skipped)
    require(read(paths["pairs"]) == expected, "paired export")
    return expected, {key: sha256_file(path) for key, path in paths.items()}


def confirm_input(folder, grid, item, fingerprints, seen):
    layout = Layout(corners=grid["corners"], rows=2, cols=3, head=item["head"])
    task = (folder / "task.txt").read_bytes()
    require((folder / "guide.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"), "guide signature")
    files = {name: sha256_file(folder / name) for name in ("guide.png", "task.txt")}
    require(files == fingerprints["files"], "changed guide")
    key = re.search(rb'Set "check" to "([0-9a-f]{16})"', task)
    require(key and key[1] not in seen, "distinct guides")
    seen.add(key[1])
    check = key[1].decode()
    require(review.prompt(layout, check).encode() == task, "guide prompt")
    response = (folder / "answer.json").read_bytes()
    choice, _ = review.parse(layout, check, response.decode("utf-8-sig"))
    require(choice == item["zone"], "reply mismatch")
    return files, hashlib.sha256(response).hexdigest()


def collect(base: Path, plan, refs):
    before, after = (read(base / (k + ".json")) for k in ("prepare", "paired"))
    prep, final = (read(base / (k + "-proof.json")) for k in ("prepare", "paired"))
    require(before["browser"] == after["browser"], "browser")
    require(
        prep["sqlite"] == final["sqlite"]
        and prep["sqlite"]["photo_reports"] == prep["sqlite"]["shelf_reports"] == 0,
        "persistence",
    )
    cameras, files, answers = [], {}, {}
    images, keys = set(), set()
    people = defaultdict(lambda: [0, 0, 0])
    for i, (planned, x, y) in enumerate(
        zip(plan["groups"], before["groups"], after["groups"], strict=True)
    ):
        require(x["fingerprints"] == y["fingerprints"], "different marked or normalized images")
        status, skipped = Counter(), Counter()
        triples = []
        overlap = 0
        for src, initial, entry, fp in zip(
            planned["photos"], x["photos"], y["photos"], x["fingerprints"], strict=True
        ):
            tag, t = src["id"], src["target"]
            require(tag == initial["id"] and t in TARGETS and initial["zone"] is None, "input selection")
            g, a = entry.get("local"), entry["zone"]
            require(
                {k: v for k, v in entry.items() if k not in ("local", "zone")} | {"zone": None}
                == initial,
                "edited head",
            )
            require(fp["image"] not in images, "duplicate normalized photo")
            images.add(fp["image"])
            row = refs[tag]
            require(i == row.camera, "camera")
            person = people[row.subject]
            person[0] += 1
            status[entry["status"]] += 1
            folder = base / "readers" / tag
            if entry["head"] is None:
                require(
                    entry["status"] in {"missing", "multiple", "invalid"}
                    and a is g is None
                    and not folder.exists()
                    and "files" not in fp,
                    "detector skip",
                )
                skipped[t] += 1
                continue
            require(entry["status"] == "suggested" and a in ANSWERS and g in ANSWERS, "missing answer")
            overlap += int(detector.overlap(row.head, entry["head"]) > 0.50)
            files[tag], answers[tag] = confirm_input(folder, planned["grid"], entry, fp, keys)
            triples.append((t, g, a))
            if g in CELLS and a != g:
                person[1 if t != g else 2] += 1
        for pass_no, run in enumerate((x, y)):
            require(
                run["posts"]
                == {
                    "suggest-head": len(planned["photos"]),
                    "guide": 2 * len(triples),
                    "predict": pass_no * 2 * len(triples),
                }
                and run["reviewClicks"] == len(triples) + 2,
                "browser actions",
            )
        paired, exports = compare_exports(base, i, triples, skipped)
        cameras.append(
            {
                "camera": i,
                "status": dict(status),
                "above_half_iou": overlap,
                "exports": exports,
                "report": paired,
            }
        )
    frequency = Counter(map(tuple, people.values()))
    record = {
        "schema": "sightline-confirmation-v1",
        "protocol_sha256": PROTOCOL,
        "shard_sha256": SPLIT.sha256,
        "panel_sha256": SAMPLE,
        "guides_sha256": digest(files),
        "answers_sha256": digest(answers),
        "browser": before["browser"],
        "prepare_ui_sha256": prep["ui"],
        "paired_ui_sha256": final["ui"],
        "reader": "GPT-6.3 Astra in Codex",
        "prompt": review.VERSION,
        "detector": detector.VERSION,
        "detector_sha256": detector.MODEL.sha256,
        "guides": len(files),
        "parsed": len(answers),
        "reports_saved": 0,
        "cameras": cameras,
        "participant_counts": [[*key, n] for key, n in sorted(frequency.items())],
    }
    record["paired"] = intervals(record["participant_counts"])
    verify_counts(record)
    return record


def expand(joint):
    triples = []
    for row in joint:
        n = row["count"]
        require(type(n) is int and 0 < n <= 100 and len(triples) + n <= 100, "observation count")
        triples.extend([(row["target"], row["local"], row["manual"])] * n)
    return triples


def summarize(panels, levels):
    def metrics(selected, triples, off):
        return {
            "selected": selected,
            "skipped": selected - len(triples),
            "outside_selected": off,
            **{level: score(triples, level) for level in levels},
        }

    pool = [v for _, triples, _ in panels for v in triples]
    all_views = (sum(n for n, _, _ in panels), pool, sum(n for _, _, n in panels))
    return {"all": metrics(*all_views), "cameras": [metrics(*args) for args in panels]}


def earlier(root=ROOT):
    original = check_earlier(root)
    counts = read(root / "docs/camera-joint.json")
    panels = []
    for camera, pairs in zip(original["cameras"], counts["cameras"], strict=True):
        triples = []
        for target, matrix in pairs["local_by_astra"].items():
            for g, row in zip(counts["order"], matrix, strict=True):
                for a, n in zip(counts["order"], row, strict=True):
                    triples.extend([(target, g, a)] * n)
        panels.append((camera["selected"], triples, camera["outside"]))
    replay = summarize(panels, ("cell", "bay"))
    require(
        all(
            original["all"][k] == v
            for k, v in replay["all"]["cell"]["policies"]["fill"].items()
            if k in original["all"]
        ),
        "earlier study",
    )
    return replay


def verify_counts(record):
    require(record["schema"] == "sightline-confirmation-v1", "schema")
    require(
        record["protocol_sha256"] == PROTOCOL
        and record["panel_sha256"] == SAMPLE
        and record["shard_sha256"] == SPLIT.sha256,
        "inputs",
    )
    require(
        record["prompt"] == review.VERSION
        and record["detector"] == detector.VERSION
        and record["detector_sha256"] == detector.MODEL.sha256,
        "task versions",
    )
    panels = []
    for i, (camera, n) in enumerate(zip(record["cameras"], (80, 76), strict=True)):
        report = camera["report"]
        triples = expand(report["joint"])
        skipped = report["missing_by_target"]
        require(camera["camera"] == i and report["selected"] == n, "group sizes")
        require(
            set(skipped) == set(ANSWERS)
            and all(type(v) is int and 0 <= v <= n for v in skipped.values())
            and skipped["unknown"] == 0,
            "skips",
        )
        require(report == paired_export(triples, skipped), "recomputed operator export")
        status = camera["status"]
        overlap = camera["above_half_iou"]
        require(
            set(status) <= {"suggested", "multiple", "missing", "invalid"}
            and all(type(v) is int and v >= 0 for v in status.values())
            and sum(status.values()) == n
            and status.get("suggested") == len(triples)
            and type(overlap) is int
            and 0 <= overlap <= len(triples),
            "detection counts",
        )
        panels.append((n, triples, report["selected_by_target"]["off"]))
    views = summarize(panels, LEVELS)
    main = views["all"]["cell"]
    require(
        main["completed"] == record["guides"] == record["parsed"] and record["reports_saved"] == 0,
        "panel flow",
    )
    values = intervals(record["participant_counts"])
    for metric, result in values.items():
        require(
            result["count"] == main["diagnostics"][metric] and result == record["paired"][metric],
            "intervals",
        )
    return views


def verify(root=ROOT):
    verify_protocol()
    data = read(root / "docs/confirmation.json")
    require(digest(data) == RECORD, "archived counts")
    return {"follow_up": verify_counts(data), "intervals": data["paired"], "earlier": earlier(root)}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
