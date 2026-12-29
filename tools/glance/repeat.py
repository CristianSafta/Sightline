"""Identical-picture repeat. Never replace a first response."""

from __future__ import annotations

import argparse
import random
from collections import Counter
from statistics import mean

from tools.customer.score import MODEL, interpret
from tools.customer.trial import ROOT, check, dump, load, sha
from tools.glance.packets import ALL, EYES, NAMES, WORK, instructions, order_for
from tools.glance.score import AXES, category, pairs, public_rows, scores

LOCK = "eb6ff66513c27da6b5f699f658a468296bb9f041559542bf9e2d76190a042418"
LABELS = (*EYES, "X", "U")
SIGNED = dict(A=1, B=-1, X=0, U=0)


def schedule(frames, root=ROOT):
    source = (root / "docs/glance-repeat-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    check(sha(source) == LOCK, "Changed repeat protocol")
    _, ids = order_for(frames, instructions(root))
    order = sorted(ids[k] for k in NAMES)
    random.Random(41083).shuffle(order)
    return order, ids


def effect(answers, axis):
    return round(mean((SIGNED[answers[a]] - SIGNED[answers[b]]) / 2 for a, b in pairs(axis)), 8)


def compare(first, second):
    matrix = Counter((first[k], second[k]) for k in NAMES)
    same = sum(matrix[k, k] for k in LABELS)
    opposite = matrix["A", "B"] + matrix["B", "A"]
    different_eye = sum(
        category(d[a], d[b]) in {"tracks", "reverse"} for a, b in pairs("eyes") for d in (first, second)
    )
    return dict(
        identical=same,
        opposite=opposite,
        other=len(NAMES) - opposite - same,
        matrix={k: {t: matrix[k, t] for t in LABELS} for k in LABELS},
        eye_opposite=different_eye,
        both={
            axis: sum(
                first[a] == second[a] == "A" and first[b] == second[b] == "B" for a, b in pairs(axis)
            )
            for axis in AXES
        },
        effects={axis: [effect(first, axis), effect(second, axis)] for axis in AXES},
    )


def report(readings, root=ROOT):
    prior = load(root / "docs/glance.json")
    order, ids = schedule(prior["frames"], root)
    answers = {}
    for row, code in zip(readings, order, strict=True):
        k = row["id"]
        check(row["code"] == code == ids[k], "Mismatched repeat response")
        check(type(row["audited"]) is bool and isinstance(row["raw"], str), "Malformed repeat")
        answers[k] = interpret(1, row["raw"], row["audited"])
    result = compare(prior["answers"], answers)
    return dict(
        schema="sightline-glance-repeat/1",
        model=MODEL,
        protocol=LOCK,
        readings=readings,
        answers=answers,
        summary=scores(answers),
        comparison=result,
    )


def publish():
    frames = load(WORK / "frames.json")
    order, ids = schedule(frames)
    check(order == load(WORK / "repeat-order.json"), "Changed repeat order")
    prior = load(WORK / "receipts.json")
    rows = load(WORK / "repeat-receipts.json")
    check(len({row["session"] for row in prior + rows}) == len(ALL) + len(NAMES), "Context reuse")
    result = report(public_rows(WORK, order, ids, rows, frames))
    path = ROOT / "docs/glance-repeat.json"
    dump(path, result)
    print(sha(path.read_bytes()), result["comparison"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    if parser.parse_args().prepare:
        order, _ = schedule(load(WORK / "frames.json"))
        dump(WORK / "repeat-order.json", order)
    else:
        publish()
