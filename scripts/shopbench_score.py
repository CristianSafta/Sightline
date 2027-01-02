"""Score saved Sightline readings against ShopBench and compare variants offline."""

import argparse
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from scripts.benchmark_gaze import bootstrap, rate
from scripts.shopbench_run import ROOT, SPLITS, select_cases
from sightline.encounters.models import TICKS, Event, Reading, sample_times
from sightline.media import FPS

KINDS = (
    "reach",
    "attempt",
    "touch",
    "lift",
    "inspect",
    "return",
    "held",
    "misplaced",
    "adjust",
    "basket",
)


def _words(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def identify(label: str | None, products: list[dict]) -> str | None:
    """Allow exact IDs and unambiguous whole phrases. Never use the answer or event time to break ties."""
    if not label:
        return None
    if any(label == p["id"] for p in products):
        return label
    name = _words(label)
    matches = {
        p["id"]
        for p in products
        for alias in map(_words, [p["id"], *p["aliases"]])
        if alias and (name == alias or len(alias) >= 3 and f" {alias} " in f" {name} ")
    }
    return matches.pop() if len(matches) == 1 else None


@dataclass
class Actions:
    expected: Counter
    reported: Counter
    matched: Counter
    exact_path: bool | None
    missed: list[int]
    extra: list[int]
    unresolved: list[int]
    outcomes: bool | None = None


def actions(truth: dict, events: list[Event] | None) -> Actions:
    expected = [(i, e) for i, e in enumerate(truth["events"]) if e["kind"] in KINDS]
    counts = Counter(e["kind"] for _, e in expected)
    if events is None:
        return Actions(counts, Counter(), Counter(), None, [], [], [])
    claims = [(i, e) for i, e in enumerate(events) if e.kind in KINDS]
    available = sorted(expected, key=lambda row: row[1]["end_ms"])
    matched, extra, unresolved, path = Counter(), [], [], []
    # Earliest deadline first gives a maximum one-to-one point/interval matching,
    # including repeated reaches and overlapping windows on the same product.
    for index, event in sorted(claims, key=lambda row: row[1].ms):
        product = identify(event.product, truth["products"])
        path.append((event.kind, product))
        if product is None:
            unresolved.append(index)
        for j, (_, ref) in enumerate(available):
            inside = ref["start_ms"] <= event.ms < ref["end_ms"]
            if inside and (event.kind, product) == (ref["kind"], ref["product"]):
                matched[event.kind] += 1
                available.pop(j)
                break
        else:
            extra.append(index)
    order = sorted(expected, key=lambda row: row[1]["start_ms"])
    expected_path = [(e["kind"], e["product"]) for _, e in order]
    exact = path == expected_path

    def outcomes(sequence):
        return [
            item for item in sequence if item[0] in {"lift", "return", "basket", "misplaced", "held"}
        ]

    return Actions(
        counts,
        Counter(e.kind for _, e in claims),
        matched,
        exact,
        sorted(i for i, _ in available),
        sorted(extra),
        sorted(unresolved),
        outcomes(path) == outcomes(expected_path),
    )


def _distance(sample, x: float, y: float, size: tuple) -> float:
    return math.hypot(size[0] * (sample.x - x), size[1] * (sample.y - y))


def link(truth: dict, reading: Reading | None, size: tuple, radius: float) -> str:
    """Check both endpoints. Merely getting the same/different relationship right is insufficient."""
    if not truth["first_look"] or not truth["first_reach"] or truth["gaze"][0]["state"] != "target":
        return "ineligible"
    if not reading or not reading.gaze or reading.events is None:
        return "unassessed"
    sample = reading.gaze[0]
    first = min(
        (e for e in reading.events if e.kind in ("reach", "attempt")), key=lambda e: e.ms, default=None
    )
    reached = identify(first.product, truth["products"]) if first else None
    if sample.state != "target" or not reached:
        return "unresolved"
    nearest = sorted((_distance(sample, *p["xy"], size), p["id"]) for p in truth["products"])
    if nearest[0][0] > radius or (len(nearest) > 1 and math.isclose(nearest[0][0], nearest[1][0])):
        return "unresolved"
    return "hit" if (nearest[0][1], reached) == (truth["first_look"], truth["first_reach"]) else "wrong"


def gaze(frames: dict, reading: Reading | None, times: list[int], size: tuple, radius: float) -> Counter:
    samples = {s.ms: s for s in reading.gaze} if reading else {}
    observations = (
        dict(zip(times, reading.video.gaze_ms, strict=True)) if reading and reading.video else {}
    )
    counts = Counter(assessed=int(bool(samples)), scheduled=len(times))
    for ms in times:
        ref = frames[ms]
        state = ref["state"]
        if state == "ignore":
            counts["ignored"] += 1
            continue
        counts["eligible"] += 1
        counts[state] += 1
        sample = samples.get(ms)
        if not sample:
            counts["unassessed"] += 1
            continue
        if observations.get(ms) not in (None, ms):
            counts["shifted"] += 1
        if sample.state == "unclear":
            counts["unclear"] += 1
            continue
        counts["answered"] += 1
        if state == "away":
            counts["away_hits" if sample.state == "away" else "false_maps"] += 1
        elif sample.state == "away":
            counts["false_away"] += 1
        else:
            error = _distance(sample, ref["x"], ref["y"], size)
            counts["mapped_targets"] += 1
            counts["error_sum"] += error
            counts["target_hits"] += int(error <= radius)
    counts["hits"] = counts["target_hits"] + counts["away_hits"]
    return counts


@dataclass
class Result:
    case: dict
    status: str
    gaze: Counter
    dense: Counter | None
    actions: Actions
    link: str
    observed: Counter | None = None


def sampled_windows(truth: dict, reading: Reading | None) -> Counter | None:
    """Count action windows containing an input frame, independently of the model's claims."""
    if reading is None:
        return None
    frames = reading.video.full_ms if reading.video else reading.action_frames_ms
    if not frames:
        return None
    return Counter(
        event["kind"]
        for event in truth["events"]
        if event["kind"] in KINDS and any(event["start_ms"] <= t < event["end_ms"] for t in frames)
    )


def _gaze_summary(rows: list[Counter]) -> dict:
    c = Counter()
    for row in rows:
        c.update(row)
    keys = (
        "assessed",
        "scheduled",
        "ignored",
        "eligible",
        "target",
        "away",
        "unassessed",
        "unclear",
        "answered",
        "shifted",
        "mapped_targets",
        "false_away",
        "false_maps",
        "away_hits",
        "target_hits",
        "hits",
    )
    return {k: c[k] for k in keys} | {
        "coverage": rate(c["answered"], c["eligible"]) if c["assessed"] else None,
        "hit_rate": rate(c["hits"], c["eligible"]) if c["assessed"] else None,
        "target_hit_rate": rate(c["target_hits"], c["target"]) if c["assessed"] else None,
        "away_recall": rate(c["away_hits"], c["away"]) if c["assessed"] else None,
        "mean_error_px": rate(c["error_sum"], c["mapped_targets"]),
    }


def _event_metrics(expected: int, reported: int, matched: int) -> dict:
    return {
        "expected": expected,
        "reported": reported,
        "matched": matched,
        "missed": expected - matched,
        "extra": reported - matched,
        "precision": rate(matched, reported),
        "recall": rate(matched, expected),
        "f1": rate(2 * matched, expected + reported),
    }


def summarize(rows: list[Result], *, by_kind: bool = False) -> dict:
    assessed = [r.actions for r in rows if r.actions.exact_path is not None]
    expected, reported, matched = Counter(), Counter(), Counter()
    for a in assessed:
        expected.update(a.expected)
        reported.update(a.reported)
        matched.update(a.matched)
    total = sum(r.actions.expected.total() for r in rows)
    exact = sum(a.exact_path for a in assessed)
    negative = [a for a in assessed if a.expected["lift"] == 0]
    available, windows = Counter(), Counter()
    known = [row for row in rows if row.observed is not None]
    for row in known:
        available.update(row.observed)
        windows.update(row.actions.expected)
    metrics = _event_metrics(expected.total(), reported.total(), matched.total()) | {
        "assessed": len(assessed),
        "expected_all": total,
        "recall_all": rate(matched.total(), total) if assessed else None,
        "unresolved_products": sum(len(a.unresolved) for a in assessed),
        "exact_paths": exact,
        "exact_path_rate": rate(exact, len(assessed)),
        "exact_path_rate_all": rate(exact, len(rows)) if assessed else None,
        "exact_timed_paths": sum(a.exact_path and not a.missed and not a.extra for a in assessed),
        "exact_outcomes": sum(a.outcomes for a in assessed),
        "exact_outcome_rate": rate(sum(a.outcomes for a in assessed), len(assessed)),
        "no_lift_cases": len(negative),
        "false_lift_cases": sum(bool(a.reported["lift"]) for a in negative),
        "input_coverage": {
            "clips_with_frame_log": len(known),
            "windows": windows.total(),
            "sampled": available.total(),
            "fraction": rate(available.total(), windows.total()),
        },
    }
    if by_kind:
        metrics["by_kind"] = {k: _event_metrics(expected[k], reported[k], matched[k]) for k in KINDS}
        metrics["input_coverage"]["by_kind"] = {
            k: {"sampled": available[k], "windows": windows[k]} for k in KINDS
        }
    dense = [r.dense for r in rows if r.dense is not None]
    links = Counter(r.link for r in rows)
    eligible = len(rows) - links["ineligible"]
    both = eligible - links["unassessed"]
    answered = links["hit"] + links["wrong"]
    return {
        "cases": len(rows),
        "shoppers": len({r.case["shopper"] for r in rows}),
        "status": dict(Counter(r.status for r in rows)),
        "gaze": _gaze_summary([r.gaze for r in rows]),
        "dense_gaze": _gaze_summary(dense) if dense else None,
        "actions": metrics,
        "link": {
            "eligible": eligible,
            "assessed": both,
            "answered": answered,
            "hits": links["hit"],
            "coverage": rate(answered, eligible) if both else None,
            "hit_rate": rate(links["hit"], eligible) if both else None,
        },
    }


def report(rows: list[Result]) -> dict:
    scenarios, tags = defaultdict(list), defaultdict(list)
    counterfactuals = defaultdict(list)
    details = {}
    for row in rows:
        scenarios[row.case["scenario"]].append(row)
        for tag in set(row.case["tags"]):
            tags[tag].append(row)
        a = row.actions
        if pair := row.case.get("pair"):
            counterfactuals[pair].append(a.outcomes)
        details[row.case["id"]] = {
            "status": row.status,
            "gaze_assessed": bool(row.gaze["assessed"]),
            "gaze_hits": row.gaze["hits"],
            "gaze_eligible": row.gaze["eligible"],
            "link": row.link,
            "exact_path": a.exact_path,
            "exact_outcome": a.outcomes,
            "windows_sampled": row.observed.total() if row.observed is not None else None,
            "missed_reference_indices": a.missed,
            "extra_prediction_indices": a.extra,
            "unresolved_prediction_indices": a.unresolved,
        }
    grouped = [values for values in counterfactuals.values() if len(values) == 2]
    assessed = [values for values in grouped if None not in values]
    hits = sum(all(values) for values in assessed)
    return {
        "overall": summarize(rows, by_kind=True),
        "matched_endings": {
            "pairs": len(grouped),
            "single_members": len(counterfactuals) - len(grouped),
            "both_assessed": len(assessed),
            "both_correct": hits,
            "hit_rate": rate(hits, len(grouped)) if assessed else None,
        },
        "scenarios": {key: summarize(group) for key, group in scenarios.items()},
        "tags": {key: summarize(tags[key]) for key in sorted(tags)},
        "cases": details,
    }


def paired(baseline: list[Result], candidate: list[Result], task: str) -> dict:
    """Keep all eligible ticks within each jointly assessed clip, including unclear replies."""
    observations = []
    for a, b in zip(baseline, candidate, strict=True):
        if a.case["id"] != b.case["id"]:
            raise ValueError("Cannot compare different case lists.")
        if task == "gaze" and a.gaze["assessed"] and b.gaze["assessed"] and a.gaze["eligible"]:
            observations.append((a.case["shopper"], a.gaze["hits"], b.gaze["hits"], a.gaze["eligible"]))
        if task == "path" and a.actions.exact_path is not None and b.actions.exact_path is not None:
            observations.append(
                (a.case["shopper"], int(a.actions.exact_path), int(b.actions.exact_path), 1)
            )
        if task == "link" and not {a.link, b.link}.intersection({"ineligible", "unassessed"}):
            observations.append((a.case["shopper"], int(a.link == "hit"), int(b.link == "hit"), 1))
    people = np.array([r[0] for r in observations])
    n = len(set(people))
    first, second, eligible = (np.array([r[i] for r in observations], int) for i in (1, 2, 3))
    diff = second - first
    return {
        "cases": len(observations),
        "shoppers": n,
        "eligible": int(eligible.sum()),
        "baseline_hits": int(first.sum()),
        "candidate_hits": int(second.sum()),
        "delta": rate(int(diff.sum()), int(eligible.sum())),
        "ci95": bootstrap(diff, eligible, people) if n >= 2 else None,
    }


def _reference(root: Path, case: dict) -> dict:
    key = case["id"]
    path = root / "truth" / f"{key}.json"
    if case["truth"] != f"truth/{path.name}" or path.resolve() != path:
        raise ValueError(f"Expected a local reference file for {key}.")
    blob = path.read_bytes()
    if hashlib.sha256(blob).hexdigest() != case["truth_sha256"]:
        raise ValueError(f"Changed truth file for {key}.")
    truth = json.loads(blob)
    truth.pop("tracks", None)  # The renderer audit checks 3D poses separately.
    times = sample_times(case["duration_ms"], every_frame=True)
    if truth["id"] != key or case["frames"] != len(times) or [g["ms"] for g in truth["gaze"]] != times:
        raise ValueError(f"Reference clock or case mismatch for {key}.")
    for g in truth["gaze"]:
        if g["state"] not in {"target", "away", "ignore"} or (
            g["state"] == "target" and not (0 <= g["x"] <= 1 and 0 <= g["y"] <= 1)
        ):
            raise ValueError(f"Invalid reference gaze for {key}.")
    products = {p["id"] for p in truth["products"]}
    for e in truth["events"]:
        if e["kind"] in KINDS and (
            e["product"] not in products
            or not 0 <= e["start_ms"] < e["end_ms"] <= case["duration_ms"]
            or (e["kind"] == "held" and e["start_ms"] != times[-1])
        ):
            raise ValueError(f"Invalid event window for {key}.")
    return truth


def _reading(blob: bytes, case: dict) -> Reading:
    try:
        r = Reading.model_validate_json(blob)
        dense = len(r.gaze) > TICKS
        return r.checked(case["duration_ms"], "local" if dense else "astra", every_frame=dense)
    except ValueError:
        raise ValueError(f"Invalid Reading or timing for {case['id']}.") from None


def _prediction(run: Path, case: dict, managed: bool) -> tuple[str, Reading | None]:
    key = case["id"]
    path = run / f"{key}.json"
    log = run / "_status" / path.name
    receipt = json.loads(log.read_bytes()) if managed and log.exists() else {}
    state = receipt.get("state", "missing")
    if receipt and (receipt["id"] != key or receipt["sha256"] != case["sha256"]):
        raise ValueError(f"Incorrect receipt for {key}.")
    if not path.exists() and state in {"missing", "started", "failed"}:
        return state, None
    blob = path.read_bytes()
    if managed and (
        state not in {"complete", "partial"}
        or receipt.get("prediction_sha256") != hashlib.sha256(blob).hexdigest()
    ):
        raise ValueError(f"Missing receipt or changed prediction for {key}.")
    return state if managed else "provided", _reading(blob, case)


def predictions(run: Path, cases: list[dict], digest: str):
    """Load one immutable baseline file or a directory of individual Reading records."""
    if run.is_file():
        frozen = json.loads(run.read_bytes())
        if frozen["manifest_sha256"] != digest:
            raise ValueError(f"{run.name} was prepared for a different manifest.")
        for case in cases:
            entry = frozen["cases"].get(case["id"])
            if entry is None:
                yield "missing", None
            else:
                if entry["sha256"] != case["sha256"]:
                    raise ValueError(f"Recording input mismatch for {case['id']}.")
                yield "recorded", _reading(json.dumps(entry["reading"]).encode(), case)
        return
    if not run.is_dir():
        raise ValueError(f"Missing prediction directory for {run.name}.")
    meta = run / "_run.json"
    managed = meta.exists()
    if managed and json.loads(meta.read_bytes())["manifest_sha256"] != digest:
        raise ValueError(f"{run.name} was prepared for a different manifest.")
    for case in cases:
        yield _prediction(run, case, managed)


def score(
    variants: dict[str, Path],
    *,
    root: Path = ROOT / "demo" / "shopbench",
    split="dev",
    case_ids=None,
    limit=None,
    radius=0.05,
) -> dict:
    root = root.resolve()
    raw = (root / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    digest = hashlib.sha256(raw).hexdigest()
    if manifest["version"] != 1 or manifest["fps"] != FPS or not 0 < radius <= 1:
        raise ValueError("Expected ShopBench v1, the app playback clock and a radius in (0,1].")
    cases = select_cases(manifest["cases"], split, case_ids, limit)
    size = manifest["width"], manifest["height"]
    pixels = math.hypot(*size) * radius
    truth = [_reference(root, c) for c in cases]
    methods, comparisons = {}, {}
    baseline = next(iter(variants))
    for name, run in variants.items():
        rows = []
        for c, ref, (status, reading) in zip(cases, truth, predictions(run, cases, digest), strict=True):
            frames = {g["ms"]: g for g in ref["gaze"]}
            standard = gaze(frames, reading, sample_times(c["duration_ms"]), size, pixels)
            dense = (
                gaze(frames, reading, list(frames), size, pixels)
                if reading and len(reading.gaze) > TICKS
                else None
            )
            rows.append(
                Result(
                    c,
                    status,
                    standard,
                    dense,
                    actions(ref, reading.events if reading else None),
                    link(ref, reading, size, pixels),
                    sampled_windows(ref, reading),
                )
            )
        methods[name] = report(rows)
        if name == baseline:
            first = rows
        else:
            comparisons[name] = {task: paired(first, rows, task) for task in ("gaze", "path", "link")}
    return {
        "version": 1,
        "manifest_sha256": digest,
        "split": split,
        "cases": len(cases),
        "radius_diagonal": radius,
        "radius_px": round(pixels, 5),
        "methods": methods,
        "baseline": baseline,
        "paired": comparisons,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variants", nargs="+", metavar="NAME=PATH", help="First variant is the baseline")
    parser.add_argument("--root", type=Path, default=ROOT / "demo" / "shopbench")
    parser.add_argument("--split", choices=SPLITS, default="dev")
    parser.add_argument("--case", dest="case_ids", action="append")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--radius", type=float, default=0.05, help="Fraction of the image diagonal")
    parser.add_argument("--output", type=Path, help="Save the detailed JSON report, including slices")
    args = parser.parse_args(argv)
    variants = {}
    for value in args.variants:
        key, _, path = value.partition("=")
        if not key or not path or key in variants:
            parser.error("Use unique NAME=PATH arguments.")
        variants[key] = Path(path)
    try:
        result = score(
            variants,
            root=args.root,
            split=args.split,
            case_ids=args.case_ids,
            limit=args.limit,
            radius=args.radius,
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    result["methods"] = {
        k: v["overall"] | {"matched_endings": v["matched_endings"]} for k, v in result["methods"].items()
    }
    for summary in result["methods"].values():
        del summary["actions"]["by_kind"]
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
