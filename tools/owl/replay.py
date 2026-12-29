"""Reconstruct local OWLv2 decisions from raw winners, without model weights, images or inference."""

from __future__ import annotations

import argparse
import json
import math
from itertools import groupby
from pathlib import Path
from statistics import median

from tools.owl.method import (
    CROP,
    CROP_SHA,
    CUTOFF,
    PATCHES,
    PHRASE,
    THREADS,
    decision,
    fingerprint,
)
from tools.owl.weights import FILES, LOCAL, REPOSITORY, REVISION
from tools.soup.cases import REF_SHA, keep, sequence, sha
from tools.soup.score import REPORT, SUBSETS, dump, grade, read_mask, unique
from tools.soup.score import verify as verify_recovery
from tools.soup.source import ROOT, need

ALGORITHM = "5662213b96d1442887158c89da6bfcd26233fd86280712df00d1e83559304cc2"
PUBLISHED = "e314926b12e1f61621d1242e292beb624ed5c3f5dc23f4b1339eeb1ddb668e69"
MODES = (*CUTOFF, "astra")


def metadata(raw, root):
    expected = fingerprint(root)
    need(sha(dump(expected)) == ALGORITHM, "Changed reader or protocol")
    static = dict(
        files=expected,
        repository=REPOSITORY,
        revision=REVISION,
        weights=FILES["model.safetensors"][1],
        reference=REF_SHA,
        crop=list(CROP),
        crop_rgb=CROP_SHA,
        phrase=PHRASE,
        cutoff=CUTOFF,
        tokens=[49406, 736, 537, 3867, 9867, 7077, 753, 49407] + [0] * 8,
        device="cpu",
        threads=THREADS,
    )
    for name, value in static.items():
        need(dump(raw[name]) == dump(value), f"Unexpected {name}")
    need(type(raw["exemplar_patch"]) is int and 0 <= raw["exemplar_patch"] < PATCHES, "Exemplar index")
    need(type(raw["peak_bytes"]) is int and 0 < raw["peak_bytes"] <= 5_000_000_000, "Memory budget")
    need(type(raw["setup_ns"]) is int and raw["setup_ns"] > 0, "Missing setup time")
    need(raw["versions"]["transformers"] == "5.27.1", "Wrong Transformers version")


def scored(measurement, truth):
    need(set(measurement) == {"key", "query", "ns", *CUTOFF}, "Unexpected reading")
    need(measurement["key"] == truth["key"] and measurement["query"] == truth["query"], "Wrong pairing")
    need(type(measurement["ns"]) is int and measurement["ns"] > 0, "Invalid elapsed time")
    row = {k: truth[k] for k in ("scene", "frame", "key", "kind")}
    row["ns"] = measurement["ns"]
    kind = row["kind"]
    mask = None if kind == "distractor" else read_mask(truth["reference"]["mask"])
    answers = row["answers"] = {"astra": truth["answers"]["astra"]}
    for mode in CUTOFF:
        raw = measurement[mode]
        choice = decision(mode, raw)
        answers[mode] = dict(
            **choice,
            logit=raw["logit"],
            grade=grade(choice["point"], kind, mask),
            center_grade=grade(choice["center"], kind, mask),
        )
    return row


def paired(group, mode, correct):
    tally = dict(both=0, astra_only=0, local_only=0, neither=0)
    for answers in group:
        a = answers["astra"]["grade"] == correct
        b = answers[mode]["grade"] == correct
        tally["both" if a and b else "astra_only" if a else "local_only" if b else "neither"] += 1
    return tally


