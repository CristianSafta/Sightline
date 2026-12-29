"""Check the paired row-level study from anonymous counts, without the private photos."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np

from scripts.archives import ROWS_RESULTS, digest, verify_record
from scripts.survey_score import require, survey_labels
from sightline.demo import read_demo
from sightline.examples import SOURCES, source_path
from sightline.photos import review

ZONES = ["A1", "B1", "off", "unknown"]
DRAWS = 10_000
SEED = 276041


def row(zone):
    if zone in ("A1", "A2", "A3", "B1", "B2", "B3"):
        return zone[0] + "1"
    if zone not in ("off", "unknown"):
        raise ValueError("Unexpected zone.")
    return zone


def row_score(table):
    m = np.asarray(table)
    require(m.shape == (3, 4) and m.dtype.kind in "iu" and (m >= 0).all(), "Bad row counts.")
    n = int(m.sum())
    total = m.sum(axis=0)
    correct = int(np.trace(m))
    withheld = int(total[3])
    return dict(
        n=n,
        correct=correct,
        wrong=n - correct - withheld,
        withheld=withheld,
        answered=n - withheld,
        false_shelf=int(m[2, :2].sum()),
        off_targets=int(m[2].sum()),
        shelf=int(total[:2].sum()),
        counts=total.tolist(),
        confusion=table,
    )


def state(target, zone):
    return 2 if zone == 3 else int(target != zone)


def paired_cube(references, collapsed, direct):
    cube = np.zeros((3, 4, 4), dtype=int)
    for ref, c, d in zip(references, collapsed, direct, strict=True):
        cube[ZONES[:3].index(ref), ZONES.index(c), ZONES.index(d)] += 1
    return cube.tolist()


def describe(table):
    cube = np.asarray(table)
    require(
        cube.shape == (3, 4, 4) and cube.dtype.kind in "iu" and (cube >= 0).all(), "Invalid paired cube."
    )
    changes = np.zeros((3, 3), dtype=int)
    for t, c, d in np.ndindex(*cube.shape):
        changes[state(t, c), state(t, d)] += cube[t, c, d]
    return dict(
        collapsed=row_score(cube.sum(axis=2).tolist()),
        direct=row_score(cube.sum(axis=1).tolist()),
        changes=changes.tolist(),
    )


def difference(blocks, check):
    a = np.asarray(blocks)
    require(
        a.shape == (30,) and a.dtype.kind in "iu" and (abs(a) <= 2).all(),
        "Invalid participant differences.",
    )
    require(int(a.sum()) == check, "Differences by participant do not match overall totals.")
    ix = np.random.default_rng(SEED).integers(30, size=(DRAWS, 30))
    delta = a[ix].sum(axis=1) / 60
    return dict(
        net=check,
        per_photo=round(check / 60, 6),
        interval=np.quantile(delta, [0.025, 0.975]).round(6).tolist(),
        draws=DRAWS,
        seed=SEED,
    )


def study(cameras, blocks):
    require(len(cameras) == 2, "Both cameras are required.")
    by_camera = [describe(v) for v in cameras]
    require(all(c["collapsed"]["n"] == 30 for c in by_camera), "Expected 30 photos per camera.")
    combined = describe(np.asarray(cameras).sum(axis=0))
    net = combined["direct"]["correct"] - combined["collapsed"]["correct"]
    return dict(all=combined, camera=by_camera, change=difference(blocks, net))


def six_to_two(root, answers, choices):
    checks = []
    local = []
    for sid in SOURCES:
        _, clip, _, truth = read_demo(source_path(root / "demo", sid))
        for ex in json.loads((root / "demo/stills" / (sid + ".json")).read_bytes())["cases"]:
            zone = ex["answer"]["choice"].split(".")[0]
            target = truth[clip.times_ms().index(ex["ms"])]
            checks.append(
                dict(
                    sid=sid,
                    ms=ex["ms"],
                    jpeg_sha256=ex["jpeg_sha256"],
                    choice=choices[len(checks)],
                    target=row(target),
                    collapsed=row(zone),
                    direct=answers[len(checks)],
                )
            )
            local.append(row(ex["gaze"]["zone"]))
    require(len(checks) == 12, "Expected all 12 demonstrations.")
    scorable = [v for v in checks if v["target"] != "unknown"]
    table = paired_cube(*([e[k] for e in scorable] for k in ["target", "collapsed", "direct"]))
    return dict(photos=checks, scores=describe(table)), local


def inputs(root):
    doc = root / "docs"
    study_path, base_path = doc / "rows-choices.json", doc / "survey-choices.json"
    current, base = json.loads(study_path.read_bytes()), json.loads(base_path.read_bytes())
    verify_record(study_path, current)
    verify_record(base_path, base)
    permitted = {f"{z}.{how}" for z in ZONES[:2] for how in ["head", "eyes"]}
    permitted.update(("off", "unknown.blocked", "unknown.unclear", "unknown.lost", "invalid"))
    require(
        len(current["choices"]) == 72 and set(current["choices"]) <= permitted,
        "Invalid two-row choices.",
    )
    require(review.VERSION == current["version"], "Unexpected version.")
    answers = [v.split(".")[0] if v != "invalid" else "unknown" for v in current["choices"]]

    plan = (doc / "rows-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(plan).hexdigest() == current["plan"], "Changed two-row plan.")
    synthetic, previous = six_to_two(root, answers, current["choices"])
    previous += [row(v) for v in base["local"]["choices"]]
    require(current["local"]["version"] == base["local"]["version"], "Changed local version.")
    require(set(current["local"]["choices"]) <= set(ZONES), "Invalid local choices.")
    same = sum(a == b for a, b in zip(previous, current["local"]["choices"], strict=True))
    return (
        dict(
            version=review.VERSION,
            labels=ZONES,
            synthetic=synthetic,
            invalid=current["choices"].count("invalid"),
            local_same=same,
        ),
        [row(v) for v in survey_labels(base["choices"])],
        answers[12:],
    )


def collapsed_table(cell):
    fine = np.asarray(cell)
    m = np.zeros((3, 4), dtype=int)
    for t, c in np.ndindex(7, 8):
        m[t // 3, c // 3 if c != 7 else 3] += fine[t, c]
    return m.tolist()


def verify(root: Path):
    doc = root / "docs"
    report = json.loads((doc / "rows-results.json").read_bytes())
    facts, c, d = inputs(root)
    require(all(report[k] == v for k, v in facts.items()), "Unexpected row study values.")
    tables = report["paired"]
    expectation = study(tables, report["person_deltas"])
    require(report["scores"] == expectation, "Row scoring mismatch.")
    expected = np.asarray(tables).sum(axis=(0, 1))
    pairs = Counter(zip(c, d, strict=True))
    require(
        expected.tolist() == [[pairs[u, v] for v in ZONES] for u in ZONES],
        "The row answer pairs changed.",
    )

    survey = json.loads((doc / "survey-results.json").read_bytes())
    for camera, source in zip(expectation["camera"], survey["confusion"], strict=True):
        require(
            camera["collapsed"]["confusion"] == collapsed_table(source["survey"]),
            "Collapsed row data does not match the original app study.",
        )
    require(digest(report) == ROWS_RESULTS, "Changed paired two-row results.")
    return expectation
