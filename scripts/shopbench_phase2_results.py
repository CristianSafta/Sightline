"""Offline paired comparisons of the saved ShopBench Astra and local readings."""

import json
import math
import re
from collections import Counter, defaultdict
from statistics import mean, median

import numpy as np

from scripts import shopbench_score as sc
from scripts.benchmark_gaze import bootstrap
from scripts.shopbench_phase2 import (
    ADAPT,
    CAP,
    DATA,
    DENSE,
    FAMILIES,
    OUT,
    ROOT,
    SOURCE,
    STILLS,
    VERSIONS,
    cases,
    identity,
    ledger,
    total,
    upcoming,
    validate,
)
from scripts.shopbench_run import _sha
from sightline.encounters.models import sample_times

SIZE = (960, 540)
RADIUS = math.hypot(*SIZE) * 0.05
LOCALS = ("page", "gazelle")
OUTCOMES = {"lift", "held", "return", "misplaced", "basket"}
FAMILY_NAMES = ("repeated", "second", "seated", "turned")
GROUPS = {s: name for pair, name in zip(FAMILIES, FAMILY_NAMES, strict=True) for s in pair}


# Locked during the pilot. The artwork uses #b01c40 and #fa7188 for Berry.
# Resolve against the whole catalogue first, even if only one item is present.
PALETTE = {
    "berry": [
        "red",
        "reddish",
        "pink",
        "pinkish",
        "magenta",
        "crimson",
        "burgundy",
        "maroon",
        "fuchsia",
    ],
    "apple": ["green", "greenish"],
    "orange": ["orangish", "orangey"],
}


def canonical(label, products):
    words = set(re.findall(r"[a-z]+", (label or "").casefold()))
    matches = [p for p, colors in PALETTE.items() if words.intersection([p, *colors])]
    if len(matches) == 1 and any(p["id"] == matches[0] for p in products):
        return matches[0]
    return None


def normalize_labels(events, products):
    if events is None:
        return None, []
    tagged = []
    changes = []
    packages = {p["id"]: p["package"] for p in products}
    for i, e in enumerate(events):
        item = canonical(e.product, products)
        original = sc.identify(e.product, products)
        tagged.append(e.model_copy(update={"product": item}))
        shapes = set(re.findall(r"\b(can|bottle)s?\b", (e.product or "").casefold()))
        mismatch = bool(item and shapes and shapes != {packages[item]})
        if e.kind in sc.KINDS and (original != item or mismatch or not item):
            changes.append(
                dict(index=i, label=e.product, original=original, item=item, package_mismatch=mismatch)
            )
    return tagged, changes


def kinds_only(truth, events):
    """Diagnostic with product identity removed from both sides. All windows stay fixed."""
    ref = dict(
        truth,
        products=[{"id": "unit", "aliases": []}],
        events=[dict(e, product="unit") for e in truth["events"]],
    )
    claims = [e.model_copy(update={"product": "unit"}) for e in events] if events is not None else None
    return sc.actions(ref, claims)


def touch_offsets(ref, events):
    """Match one touch to the same unit from approach onset to grip end.

    Prefer an in-window hit, then the nearest early timestamp. Approach
    windows do not overlap. No offset is ever applied to the benchmark.
    """
    result = []
    for i, e in enumerate(ref["events"]):
        if e["kind"] != "touch":
            continue
        reach = ref["events"][i - 1]
        if reach["kind"] != "reach" or reach["product"] != e["product"]:
            raise ValueError("Expected the matching approach before every grip.")
        offsets = [
            p.ms - e["start_ms"]
            for p in events or []
            if p.kind == "touch"
            and p.product == e["product"]
            and reach["start_ms"] <= p.ms < e["end_ms"]
        ]
        result.append(min(offsets, key=lambda v: (v < 0, abs(v)), default=None))
    return result


def nearby_actions(ref, events):
    """Sensitivity to one frame of jitter at 12 fps, keeping the final hold fixed."""

    def shift(ms, n):
        return round((round(ms * 12 / 1000) + n) * 1000 / 12)

    windows = [
        e
        if e["kind"] == "held"
        else dict(e, start_ms=max(0, shift(e["start_ms"], -1)), end_ms=shift(e["end_ms"], 1))
        for e in ref["events"]
    ]
    return sc.actions(dict(ref, events=windows), events)


