"""Check whether the two local gaze readings can distinguish aim from a hand destination."""

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

from scripts.shopbench_run import select_cases
from scripts.shopbench_score import predictions
from sightline.encounters.models import Sample, sample_times
from tools.scene.shopbench.director import DATA, FPS, SIZE, Visit
from tools.scene.shopbench.inspection import RULE, events

MODELS = {"gazelle": "Gaze-LLE", "page": "PaGE"}
RADIUS = math.hypot(*SIZE) * 0.05
FIELDS = (
    "hits",
    "away",
    "unclear",
    "wrong_product",
    "other_miss",
    "missing",
    "mapped",
    "compared",
    "closer_look",
    "closer_other",
    "ties",
)


def distance(a, b):
    return math.hypot(SIZE[0] * (a[0] - b[0]), SIZE[1] * (a[1] - b[1]))


def classify(sample: Sample | None, aim, units) -> Counter:
    """Score the moving aim point. Separately ask which of two centers is nearer."""
    if sample is None:
        return Counter(missing=1)
    if sample.state != "target":
        return Counter({sample.state: 1})
    point = sample.x, sample.y
    hit = distance(point, (aim["x"], aim["y"])) <= RADIUS
    counts = Counter(mapped=1)
    wrong = False
    if len(units) == 2:
        looked = distance(point, units[aim["product"]]["xy"])
        other = distance(point, next(v["xy"] for k, v in units.items() if k != aim["product"]))
        counts.update(compared=1, look_px=looked, other_px=other)
        if math.isclose(looked, other):
            counts["ties"] += 1
        elif looked < other:
            counts["closer_look"] += 1
        else:
            counts["closer_other"] += 1
            wrong = other <= RADIUS
    counts["hits" if hit else "wrong_product" if wrong else "other_miss"] += 1
    return counts


class Group:
    def __init__(self):
        self.frames = set()
        self.visits = set()
        self.samples = self.proxy = self.proxy_hits = 0
        self.models = {name: Counter() for name in MODELS}

    def add(self, case, i, aim, track, hand, answers):
        self.visits.add(case["id"])
        # The two endings have an identical prefix. Count each such exposure once here.
        key = case["pair"] if i < (case["shared_frames"] or 0) else case["id"]
        self.frames.add((key, i))
        self.samples += 1
        if hand:
            self.proxy += 1
            self.proxy_hits += distance(track["units"][hand]["xy"], (aim["x"], aim["y"])) <= RADIUS
        for name, samples in answers.items():
            self.models[name].update(classify(samples.get(aim["ms"]), aim, track["units"]))

    def summary(self):
        def totals(counts):
            result = {key: counts[key] for key in FIELDS}
            for k in ("look_px", "other_px"):
                result[f"mean_{k}"] = (
                    round(counts[k] / counts["compared"], 2) if counts["compared"] else None
                )
            return result

        return {
            "samples": self.samples,
            "visits": len(self.visits),
            "distinct_frames": len(self.frames),
            "hand_proxy": {"eligible": self.proxy, "hits": self.proxy_hits},
            **{name: totals(counts) for name, counts in self.models.items()},
        }


def conflict_summary(positions):
    """Use all target frames separately from the 12-point model clock."""
    grips = [p for p in positions if p["phase"] == "grip"]
    conflicts = [p for p in positions if p["different"] and p["phase"] != "grip"]
    return {
        "grip_targets": len(grips),
        "grip_conflicts": sum(p["different"] for p in grips),
        "approach_targets": len(positions) - len(grips),
        "approach_conflicts": len(conflicts),
        "short_conflicts": sum(p["phase"] == "attempt" for p in conflicts),
        "conflict_visits": len({p["id"] for p in conflicts}),
        "after_onset": sum(p["offset"] > 0 for p in conflicts),
        "last_offset_frames": max((p["offset"] for p in conflicts), default=None),
        "max_wrist_displacement_mm": max((p["displacement_mm"] for p in conflicts), default=None),
        "min_wrist_to_origin_mm": min((p["distance_mm"] for p in conflicts), default=None),
    }


