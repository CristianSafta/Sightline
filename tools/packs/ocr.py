"""Score frozen, blinded OCR decisions separately. Export aggregate counts only."""

from __future__ import annotations

import argparse
import json
import math

from tools.packs.cases import FOLDER, LETTERS, cue, dump, keep, need, normalized, terms
from tools.packs.embed import ROOT, sha
from tools.packs.score import METHODS, outcome, pairs, summarize, unique, verify

FREEZE = "cdea13a86613eb71e7ed3257558b436cea2bcc81e8f4d98fe58ae96848f76faf"
CHOICES = "3cf407f953da381e65ea141749a6a1ec44d28d6239286c6e40474297125810ec"
AGGREGATE = "a84b9b110d852f61622c8534c839f0395a156264449972d0ef1823ea76bd690d"
PRIVATE = ROOT / ".local/carton-ocr"


def read_choice(pred, case, prompt):
    need(
        sha(prompt) == pred["prompt_sha256"] and case["png"] == pred["png_sha256"],
        "OCR input mismatch",
    )
    options = case["options"]
    pick = pred["guess"]
    need(pick in list(LETTERS[: len(options)]), "OCR guess outside list")
    rank = pred["rank"]
    accept = pred["accept"]
    tie = pred["tie"]
    need(type(accept) is bool and type(tie) is bool, "OCR flags")
    need(
        type(rank) in (int, float)
        and math.isfinite(rank)
        and (0 <= rank <= 0.2 or 0.4 <= rank <= 0.6 or 0.8 <= rank <= 1)
        and accept == (rank >= 0.8)
        and not (tie and accept),
        "OCR tier",
    )
    return dict(
        guess=options[LETTERS.index(pick)], accept=accept, rank=rank, flag="match" if accept else "defer"
    )


def collect_ocr():
    verify()
    configured = (PRIVATE / "freeze.json").read_bytes()
    need(sha(configured) == FREEZE, "OCR implementation differs")
    record = json.loads((ROOT / "docs/cartons-results.json").read_bytes())
    data = json.loads((PRIVATE / "results.json").read_bytes(), object_pairs_hook=unique)
    spec = terms()
    rows = record["cases"]
    need(set(data) == {r["key"] for r in rows}, "Different OCR cases")
    for row in rows:
        prompt = cue(spec, row["omitted"], row["options"])
        answer = read_choice(data[row["key"]], row, prompt)
        answer["grade"] = outcome(row, answer)
        row["answers"]["ocr"] = answer
    choices = {k: {p: r[p] for p in ("guess", "accept", "rank", "tie")} for k, r in data.items()}
    need(sha(dump(choices)) == CHOICES, "OCR predictions changed")
    stats = summarize(rows, ("ocr",))
    for group in stats["families"].values():
        del group["ocr"]["budget"]["selected"]
    stats["pairs"] = {name + "_vs_ocr": pairs(rows, name, "ocr") for name in METHODS}
    return dict(
        **stats,
        schema="sightline-cartons-ocr/1",
        freeze=json.loads(configured),
        choices=CHOICES,
        top_ties=sum(p["tie"] for p in data.values()),
    )


def verify_ocr(root=ROOT):
    raw = normalized(root / "docs/carton-ocr-results.json")
    need(sha(raw) == AGGREGATE, "OCR summary changed")
    data = json.loads(raw, object_pairs_hook=unique)
    need(sha(dump(data["freeze"])) == FREEZE and data["choices"] == CHOICES, "OCR binding")
    for name, expected in data["freeze"]["files"].items():
        need(sha(normalized(root / name)) == expected, "OCR source changed")
    primary = json.loads(normalized(root / "docs/cartons-results.json"))
    total = data["totals"]["ocr"]
    for split in ("present", "missing", "budget"):
        summands = [f["ocr"][split] for f in data["families"].values()]
        for key, value in total[split].items():
            need(sum(r[key] for r in summands) == value, "OCR totals")
    for key, table in data["pairs"].items():
        first = primary["totals"][key.split("_vs_")[0]]
        for grade, row in table.items():
            split = "missing" if grade == "false" else "present"
            need(
                sum(row.values()) == total[split]["total"] == 48
                and row["both"] + row["first_only"] == first[split][grade]
                and row["both"] + row["second_only"] == total[split][grade],
                "OCR pair totals",
            )
    return total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true")
    if parser.parse_args().collect:
        report = collect_ocr()
        keep(FOLDER / "ocr.json", dump(report))
        print(sha(dump(report)))
        print(report["totals"])
    else:
        print(verify_ocr())
