"""Recheck the survey handoff against its published aggregate sufficient statistics."""

import json
from collections import Counter
from pathlib import Path

import numpy as np

from scripts.archives import SURVEY_RESULTS, digest, verify_record
from sightline.contracts import Layout
from sightline.photos import review

LABELS = ["A1", "A2", "A3", "B1", "B2", "B3", "off", "unknown"]
ARMS = ("survey", "original", "repeat", "local", "original_local")
DRAWS = 10_000
SEED = 712301


def require(test, why):
    if not test:
        raise ValueError(why)


def counts(truth, answers):
    if len(truth) != len(answers):
        raise ValueError("Unequal number of observations.")
    cells = [[0] * 8 for _ in range(7)]
    for y, a in zip(truth, answers, strict=True):
        cells[LABELS[:-1].index(y)][LABELS.index(a)] += 1
    return cells


def summarize(cells):
    m = np.asarray(cells)
    require(
        m.shape == (7, 8) and m.dtype.kind in "iu" and (m >= 0).all(),
        "Expected 7 × 8 non-negative integer counts.",
    )
    by_choice = m.sum(axis=0)
    answered = int(by_choice[:7].sum())
    n = int(m.sum())
    correct = int(np.trace(m))
    on_answered = int(m[:6, :7].sum())
    on_correct = int(np.trace(m[:6, :6]))
    return dict(
        n=n,
        answered=answered,
        correct=correct,
        wrong=answered - correct,
        withheld=n - answered,
        shelf=int(by_choice[:6].sum()),
        off=int(by_choice[6]),
        cells=by_choice[:6].tolist(),
        off_targets=int(m[6, :].sum()),
        false_shelf=int(m[6, :6].sum()),
        off_hits=int(m[6, 6]),
        on_answered=on_answered,
        on_correct=on_correct,
        on_targets=int(m[:6, :].sum()),
        conditional_accuracy=round(correct / answered, 6) if answered else None,
    )


def compare(blocks, paired):
    """Each row contains changes in answers and exact hits on two shots of one person."""
    delta = np.asarray(blocks)
    require(
        delta.shape == (30, 2) and delta.dtype.kind in "iu" and (abs(delta) <= 2).all(),
        "Invalid participant changes.",
    )
    draws = np.random.default_rng(SEED).integers(30, size=(DRAWS, 30))
    percentiles = np.quantile(delta[draws].sum(axis=1) / 60, [0.025, 0.975], axis=0)
    result = {}
    for i, name in enumerate(["answered", "correct"]):
        d = paired["survey"][name] - paired["original"][name]
        require(int(delta[:, i].sum()) == d, "Participant changes do not match overall counts.")
        result[name] = {
            "net": d,
            "per_photo": round(d / 60, 6),
            "interval": np.round(percentiles[:, i], 6).tolist(),
        }
    return result


def summary(cameras, blocks):
    require(len(cameras) == 2, "Expected two views.")
    by_camera = []
    for cam in cameras:
        labels = [sum(row) for row in cam["survey"]]
        s = {k: summarize(cam[k]) for k in ARMS}
        require(
            all(s[k]["n"] == 30 and labels == [sum(row) for row in cam[k]] for k in ARMS),
            "Each method must cover the same camera references.",
        )
        by_camera.append(s)
    all_scores = {
        arm: summarize((np.asarray(cameras[0][arm]) + np.asarray(cameras[1][arm])).tolist())
        for arm in ARMS
    }
    return dict(all=all_scores, cameras=by_camera, difference_vs_original=compare(blocks, all_scores))


def shared_cells(y, a, b):
    cells = Counter(
        (r == s, r == t, s == t) for r, s, t in zip(y, a, b, strict=True) if "unknown" not in (s, t)
    )
    return dict(
        n=sum(cells.values()),
        survey_hits=sum(n for (u, _, _), n in cells.items() if u),
        other_hits=sum(n for (_, v, _), n in cells.items() if v),
        same=sum(n for (_, _, w), n in cells.items() if w),
    )


def survey_labels(values):
    require(isinstance(values, list) and len(values) == 60, "Expected all 60 decisions.")
    valid = set(
        review._choices(Layout(head=(0, 0.1, 0.2, 0.3), corners=((0, 0), (1, 0), (1, 1), (0, 1))))
    )
    require(
        all(isinstance(v, str) and v in valid | {"invalid"} for v in values), "Invalid photo decision."
    )
    return [v.partition(".")[0] if v != "invalid" else "unknown" for v in values]


def verify(root: Path):
    doc = root / "docs"
    record = json.loads((doc / "survey-results.json").read_bytes())
    data = json.loads((doc / "survey-choices.json").read_bytes())
    original = json.loads((doc / "blind-choices.json").read_bytes())
    pilot = json.loads((doc / "diagnostics.json").read_bytes())["pilot"]["confusion"]["zone"]
    for name, item in [("survey-choices", data), ("blind-choices", original)]:
        verify_record(doc / (name + ".json"), item)
    require(
        record["labels"] == LABELS and record["version"] == review.VERSION,
        "Survey grid or version changed.",
    )
    preds = {
        "survey": survey_labels(data["choices"]),
        "local": data["local"]["choices"],
        "original_local": data["original_local"],
        "original": original["picks"],
        "repeat": original["repeat"],
    }
    result = summary(record["confusion"], record["person_deltas"])
    require(result == record["scores"], "Survey counts or intervals changed.")
    require(pilot["labels"] == LABELS, "Unexpected benchmark labels.")
    for key, method in (("original", "astra"), ("original_local", "gaze")):
        matrix = np.sum([view[key] for view in record["confusion"]], axis=0)
        require(matrix.tolist() + [[0] * 8] == pilot[method], "Benchmark confusion differs from pilot.")
    require(
        preds["original_local"] == preds["local"]
        and all(cam["local"] == cam["original_local"] for cam in record["confusion"]),
        "Local CPU and survey decisions no longer match the archived comparison.",
    )
    totals = result["all"]
    for k, p in preds.items():
        s = totals[k]
        require(
            len(p) == 60
            and Counter(p)
            == Counter(dict(zip(LABELS, s["cells"] + [s["off"], s["withheld"]], strict=True))),
            "Unexpected photo totals.",
        )
        if k != "survey":
            joint = record["shared"][k]
            calc = shared_cells(["unknown"] * 60, preds["survey"], p)
            require(all(joint[n] == calc[n] for n in ("n", "same")), "Changed joint answer set.")
            require(
                abs(joint["survey_hits"] - joint["other_hits"]) <= joint["n"] - joint["same"],
                "Shared correct counts conflict with identical predictions.",
            )
            if k == "original_local":
                require(
                    joint == record["shared"]["local"],
                    "Identical local decisions have different scores.",
                )
            for key, m in (("survey_hits", "survey"), ("other_hits", k)):
                r = totals[m]
                require(
                    0 <= joint[key] <= joint["n"]
                    and 0 <= r["correct"] - joint[key] <= r["answered"] - joint["n"],
                    "Wrong paired count.",
                )
    require(record["invalid"] == data["choices"].count("invalid"), "Invalid count changed.")
    require(digest(record) == SURVEY_RESULTS, "Survey result differs from the frozen study.")
    return result