def diagnostics(groups, mode):
    targets = [a[mode] for a in groups["target"]]
    negatives = [a[mode] for a in groups["distractor"]]
    hits = [a["logit"] for a in targets if a["center_grade"] == "hit"]
    false = [a["logit"] for a in negatives if a["center_grade"] == "false"]
    # For acceptance at or above a cutoff, a tie with any false proposal cannot qualify.
    ceiling = None
    if targets and negatives:
        highest_false = max(false, default=-math.inf)
        ceiling = sum(x > highest_false for x in hits)
    return dict(
        center_hit=len(hits),
        center_wrong=sum(a["center_grade"] == "off" for a in targets),
        center_outside=sum(a["center"] is None for a in targets),
        center_false=len(false),
        zero_false_ceiling=ceiling,
    )


def summary(rows):
    groups = {
        kind: [r["answers"] for r in rows if r["kind"] == kind]
        for kind in ("target", "distractor", "excluded")
    }
    metrics = {}
    for mode in MODES:

        def count(kind, label, key=mode):
            return sum(a[key]["grade"] == label for a in groups[kind])

        metrics[mode] = dict(
            hit=count("target", "hit"),
            wrong=count("target", "off"),
            miss=count("target", "withheld"),
            false=count("distractor", "false"),
            absent=count("distractor", "withheld"),
            excluded_on=count("excluded", "hit"),
            excluded_off=count("excluded", "off"),
            excluded_withheld=count("excluded", "withheld"),
            invalid=sum(count(kind, "invalid") for kind in groups),
        )
    times = sorted(r["ns"] for r in rows)
    return dict(
        count={k: len(v) for k, v in groups.items()},
        metrics=metrics,
        diagnostics={k: diagnostics(groups, k) for k in CUTOFF},
        pairs={
            kind: {k: paired(groups[kind], k, good) for k in CUTOFF}
            for kind, good in (("target", "hit"), ("distractor", "withheld"))
        },
        runtime_ns={"median": median(times), "p95": times[math.ceil(0.95 * len(times)) - 1]},
    )


def block(subset, observations, cases):
    # Join only after checking the archived shuffled queue, independently of recording order.
    truth = {(r["scene"], r["frame"]): r for r in cases}
    need(len(truth) == len(cases) == len(observations), "Wrong number of cases")
    scored_by_key = {}
    for idx, obs in zip(sequence(subset), observations, strict=True):
        scored_by_key[obs["key"]] = scored(obs, truth[idx])
    need(len(scored_by_key) == len(cases), "Duplicate observation")
    rows = [scored_by_key[c["key"]] for c in cases]
    return dict(
        cases=rows,
        totals=summary(rows),
        by_scene={s: summary(list(group)) for s, group in groupby(rows, key=lambda r: r["scene"])},
    )


def rebuild(raw, root=ROOT):
    metadata(raw, root)
    verify_recovery(root)
    original = json.loads((root / "docs/recovery-results.json").read_bytes(), object_pairs_hook=unique)
    report = dict(
        schema="sightline-owl/1",
        recovery=REPORT,
        algorithm=ALGORITHM,
        raw_sha256=sha(dump(raw)),
        observations=raw,
    )
    for subset in SUBSETS:
        report[subset] = block(subset, raw[subset], original[subset]["cases"])
    return report


def verify(root: Path = ROOT, *, local=False):
    path = LOCAL / "results.json" if local else root / "docs/owl-results.json"
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if not local:
        need(sha(data) == PUBLISHED, "Changed published OWLv2 report")
    archived = json.loads(data, object_pairs_hook=unique)
    check = rebuild(archived["observations"], root)
    need(dump(check) == data, "OWLv2 replay mismatch")
    return check["held"]["totals"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--collect", action="store_true", help="Build local report from saved raw observations"
    )
    group.add_argument(
        "--local", action="store_true", help="Check local report without a published digest"
    )
    args = parser.parse_args()
    if args.collect:
        raw = json.loads((LOCAL / "raw.json").read_bytes(), object_pairs_hook=unique)
        result = dump(rebuild(raw))
        keep(LOCAL / "results.json", result)
        print("Local report SHA-256", sha(result))
    print(json.dumps(verify(local=args.local or args.collect), indent=2))