def ending(scenario, ref, events, actions):
    """Extra checks for grips and repeated attempts. Never treat silence as a grasp."""
    repeated = GROUPS.get(scenario) == "repeated"
    grip = scenario in {"two_misses_grip", "return_then_grip", "seated_grip"}
    last = max(e["start_ms"] for e in ref["events"] if e["kind"] == "reach")
    item = [e["product"] for e in ref["events"] if e["kind"] == "touch"][-1]
    touch = any(
        e.kind == "touch" and e.ms >= last and sc.identify(e.product, ref["products"]) == item
        for e in events or []
    )
    contradictory = any(e.kind in ("drop", "restock") for e in events or [])
    early = any(e.kind in ("touch", "lift") and e.ms < last for e in events or [])
    attempts = actions.matched["attempt"] == actions.reported["attempt"] == 2
    success = bool(actions.outcomes) and not contradictory and (touch or not grip)
    return dict(
        confirmed=success,
        strict=success and (not repeated or (attempts and not early)),
        both_attempts=attempts,
        early_contact=early if repeated else None,
        grip_evidence=touch if grip else None,
    )


def evaluate(case, ref, reading, state, local):
    frames = {g["ms"]: g for g in ref["gaze"]}
    times = sample_times(case["duration_ms"])
    original = sc.actions(ref, reading.events)
    raw = reading.events
    original_link = sc.link(ref, reading, SIZE, RADIUS)
    tagged, changes = normalize_labels(reading.events, ref["products"])
    reading = reading.model_copy(update={"events": tagged})
    actions = sc.actions(ref, reading.events)
    nearby = nearby_actions(ref, reading.events)
    ignored = kinds_only(ref, reading.events)
    standard = sc.Result(
        case,
        state,
        sc.gaze(frames, reading, times, SIZE, RADIUS),
        None,
        actions,
        sc.link(ref, reading, SIZE, RADIUS),
        sc.sampled_windows(ref, reading),
    )
    counts = Counter()
    for g in reading.gaze:
        aim = frames[g.ms]
        if g.basis and aim["state"] != "ignore":
            counts[g.basis] += 1
            if aim["state"] == "target" and sc._distance(g, aim["x"], aim["y"], SIZE) <= RADIUS:
                counts[g.basis + "_hits"] += 1
    points = {"astra": reading, **local}
    opening = {}
    for name, pred in points.items():
        first = pred.gaze[0] if pred.gaze else None
        aim = frames[0]
        hit = bool(
            first and first.state == "target" and sc._distance(first, aim["x"], aim["y"], SIZE) <= RADIUS
        )
        linked = sc.link(ref, reading.model_copy(update={"gaze": pred.gaze}), SIZE, RADIUS)
        opening[name] = {
            "hit": hit,
            "link": linked == "hit",
            "joint": bool(linked == "hit" and actions.outcomes),
        }
    expected = [(e["kind"], e["product"]) for e in ref["events"] if e["kind"] in OUTCOMES]
    actual = [
        (e.kind, sc.identify(e.product, ref["products"]))
        for e in sorted(reading.events or [], key=lambda e: e.ms)
        if e.kind in OUTCOMES
    ]
    first = min(
        (e for e in reading.events or [] if e.kind in {"attempt", "reach"}),
        key=lambda e: e.ms,
        default=None,
    )
    control = ref["first_reach"] is None
    eligible = bool(len(ref["products"]) == 2 and ref["first_reach"])
    ending_test = ending(case["scenario"], ref, reading.events, actions) if case["pair"] else None

    # A confirmed removal must involve the same unit on both sides, in that order.
    def returns(sequence):
        return [
            (i, p)
            for i, (kind, p) in enumerate(sequence)
            if kind == "return" and p and ("lift", p) in sequence[:i]
        ]

    audit = dict(
        opening=opening,
        basis=dict(counts),
        first_basis=reading.gaze[0].basis if reading.gaze else None,
        two_product=eligible,
        same=ref["first_look"] == ref["first_reach"],
        no_reach=control,
        reach=bool(first),
        reach_hit=bool(
            first
            and ref["first_reach"]
            and sc.identify(first.product, ref["products"]) == ref["first_reach"]
        ),
        temporary=bool(returns(expected)) and all(k in {"lift", "return"} for k, _ in expected),
        found_return=any(p in {q for _, q in returns(actual)} for _, p in returns(expected)),
        expected=expected,
        actual=actual if reading.events is not None else None,
        ending=ending_test,
        one_frame_pair=ending(case["scenario"], ref, reading.events, nearby)["strict"]
        if case["pair"]
        else None,
        one_frame_matched=nearby.matched.total(),
        matched_any_product=ignored.matched.total(),
        attempts_any_product=ignored.matched["attempt"] == ignored.reported["attempt"] == 2,
        outcome_any_product=ignored.outcomes,
        original_outcome=original.outcomes,
        original_matched=original.matched.total(),
        original_unknown=len(original.unresolved),
        original_link=original_link,
        touch_offsets=touch_offsets(ref, reading.events),
        labels=changes,
        predictions=[
            dict(
                ms=e.ms,
                kind=e.kind,
                product=e.product,
                label=raw[i].product,
                matched=i not in actions.extra,
            )
            for i, e in enumerate(reading.events or [])
            if e.kind in sc.KINDS
        ],
        frames=reading.frames,
        reads=reading.video.reads if reading.video else 0,
        complete_frames=bool(reading.video and len(reading.video.full_ms) == case["frames"]),
        warning_count=len(reading.warnings),
    )
    return standard, audit