def reference(root, case, *, split="dev"):
    visit = Visit(int(case["shopper"][1:]) - 1, case["scenario"])
    if visit.split != split or visit.id != case["id"]:
        raise ValueError(f"Unexpected {split} case.")
    raw = (root / "truth" / f"{visit.id}.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != case["truth_sha256"]:
        raise ValueError(f"Changed reference for {visit.id}.")
    truth = json.loads(raw)
    expected = events(visit, truth["tracks"]) if truth.get("inspection_rule") == RULE else visit.events
    times = sample_times(case["duration_ms"], every_frame=True)
    if (
        truth["id"] != visit.id
        or truth["events"] != expected
        or truth["first_look"] != truth["gaze"][0]["product"]
        or visit.frames != len(times)
        or any([g["ms"] for g in truth[k]] != times for k in ("gaze", "tracks"))
    ):
        raise ValueError(f"Reference and motion script disagree for {visit.id}.")
    return truth, visit


def study(runs_root: Path | None = None, *, root=DATA, dense=False, case_ids=None, split="dev") -> dict:
    if split not in ("dev", "test") or (split == "test" and runs_root is None):
        raise ValueError("Use dev or supply explicit predictions for test.")
    if dense and runs_root is None:
        raise ValueError("Every-frame predictions require the dense run directories.")
    raw = (root / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    if (manifest["version"], manifest["fps"], manifest["width"], manifest["height"]) != (1, FPS, *SIZE):
        raise ValueError("Expected ShopBench v1 videos on the 12 Hz clock.")
    if case_ids is not None and not case_ids:
        raise ValueError("Expected a nonempty development case list.")
    cases = select_cases(manifest["cases"], split=split, case_ids=case_ids)
    expected_count = 144 if split == "dev" else 432
    if case_ids is None and len(cases) != expected_count:
        raise ValueError(f"Expected all {expected_count} {split} visits.")
    digest = hashlib.sha256(raw).hexdigest()
    runs = {}
    for name in MODELS:
        variant = name + ("-dense" if dense else "")
        path = runs_root / variant if runs_root else root / "baselines" / f"{name}.json"
        if runs_root and json.loads((path / "_run.json").read_bytes())["variant"] != variant:
            raise ValueError(f"Expected the {variant} run directory.")
        runs[name] = predictions(path, cases, digest)
    openings = {k: Group() for k in ("matched", "crossed", "no_reach", "single")}
    phases = {k: Group() for k in ("opening", "approach", "attempt", "grip", "other", "conflict")}
    if dense:
        phases["before_motion"] = Group()
        phases["moving_conflict"] = Group()
        before_hits = {name: set() for name in MODELS}
    active = []
    skipped = Counter()
    for case in cases:
        truth, visit = reference(root, case, split=split)
        answers = {}
        ticks = set(sample_times(case["duration_ms"], every_frame=dense))
        for name, run in runs.items():
            _, reading = next(run)
            if reading and (
                reading.model != MODELS[name]
                or {s.ms for s in reading.gaze} != ticks
                or reading.events is not None
            ):
                raise ValueError(f"Expected a {len(ticks)}-sample {MODELS[name]} reading.")
            answers[name] = {s.ms: s for s in reading.gaze} if reading else {}
        first = truth["first_reach"]
        group = "matched" if first == truth["first_look"] else "crossed"
        if not first:
            group = "no_reach"
        elif len(truth["products"]) == 1:
            group = "single"
        # Reconstruct the entire incoming arc of a stopped-short attempt. Its public
        # evidence window instead starts halfway through and includes the near pause.
        incoming = {f: a for a in visit.actions for f in range(a.start, a.close)}
        for i, (aim, track) in enumerate(zip(truth["gaze"], truth["tracks"], strict=True)):
            sampled = aim["ms"] in ticks
            if aim["state"] != "target":
                if sampled:
                    skipped[aim["state"]] += 1
                continue
            action = incoming.get(i)
            hand = track["grip"]
            phase = "grip" if hand else "other"
            if action:
                phase = "attempt" if action.kind == "short" else "approach"
                hand = visit.key(action.row)
            if hand:
                position = dict(
                    id=case["id"],
                    ms=aim["ms"],
                    phase=phase,
                    sampled=sampled,
                    different=hand != aim["product"],
                )
                if action and position["different"]:
                    start = truth["tracks"][action.start]["wrist"]
                    origin = track["units"][hand]["xyz"]
                    position.update(
                        offset=i - action.start,
                        displacement_mm=round(math.dist(track["wrist"], start) * 1000, 2),
                        distance_mm=round(math.dist(track["wrist"], origin) * 1000, 2),
                    )
                active.append(position)
            if not sampled:
                continue
            if i == 0:
                openings[group].add(case, i, aim, track, first, answers)
                phase = "opening"
                hand = first
            elif hand and hand != aim["product"]:
                phases["conflict"].add(case, i, aim, track, hand, answers)
                if dense and action and i > action.start:
                    phases["moving_conflict"].add(case, i, aim, track, hand, answers)
            if (
                dense
                and visit.actions
                and i < visit.actions[0].start
                and aim["product"] == truth["first_look"]
            ):
                phases["before_motion"].add(case, i, aim, track, first, answers)
                for name, estimates in answers.items():
                    if classify(estimates.get(aim["ms"]), aim, track["units"])["hits"]:
                        before_hits[name].add(case["id"])
            phases[phase].add(case, i, aim, track, hand, answers)

    sampled = [p for p in active if p["sampled"]]
    return {
        "version": 1,
        "manifest_sha256": digest,
        "split": split,
        "visits": len(cases),
        "shoppers": len({c["shopper"] for c in cases}),
        "radius_px": round(RADIUS, 5),
        "excluded": dict(skipped),
        "openings": {k: v.summary() for k, v in openings.items()},
        "phases": {k: v.summary() for k, v in phases.items()},
        **({"any_before_motion": {k: len(v) for k, v in before_hits.items()}} if dense else {}),
        "conflicts": {
            "full": conflict_summary(active),
            "sampled": conflict_summary(sampled),
            "examples": [p for p in sampled if p["different"]],
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runs-root", type=Path, help="Use gazelle/ and page/ runs instead of saved readings."
    )
    parser.add_argument("--output", type=Path, help="Write a compact JSON report to this file.")
    args = parser.parse_args()
    report = json.dumps(study(args.runs_root), indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report, encoding="utf-8", newline="\n")
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
