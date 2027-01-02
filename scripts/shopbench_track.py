"""Check product tracking and five-view evidence on the fixed ShopBench development split."""

import argparse
import hashlib
import json
import math
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

import av

from scripts.shopbench_run import ROOT, select_cases

DATA = ROOT / "demo/shopbench"
REPORT = ROOT / "docs/shopbench-track.json"
WORK = ROOT / ".local/shopbench/track"
BRIDGE = Path(__file__).with_suffix(".mjs")
TRACKER = ROOT / "ui/productTrack.ts"
WIDTH, HEIGHT = 320, 180
MOVE, HOME = 16, 4  # Displacement on the 320 × 180 analysis frame.


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_dev():
    raw = (DATA / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    cases = select_cases(manifest["cases"], "dev")
    if (manifest["version"], manifest["fps"], manifest["width"], manifest["height"], len(cases)) != (
        1,
        12,
        960,
        540,
        144,
    ):
        raise ValueError("Expected ShopBench v1 development split.")
    return digest(raw), cases


def labels(case):
    raw = (DATA / "truth" / f"{case['id']}.json").read_bytes()
    if digest(raw) != case["truth_sha256"]:
        raise ValueError("Wrong reference digest.")
    truth = json.loads(raw)
    if truth["id"] != case["id"] or len(truth["tracks"]) != case["frames"]:
        raise ValueError("Wrong case or frame count.")
    return truth


def predict(case):
    # The opening centers replace the operator's first-frame clicks. The JS worker
    # receives only these coordinates, never a product ID, motion label or later pose.
    seeds = [p["xy"] for p in labels(case)["products"]]
    video = DATA / "videos" / f"{case['id']}.mp4"
    with video.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != case["sha256"]:
            raise ValueError("Wrong video digest.")
        src.seek(0)
        with av.open(src) as movie:
            movie.streams.video[0].codec_context.thread_count = 1
            frames = []
            for i, frame in enumerate(movie.decode(video=0)):
                if frame.pts * frame.time_base != Fraction(i, 12) or (frame.width, frame.height) != (
                    960,
                    540,
                ):
                    raise ValueError("Changed video clock or dimensions.")
                small = frame.reformat(width=WIDTH, height=HEIGHT, format="rgb24")
                frames.append(small.to_ndarray().tobytes())
    if len(frames) != case["frames"]:
        raise ValueError("Incomplete video.")
    result = subprocess.run(
        ["node", str(BRIDGE), json.dumps(seeds)],
        input=b"".join(frames),
        stdout=subprocess.PIPE,
        check=True,
    )
    return json.loads(result.stdout)


def identity(manifest):
    return dict(
        manifest_sha256=manifest,
        tracker_sha256=digest(TRACKER.read_bytes()),
        bridge_sha256=digest(BRIDGE.read_bytes()),
        pyav=av.__version__,
    )


def run(work=WORK, jobs=3):
    manifest, cases = load_dev()
    work.mkdir(exist_ok=True, parents=True)
    stamp = identity(manifest)
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for i, (case, result) in enumerate(zip(cases, pool.map(predict, cases), strict=True), 1):
            path = work / f"{case['id']}.json"
            path.write_text(
                json.dumps(dict(stamp=stamp, id=case["id"], result=result)), encoding="utf-8"
            )
            print(i, "/", len(cases), case["id"], flush=True)


def even5(frames):
    # Match trackVideo.spaced including JavaScript's positive half rounding.
    return [((frames - 1) * i + 2) // 4 for i in range(5)]


def distance(a, b):
    return math.dist(a, b) if isinstance(a, list) and isinstance(b, list) else None


def decide(result):
    """Heuristic separate from the UI selector. Gaps never establish a stationary visit."""
    tracks = result["tracks"]
    points = tracks[result["winner"]]["points"]
    end = distance(points[0], points[-1])
    if end is not None and end <= HOME:
        peak = max(range(len(points)), key=lambda i: distance(points[0], points[i]) or 0)
        if distance(points[0], points[peak]) >= MOVE:
            return "return", peak
    for t in tracks:
        for p in t["points"]:
            shift = distance(t["points"][0], p)
            if shift is None or shift > HOME:
                return "unknown", None
    return "stayed", None


def clear(unit):
    # Compare centers to avoid accepting a tangent after subtracting the radius.
    return unit["pixels"] >= 80 and unit["xyz"][1] > 0.0305 + 0.037


def excursions(truth):
    """Associate each return with its own departure, never a later lift of the same unit."""
    active, visits = {}, []
    for event in truth["events"]:
        key = event["product"]
        if event["kind"] == "lift":
            active[key] = event["start_ms"]
        if event["kind"] == "return":
            start = active.pop(key)
            frames = {
                i
                for i, t in enumerate(truth["tracks"])
                if start <= t["ms"] < event["start_ms"] and clear(t["units"][key])
            }
            visits.append((key, frames))
    return visits


def point_error(point, unit):
    if not isinstance(point, list):
        return None
    x, y = unit["xy"]
    return math.hypot(3 * point[0] - 960 * x, 3 * point[1] - 540 * y)


def localization(truth, result):
    # Opening centers were supplied. Score only subsequent frames with a visible unit.
    counts = Counter(visible=0, observed=0, within_12px=0)
    for product, track in zip(truth["products"], result["tracks"], strict=True):
        for i, (frame, point) in enumerate(zip(truth["tracks"], track["points"], strict=True)):
            unit = frame["units"][product["id"]]
            if not i or unit["pixels"] < 80:
                continue
            error = point_error(point, unit)
            counts["visible"] += 1
            counts["observed"] += error is not None
            counts["within_12px"] += error is not None and error <= 12
            if clear(unit):
                counts["clear_visible"] += 1
                counts["clear_observed"] += error is not None
                counts["clear_within_12px"] += error is not None and error <= 12
    return counts


def gap_frame(points):
    """Explain the selector's gap choice after the app has already selected five frames."""
    run = longest = 0
    middle = None
    for i, point in enumerate(points[1:-1], 1):
        run = run + 1 if isinstance(point, str) else 0
        if run > longest:
            longest = run
            middle = i - run // 2
    return middle


def score_visit(truth, result):
    winner = result["winner"]
    target = truth["products"][winner]["id"]
    frames = len(truth["tracks"])
    selected = result["tracks"][winner]["selected"]
    if (
        len(set(selected)) != 5
        or selected != sorted(selected)
        or selected[0] != 0
        or selected[-1] != frames - 1
    ):
        raise ValueError("Invalid five-view selection.")
    outcome, peak = decide(result)
    returned = excursions(truth)
    gap = gap_frame(result["tracks"][winner]["points"])
    if gap is not None and gap not in selected:
        raise ValueError("Tracker and diagnostic gap disagree.")
    if not any(e["kind"] == "lift" for e in truth["events"]):
        group = "controls"
    elif all(p["initial"] == p["final"] for p in truth["products"]):
        group = "restored"
    else:
        group = "changed"
    return dict(
        group=group,
        unit=target,
        rule=outcome,
        peak=peak,
        supported=any(target == key and peak in window for key, window in returned),
        gap=gap,
        gap_hit=any(target == key and gap in window for key, window in returned),
        selected5=selected,
        returns=len(returned),
        selected_hits=sum(bool(window.intersection(selected)) for _, window in returned),
        even_hits=sum(bool(window.intersection(even5(frames))) for _, window in returned),
    )


def summarize(rows, cases, points):
    groups = Counter(r["group"] for r in rows)
    restored = [r for r in rows if r["group"] == "restored"]
    controls = [r for r in rows if r["group"] == "controls"]

    def evidence(key):
        return dict(
            restored_hits=sum(r[key] > 0 for r in restored),
            event_hits=sum(r[key] for r in rows),
            all_restored_events=sum(r[key] == r["returns"] for r in restored),
        )

    return dict(
        visits=len(rows),
        frames=sum(c["frames"] for c in cases),
        units=sum(c["units"] for c in cases),
        **groups,
        return_events=sum(r["returns"] for r in rows),
        selected5=evidence("selected_hits"),
        even5=evidence("even_hits"),
        selected_only=sum(r["selected_hits"] > 0 and not r["even_hits"] for r in restored),
        even_only=sum(r["even_hits"] > 0 and not r["selected_hits"] for r in restored),
        gap_hits=sum(r["gap_hit"] for r in restored),
        gap_hits_selected_only=sum(r["gap_hit"] and not r["even_hits"] for r in restored),
        rule=dict(
            restored_calls=sum(r["rule"] == "return" for r in restored),
            restored_supported=sum(r["supported"] for r in restored),
            restored_stays=sum(r["rule"] == "stayed" for r in restored),
            false_alarms=sum(r["rule"] == "return" for r in controls),
            control_stays=sum(r["rule"] == "stayed" for r in controls),
            assessed=sum(r["rule"] != "unknown" for r in restored + controls),
        ),
        points=dict(points),
    )


def score(work=WORK):
    manifest, cases = load_dev()
    stamp = identity(manifest)
    points = Counter()
    visits = {}
    for case in cases:
        key = case["id"]
        payload = json.loads((work / f"{key}.json").read_bytes())
        if payload["id"] != key or payload["stamp"] != stamp:
            raise ValueError("Different cached tracker, source or visit. Run without --cached.")
        truth = labels(case)
        result = payload["result"]
        case["units"] = len(truth["products"])
        points.update(localization(truth, result))
        visits[key] = score_visit(truth, result)
    summary = summarize(list(visits.values()), cases, points)
    return dict(
        split="dev",
        **stamp,
        settings=dict(analysis=[WIDTH, HEIGHT], patch=[10, 12], motion_px=MOVE, home_px=HOME),
        summary=summary,
        cases=visits,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cached", action="store_true", help="Reuse previously generated tracks")
    cli.add_argument("--write", action="store_true", help="Update the published development summary")
    cli.add_argument("--jobs", default=3, type=int)
    args = cli.parse_args()
    if not args.cached:
        run(jobs=args.jobs)
    report = score()
    print(json.dumps(report["summary"], indent=2))
    if args.write:
        REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    elif report != json.loads(REPORT.read_bytes()):
        raise SystemExit("Tracker results differ from the publication.")


if __name__ == "__main__":
    main()