def paired_outcomes(first, second):
    observations = []
    for a, b in zip(first, second, strict=True):
        if a.case["id"] != b.case["id"]:
            raise ValueError("Unpaired comparison.")
        observations.append((a.case["shopper"], bool(a.actions.outcomes), bool(b.actions.outcomes)))
    people = np.array([p for p, _, _ in observations])
    diff = np.array([int(b) - int(a) for _, a, b in observations], dtype=int)
    return {
        "gained": int((diff > 0).sum()),
        "lost": int((diff < 0).sum()),
        "delta": sc.rate(int(diff.sum()), len(diff)),
        "ci95": bootstrap(diff, np.ones_like(diff), people) if len(set(people)) >= 2 else None,
    }


def paired_f1(first, second):
    """Bootstrap the difference of two pooled F1 scores, resampling whole shoppers."""
    if [r.case["id"] for r in first] != [r.case["id"] for r in second]:
        raise ValueError("Unpaired action comparison.")
    shared = [
        (a, b)
        for a, b in zip(first, second, strict=True)
        if a.actions.exact_path is not None and b.actions.exact_path is not None
    ]
    persons = sorted({a.case["shopper"] for a, b in shared})
    if not persons:
        return dict(cases=0, shoppers=0, delta=None, ci95=None)
    cluster = np.zeros((len(persons), 2, 2), dtype=int)
    for pair in shared:
        for k, r in enumerate(pair):
            a = r.actions
            cluster[persons.index(r.case["shopper"]), k] += [
                2 * a.matched.total(),
                a.reported.total() + a.expected.total(),
            ]

    def differences(groups):
        defined = (groups[:, :, 1] > 0).all(axis=1)
        x = groups[defined]
        rates = x[:, :, 0] / x[:, :, 1]
        return rates[:, 1] - rates[:, 0]

    observed = differences(cluster.sum(axis=0, keepdims=True))
    sampled = np.random.default_rng(2026).integers(len(persons), size=(2000, len(persons)))
    draws = differences(cluster[sampled].sum(axis=1))
    return dict(
        cases=len(shared),
        shoppers=len(persons),
        delta=round(float(observed[0]), 5) if observed.size else None,
        ci95=np.quantile(draws, (0.025, 0.975)).round(5).tolist()
        if draws.size and len(persons) > 1
        else None,
    )


