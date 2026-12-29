"""Count each instruction pair once. Never identify an actor or publish pixels."""

from __future__ import annotations

import argparse
from collections import Counter
from itertools import product
from pathlib import Path

from tools.customer.score import MODEL
from tools.customer.trial import ROOT, check, dump, load, sha
from tools.glance.score import AUDIT, category
from tools.referent.plates import packets, sequence
from tools.referent.sample import CHOICES, LOCK, MODES, SOURCE, SOURCES, WORK, prompts


def interpret(row):
    v = row["raw"].strip()
    return v if row["audited"] is True and v in (*CHOICES, "U") else "U"


def pair(first, second, answers):
    return category(answers[first], answers[second])


def keys(settings):
    return [k + h + y for k in settings for h, y in product(CHOICES, repeat=2)]


def pair_summary(settings, answers, heads=False):
    outcomes = {}
    for k, h in product(settings, CHOICES):
        case = k + h
        u, v = [k + y + h if heads else k + h + y for y in CHOICES]
        outcomes[case] = pair(u, v, answers)
    return outcomes


def outcomes(settings, answers):
    def counts(changes):
        freq = Counter(changes.values())
        return dict(n=len(changes), **{k: freq[k] for k in ("tracks", "reverse", "same", "incomplete")})

    cases = keys(settings)
    correct = [k for k in cases if k[-1] == answers[k]]
    return dict(
        n=len(cases),
        answered=sum(answers[k] in CHOICES for k in cases),
        a=sum(answers[k] == "A" for k in cases),
        correct=len(correct),
        aligned=sum(k[-2] == k[-1] for k in correct),
        opposed=sum(k[-2] != k[-1] for k in correct),
        follows_head=sum(answers[k] == k[-2] for k in cases),
        eyes=counts(pair_summary(settings, answers)),
        head=counts(pair_summary(settings, answers, True)),
        complete=sum(all(answers[k] == k[-1] for k in keys([setting])) for setting in settings),
    )


def compare_pairs(settings, first, second):
    a = pair_summary(settings, first)
    b = pair_summary(settings, second)
    freq = Counter((a[k] == "tracks", b[k] == "tracks") for k in a)
    changes = {
        k: sum(int(b[k + h] == "tracks") - int(a[k + h] == "tracks") for h in CHOICES) for k in settings
    }
    return dict(
        both=freq[True, True],
        lost=freq[True, False],
        gained=freq[False, True],
        neither=freq[False, False],
        differences=changes,
    )


def score(settings, answers):
    check(set(answers) == set(MODES), "Incorrect methods")
    result = {}
    for mode, record in answers.items():
        check(set(record) == set(keys(settings)) and set(record.values()) <= set("ABU"), "Bad trial")

        def group_by(name, replies=record):
            return {
                str(level): outcomes([k for k, s in settings.items() if s[name] == level], replies)
                for level in sorted({s[name] for s in settings.values()})
            }

        result[mode] = dict(
            **outcomes(settings, record), views=group_by("view"), spacing=group_by("spacing")
        )
    return result, compare_pairs(settings, answers["close"], answers["examples"])


def audited(work=WORK, *, ordering=sequence, expected=216):
    records = load(work / "records.json")
    order = ordering(records)
    check(order == load(work / "order.json"), "Different presentation order")
    logs = load(work / "receipts.json")
    check(len({row["session"] for row in logs}) == len(logs) == expected, "Context reuse")
    readings = []
    for code, row in zip(order, logs, strict=True):
        meta = records[code]
        check(row["id"] == code and set(row["audit"]) == AUDIT, "Wrong presentation")
        folder = work / "images" / code
        check(sha((folder / "read.txt").read_bytes()) == meta["text"], "Wrong question")
        check(sha((folder / "1.png").read_bytes()) == meta["png"], "Wrong input")
        ok = row["model"] == MODEL and all(v is True for v in row["audit"].values())
        readings.append(dict(**meta, raw=row["reply"], audited=ok))
    return readings


def report(sample, readings, published, root=ROOT):
    settings = sample["settings"]
    check(len(settings) == 18 and len(readings) == 216, "Wrong number of settings")
    answers = {m: {} for m in MODES}
    order = sequence({r["code"] for r in readings})
    for code, row in zip(order, readings, strict=True):
        check(row["code"] == code and row["mode"] in MODES, "Order mismatch")
        check(type(row["audited"]) is bool and isinstance(row["raw"], str), "Invalid record")
        answers[row["mode"]][row["case"]] = interpret(row)
    summary, added = score(settings, answers)
    return dict(
        schema="sightline-referent/1",
        protocol=LOCK,
        model=MODEL,
        source=SOURCES,
        prompts=prompts(root),
        sample=sample,
        readings=readings,
        answers=answers,
        summary=summary,
        examples_vs_close=added,
        authors=published,
    )


def fresh(source=SOURCE, work=WORK):
    from tools.referent.published import compare

    sample, pairs, records = packets(source)
    check(
        sample == load(work / "sample.json") and records == load(work / "records.json"),
        "Fresh packets differ",
    )
    return report(sample, audited(work), compare(source, **pairs))


def replay(source=SOURCE, root=ROOT):
    """Regenerate the pictures, labels and comparison rows without any private session records."""
    from tools.referent.published import compare

    saved = load(root / "docs/referent.json")
    sample, pairs, records = packets(source)
    check(sample == saved["sample"], "Selection changed")
    rows = saved["readings"]
    check(len(records) == len(rows), "Presentation count changed")
    for row in rows:
        fields = {k: v for k, v in row.items() if k not in ("raw", "audited")}
        check(records.get(row["code"]) == fields, "Pixels or question changed")
    current = report(sample, rows, compare(source, **pairs), root)
    check(current == saved, "Answers or comparison changed")
    return current


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument(
        "--replay", action="store_true", help="Check the saved decisions against the original archive"
    )
    args = parser.parse_args()
    target = ROOT / "docs/referent.json"
    if args.replay:
        data = replay(args.source)
    else:
        data = fresh(args.source)
        dump(target, data)
    print(sha(target.read_bytes()))
    for k, y in data["summary"].items():
        print(k, y["correct"], y["eyes"])
    print(data["examples_vs_close"])
