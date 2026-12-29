"""Score matched eye pairs under face-only reductions and region controls."""

from __future__ import annotations

import argparse
from collections import Counter
from itertools import product
from pathlib import Path

from tools.customer.score import MODEL
from tools.customer.trial import ROOT, check, dump, load, sha
from tools.glance.score import CATEGORIES, category
from tools.referent.sample import CAMERA, CHOICES, SITE, SOURCE
from tools.referent.score import audited, interpret

TARGET = "docs/referent-stress.json"
CONTRASTS = (
    ("eyes", "lower"),
    ("quarter", "native"),
    ("half", "native"),
    ("eyes", "native"),
    ("lower", "native"),
    ("quarter", "half"),
)


def cases(settings):
    return [k + s["head"] + target for k, s in settings.items() for target in CHOICES]


def status(settings, answers):
    return {k: category(*(answers[k + s["head"] + t] for t in CHOICES)) for k, s in settings.items()}


def summarize(settings, answers):
    names = cases(settings)
    results = status(settings, answers)
    calls = Counter(answers[k] for k in names)
    count = Counter(results.values())
    hits = [k for k in names if k[-1] == answers[k]]
    return dict(
        pairs=len(settings),
        **{c: count[c] for c in CATEGORIES},
        n=len(names),
        answered=calls["A"] + calls["B"],
        unclear=calls["U"],
        a=calls["A"],
        correct=len(hits),
        aligned=sum(k[-2] == k[-1] for k in hits),
        opposed=sum(k[-2] != k[-1] for k in hits),
        follows_head=sum(answers[k] == k[-2] for k in names),
    )


def comparison(settings, reference, alternative):
    outcomes = [status(settings, replies) for replies in (reference, alternative)]
    freq = Counter(tuple(values[k] == "tracks" for values in outcomes) for k in settings)
    delta = {k: int(outcomes[1][k] == "tracks") - int(outcomes[0][k] == "tracks") for k in settings}

    def mark(k, answers):
        return "unclear" if answers[k] == "U" else "hit" if answers[k] == k[-1] else "miss"

    per_picture = Counter((mark(k, reference), mark(k, alternative)) for k in cases(settings))
    levels = ("hit", "miss", "unclear")
    return dict(
        both=freq[True, True],
        lost=freq[True, False],
        gained=freq[False, True],
        neither=freq[False, False],
        differences=delta,
        net=sum(delta.values()),
        pictures={a: {b: per_picture[a, b] for b in levels} for a in levels},
    )


def stats(settings, answers):
    result = {}
    names = set(cases(settings))
    for mode, values in answers.items():
        check(set(values) == names and set(values.values()) <= set("ABU"), "Unexpected trial")
        breakdown = {}
        for column in ("site", "view", "spacing"):
            levels = sorted({s[column] for s in settings.values()})
            breakdown[column] = {
                str(v): summarize({k: s for k, s in settings.items() if s[column] == v}, values)
                for v in levels
            }
        result[mode] = dict(**summarize(settings, values), **breakdown, labels=status(settings, values))
    contrasts = {a + "_vs_" + r: comparison(settings, answers[r], answers[a]) for a, r in CONTRASTS}
    return dict(summary=result, comparisons=contrasts)


def validate(settings, first):
    combinations = Counter((s["site"], s["view"], s["spacing"]) for s in settings.values())
    check(combinations == Counter(product(SITE, CAMERA, (1, 2, 3))), "Unbalanced conditions")
    old = {i for s in first.values() for i in (*s["ids"].values(), *s["refs"].values())}
    labels = {s["head"] for s in settings.values()}
    check(labels == set(CHOICES), "Unknown head instruction")
    check(
        {k + v for k, s in settings.items() for v in s["ids"]} == set(cases(settings)), "Invalid query"
    )
    check(sum(s["first"] == "A" for s in settings.values()) == 9, "Letter imbalance")
    check(sum(s["first"] == s["head"] for s in settings.values()) == 9, "Head imbalance")
    current = {i for s in settings.values() for i in s["ids"].values()}
    check(len(current) == 36 and not old & current, "Picture reuse")
    check([k for k, s in settings.items() if s.get("protected")] == ["13"], "Protected area changed")


def report(sample, readings, root=ROOT):
    from tools.referent.stress_input import LOCK, MODES, prompts, sequence

    settings = sample["settings"]
    first = load(root / "docs/referent.json")
    validate(settings, first["sample"]["settings"])
    questions = prompts(root)
    check(len({r["code"] for r in readings}) == len(readings) == 180, "Repeated or missing task")
    check(len({r["png"] for r in readings}) == len(readings), "Duplicate input")
    answers = {m: {} for m in MODES}
    per_question = {}
    for code, row in zip(sequence([r["code"] for r in readings]), readings, strict=True):
        check(code == row["code"] and row["mode"] in MODES, "Order or method changed")
        check(type(row["audited"]) is bool and isinstance(row["raw"], str), "Invalid answer")
        k = row["case"]
        check(per_question.setdefault(k, row["text"]) == row["text"], "Question differs within picture")
        answers[row["mode"]][k] = interpret(row)
    ordinary = {k: s for k, s in settings.items() if not s.get("protected")}
    restricted = {m: {k: v for k, v in a.items() if k[:-2] in ordinary} for m, a in answers.items()}
    return dict(
        schema="sightline-referent-stress/1",
        protocol=LOCK,
        model=MODEL,
        prompts=questions,
        sample=sample,
        readings=readings,
        answers=answers,
        **stats(settings, answers),
        without_protected=stats(ordinary, restricted),
    )


def fresh(source=SOURCE, replay=False):
    from tools.referent.stress_input import WORK, packets, sequence

    sample, records = packets(source)
    if replay:
        published = load(ROOT / TARGET)
        replies = published["readings"]
        for row in replies:
            meta = {k: v for k, v in row.items() if k not in {"raw", "audited"}}
            check(records.get(row["code"]) == meta, "Picture or prompt changed")
        result = report(sample, replies)
        check(result == published, "Stress results differ")
    else:
        check(
            load(WORK / "sample.json") == sample and load(WORK / "records.json") == records,
            "Original inputs changed",
        )
        result = report(sample, audited(WORK, ordering=sequence, expected=180))
        dump(ROOT / TARGET, result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    data = fresh(args.source, args.replay)
    print(sha((ROOT / TARGET).read_bytes()))
    for name, r in data["summary"].items():
        print(name, {k: v for k, v in r.items() if isinstance(v, int)})
    for name, comp in data["comparisons"].items():
        print(name, {k: v for k, v in comp.items() if isinstance(v, int)})