def pair_summary(data, dev, ids):
    pairs = defaultdict(list)
    for cid in ids:
        if pair := dev[cid]["pair"]:
            pairs[pair].append(cid)
    result = {}
    for family in ("all", *FAMILY_NAMES):
        both = [
            group
            for group in pairs.values()
            if len(group) == 2 and (family == "all" or GROUPS[dev[group[0]]["scenario"]] == family)
        ]
        group = [data[i][1]["ending"] for pair in both for i in pair]
        result[family] = dict(
            pairs=len(both),
            outcomes=sum(all(data[i][0].actions.outcomes for i in pair) for pair in both),
            confirmed=sum(all(data[i][1]["ending"]["confirmed"] for i in pair) for pair in both),
            strict=sum(all(data[i][1]["ending"]["strict"] for i in pair) for pair in both),
            one_frame=sum(all(data[i][1]["one_frame_pair"] for i in pair) for pair in both),
            grips=sum(r["grip_evidence"] is not None for r in group),
            grips_found=sum(bool(r["grip_evidence"]) for r in group),
        )
        if family == "repeated":
            result[family].update(
                both_attempts=sum(r["both_attempts"] for r in group),
                early_contact=sum(r["early_contact"] for r in group),
                with_ending=sum(r["strict"] for r in group),
                any_product=sum(data[i][1]["attempts_any_product"] for pair in both for i in pair),
            )
    return result


def summary(mode, data, dev, ids, rows):
    group = [data[i][0] for i in ids]
    audit = [data[i][1] for i in ids]
    scores = sc.summarize(group, by_kind=True)
    basis = Counter()
    for a in audit:
        basis.update(a["basis"])
    # Identical first frames count once, taking the first lexicographic case ID.
    first = {dev[i]["pair"] or i: i for i in sorted(ids, reverse=True)}
    representatives = [data[i][1] for i in first.values()]
    openings = {"n": len(first)}
    for name in ("astra", *LOCALS):
        openings[name] = sum(a["opening"][name]["hit"] for a in representatives)
    for cue in ("eyes", "inferred"):
        subset = [a for a in representatives if a["first_basis"] == cue]
        openings[cue] = len(subset)
        openings[cue + "_hits"] = sum(a["opening"]["astra"]["hit"] for a in subset)
    groups = {}
    for key, same in (("all", None), ("match", True), ("switch", False)):
        two = [a for a in audit if a["two_product"] and (same is None or a["same"] == same)]
        groups[key] = dict(n=len(two), reach=sum(a["reach_hit"] for a in two))
        for name in ("astra", *LOCALS):
            groups[key][name] = {
                task: sum(a["opening"][name][task] for a in two) for task in ("link", "joint")
            }
    elapsed = [rows[mode, i]["elapsed_ms"] / 1000 for i in ids]
    cost = float(total({i: rows[mode, i] for i in ids}))
    acts = scores["actions"]

    def f1(matches):
        return sc.rate(2 * matches, acts["expected"] + acts["reported"])

    unique = [a for a in audit if a["temporary"]]
    controls = [a for a in audit if a["no_reach"] and a["actual"] is not None]
    short_only = [
        row.actions
        for row in group
        if row.actions.exact_path is not None
        and row.actions.expected["attempt"]
        and not row.actions.expected["touch"]
    ]
    labels = [x for a in audit for x in a["labels"]]
    offsets = [ms for a in audit for ms in a["touch_offsets"] if ms is not None]
    leads = [-ms for ms in offsets if ms < 0]
    if len(offsets) - len(leads) != acts["by_kind"]["touch"]["matched"]:
        raise ValueError("Touch timing diagnostic disagrees with the benchmark.")
    return {
        "clips": len(ids),
        "shoppers": scores["shoppers"],
        "scenarios": len({dev[i]["scenario"] for i in ids}),
        "cost": cost,
        "per_clip": round(cost / len(ids), 6),
        "median_s": round(median(elapsed), 2),
        "seconds": round(sum(elapsed), 3),
        "requests": sum(rows[mode, i]["requests"] for i in ids),
        "frames": sum(a["frames"] for a in audit),
        "total_frames": sum(dev[i]["frames"] for i in ids),
        "complete_frames": sum(a["complete_frames"] for a in audit),
        "reads": sum(a["reads"] for a in audit),
        "mean_frames": round(mean(a["frames"] for a in audit), 1),
        "partial": scores["status"].get("partial", 0),
        "with_warnings": sum(a["warning_count"] > 0 for a in audit),
        "gaze": scores["gaze"],
        "basis": {k: basis[k] for k in ("eyes", "eyes_hits", "inferred", "inferred_hits")},
        "opening": openings,
        "joint": groups,
        "actions": acts,
        "one_frame_f1": f1(sum(a["one_frame_matched"] for a in audit)),
        "touch": dict(
            same_approach=len(offsets), early=len(leads), median_lead_ms=median(leads) if leads else None
        ),
        "pairs": pair_summary(data, dev, ids),
        "labels": dict(
            original_outcomes=sum(bool(a["original_outcome"]) for a in audit),
            original_f1=f1(sum(a["original_matched"] for a in audit)),
            original_unknown=sum(a["original_unknown"] for a in audit),
            changed=sum(x["original"] != x["item"] for x in labels),
            package_errors=sum(x["package_mismatch"] for x in labels),
            package_clips=sum(any(x["package_mismatch"] for x in a["labels"]) for a in audit),
            any_product_outcomes=sum(bool(a["outcome_any_product"]) for a in audit),
            any_product_f1=f1(sum(a["matched_any_product"] for a in audit)),
        ),
        "controls": dict(
            no_reach=len(controls),
            false_reach=sum(a["reach"] for a in controls),
            attempts_only=len(short_only),
            false_touch=sum(bool(a.reported["touch"]) for a in short_only),
            attempts_exact=sum(a.exact_path for a in short_only),
            temporary=len(unique),
            found=sum(a["found_return"] for a in unique),
        ),
    }


def aggregate(dev, rows, recorded=None):
    ids = sorted({i for _, i in rows})
    selected = [dev[i] for i in ids]
    refs = {i: sc._reference(DATA, dev[i]) for i in ids}
    local = {
        k: dict(
            zip(ids, sc.predictions(DATA / "baselines" / f"{k}.json", selected, SOURCE), strict=True)
        )
        for k in LOCALS
    }
    data = defaultdict(dict)
    details = {}
    for mode in VERSIONS:
        known = [i for i in ids if (mode, i) in rows]
        predictions = (
            ((rows[mode, i]["state"], recorded[mode, i]) for i in known)
            if recorded is not None
            else sc.predictions(OUT / mode, [dev[i] for i in known], SOURCE)
        )
        for i, (state, reading) in zip(known, predictions, strict=True):
            if state not in {"complete", "partial"} or not reading:
                raise ValueError("Invalid prediction.")
            compare = {name: base[i][1] for name, base in local.items()}
            data[mode][i] = evaluate(dev[i], refs[i], reading, state, compare)
        if data[mode]:
            details[mode] = sc.report([value[0] for value in data[mode].values()])
            details[mode]["audit"] = {i: item[1] for i, item in data[mode].items()}

    def compare(modes, ids):
        if not ids:
            raise ValueError("No shared cases.")
        groups = {mode: summary(mode, data[mode], dev, ids, rows) for mode in modes}
        samples = {mode: [data[mode][i][0] for i in ids] for mode in modes}
        deltas = {}
        for mode in modes[1:]:
            first, second = samples[modes[0]], samples[mode]
            deltas[mode] = {task: sc.paired(first, second, task) for task in ("gaze", "path", "link")}
            deltas[mode]["outcome"] = paired_outcomes(first, second)
            deltas[mode]["timed_f1"] = paired_f1(first, second)
        return dict(cases=ids, methods=groups, paired=deltas)

    shared = sorted(set(data[ADAPT]) & set(data[STILLS]))
    dense = sorted(set(data[ADAPT]) & set(data[DENSE]))
    paired = [i for i in shared if dev[i]["pair"]]
    three = sorted(set(shared) & set(dense))
    comparisons = {
        "stills": compare([ADAPT, STILLS], shared),
        "pairs": compare([ADAPT, STILLS], paired),
        "dense": compare([ADAPT, DENSE], dense),
        "three": compare([ADAPT, DENSE, STILLS], three),
    }
    modes = {mode: summary(mode, data[mode], dev, list(data[mode]), rows) for mode in VERSIONS}
    review = []
    for i in sorted(ids, key=lambda i: (dev[i]["scenario"], dev[i]["shopper"])):
        observations = []
        for mode in VERSIONS:
            if i not in data[mode]:
                continue
            scores, audit = data[mode][i]
            observations.append(
                dict(
                    mode=mode,
                    outcome=scores.actions.outcomes,
                    basis=audit["first_basis"],
                    opening=audit["opening"]["astra"]["hit"],
                    events=audit["predictions"],
                    missed=scores.actions.missed,
                    package_errors=[x["label"] for x in audit["labels"] if x["package_mismatch"]],
                )
            )
        review.append(
            dict(
                id=i,
                shopper=dev[i]["shopper"],
                scenario=dev[i]["scenario"],
                first=refs[i]["first_look"],
                truth=refs[i]["events"],
                runs=observations,
            )
        )
    result = dict(
        version=1,
        manifest_sha256=SOURCE,
        split="dev",
        protocols=VERSIONS,
        aliases=PALETTE,
        shoppers=len({dev[i]["shopper"] for i in ids}),
        scenarios=len({dev[i]["scenario"] for i in ids}),
        clips=len(ids),
        readings=len(rows),
        requests=sum(r["requests"] for r in rows.values()),
        deleted=sum(bool(r.get("remote_deleted")) for r in rows.values()),
        cost=float(total(rows)),
        budget=float(CAP),
        model=next(iter(rows.values()))["model"],
        methods=modes,
        comparisons=comparisons,
        review=review,
    )
    return result, details


def export_readings(rows):
    # Only model responses, timings and input hashes. Never publish app session
    # or request identifiers from temporary reports.
    entries = []
    for (mode, cid), row in rows.items():
        reading = json.loads((OUT / mode / (cid + ".json")).read_bytes())
        entries.append(
            dict(
                mode=mode,
                id=cid,
                sha256=row["sha256"],
                elapsed_ms=row["elapsed_ms"],
                state=row["state"],
                reading=reading,
            )
        )
    return dict(manifest_sha256=SOURCE, entries=entries)


def replay(dev, archive):
    rows, readings = {}, {}
    if archive["manifest_sha256"] != SOURCE:
        raise ValueError("Mismatched recordings.")
    for item in archive["entries"]:
        key = mode, cid = item["mode"], item["id"]
        if key in rows or dev[cid]["sha256"] != item["sha256"]:
            raise ValueError("Duplicate or mismatched input.")
        r = sc._reading(json.dumps(item["reading"]).encode(), dev[cid])
        validate(r, mode, dev[cid])
        if item["state"] != ("partial" if not r.gaze or r.events is None else "complete"):
            raise ValueError("Inconsistent status.")
        rows[key] = dict(
            model=r.model,
            elapsed_ms=item["elapsed_ms"],
            requests=r.requests,
            cost_usd=r.cost_usd,
            state=item["state"],
            remote_deleted=r.video.remote_deleted if r.video else None,
        )
        readings[key] = r
    return aggregate(dev, rows, readings)


def main():
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--check", action="store_true", help="Compare to the published results without writing"
    )
    args = cli.parse_args()
    dev = cases()
    saved = ROOT / "docs/shopbench-phase2-readings.json"
    published = ROOT / "docs/shopbench-phase2.json"
    if args.check:
        payload = saved.read_bytes()
        result, details = replay(dev, json.loads(payload))
    else:
        rows = ledger(dev)
        plan = json.loads((OUT / "_plan.json").read_bytes())
        if plan != dict(identity(dev), revision=plan["revision"]) or total(rows) > CAP:
            raise ValueError("Study design or budget mismatch.")
        if any(r["revision"] != plan["revision"] for r in rows.values()):
            raise ValueError("Connection changed.")
        if upcoming(plan, rows):
            raise ValueError("This study is still running.")
        result, details = aggregate(dev, rows)
        payload = (json.dumps(export_readings(rows), separators=(",", ":")) + "\n").encode()
        if (result, details) != replay(dev, json.loads(payload)):
            raise ValueError("Export failed reproduction.")
        saved.write_bytes(payload)
    result["recordings_sha256"] = _sha(payload)
    files = {published: result}
    if not args.check:
        files[OUT / "comparison.json"] = details
    for path, data in files.items():
        text = json.dumps(data, indent=2, allow_nan=False) + "\n"
        if args.check:
            if path.read_text(encoding="utf-8") != text:
                raise ValueError(f"{path.name} failed to reproduce.")
        else:
            path.write_text(text, encoding="utf-8")
    print(result["clips"], "videos", result["readings"], "readings. Estimated USD", result["cost"])


if __name__ == "__main__":
    main()
