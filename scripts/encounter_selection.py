"""Frozen paired comparison of selected and evenly spaced evidence on longer MERL clips."""

from __future__ import annotations

import argparse
import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

import av

from scripts.encounter_labels import (
    BASE,
    PARTICIPANTS,
    ROOT,
    answer,
    check_inputs,
    path_hash,
    save_or_match,
)
from scripts.encounter_labels import select as prior_clips
from scripts.encounter_review import execute, packet, receipt, save
from sightline.contracts import AnalysisError
from sightline.encounters import cloud
from sightline.encounters.cloud_frames import DETAIL_EDGE, pictures
from sightline.encounters.models import sample_times
from tools.merl.prepare import open_data, require, sha

HOME = ROOT / ".local" / "report-check" / "selection"
PROTOCOL = ROOT / "docs" / "encounter-selection.md"
FRAMES = 540
SAMPLES = 216
TIMES = sample_times(18000)
ARMS = ("chosen", "even")
Interval = tuple[int, int]


def rank(tag: str):
    return sha(f"selection1/{tag}".encode("ascii"))


def windows(n: int, previous: int, reaches: list[Interval]):
    for start in range(1831, n - FRAMES + 2, 15):
        end = start + FRAMES - 1
        if not (end + 30 < previous or previous + 119 + 30 < start):
            continue
        if any(a - 6 <= edge <= b + 6 for a, b in reaches for edge in (start, end)):
            continue
        yield start, [[a, b] for a, b in reaches if start < a and b < end]


def select():
    earlier = {x["person"]: x for x in prior_clips()}
    eligible = []
    for p, groups in open_data(BASE, PARTICIPANTS):
        path = BASE / f"{p}_1_crop.mp4"
        with av.open(str(path)) as video:
            n = video.streams.video[0].frames
        reaches = [(int(a), int(b)) for a, b in groups[0]]
        require(all(1 <= a <= b <= n for a, b in reaches), "Annotation clock out of range")
        prior = earlier[p]
        candidates = list(windows(n, prior["start"], reaches))
        if candidates:
            start, truth = min(candidates, key=lambda r: rank(f"start/{p}/{r[0]}"))
            eligible.append(
                {
                    "person": p,
                    "start": start,
                    "intervals": truth,
                    "source_sha256": prior["source_sha256"],
                }
            )
    require(len(eligible) >= 8, "Fewer than eight eligible recordings")
    return sorted(eligible, key=lambda r: rank(f"person/{r['person']}"))[:8]


def trim(source: Path, start: int, output: Path):
    hashes = []
    with av.open(str(source)) as video, av.open(str(output), mode="w") as dest:
        old = video.streams.video[0]
        old.codec_context.thread_count = 2
        new = dest.add_stream("libx264", rate=30)
        ctx = new.codec_context
        ctx.width, ctx.height, ctx.pix_fmt = 920, 680, "yuv420p"
        ctx.thread_count = 1
        ctx.options = {"crf": "0", "preset": "ultrafast"}
        video.seek(int(Fraction(start - 1, 30) / old.time_base), stream=old)
        for frame in video.decode(old):
            position = frame.pts * frame.time_base * 30 + 1
            if position < start:
                continue
            require(position == start + len(hashes), "Source clock mismatch")
            hashes.append(sha(frame.to_ndarray().tobytes()))
            frame.time_base = Fraction(1, 30)
            frame.pts = len(hashes) - 1
            dest.mux(new.encode(frame))
            if len(hashes) == FRAMES:
                break
        dest.mux(new.encode())
    require(len(hashes) == FRAMES, "Incomplete segment")
    with av.open(str(output)) as test:
        test.streams.video[0].codec_context.thread_count = 2
        actual = [
            (f.pts * f.time_base * 30, sha(f.to_ndarray().tobytes())) for f in test.decode(video=0)
        ]
    require(actual == list(enumerate(hashes)), "Lossless cut mismatch")


def even_packet(movie: Path):
    times = tuple(TIMES)
    return cloud.Packet("detail", times, pictures(movie, SAMPLES, times, DETAIL_EDGE))


def prepare_one(home, code, record):
    folder = home / "survey" / code
    source = BASE / f"{record['person']}_1_crop.mp4"
    clip = home / "private" / (code + ".mp4")
    trim(source, record["start"], clip)
    execute("prepare", folder, clip)
    movie = folder / "visit.mp4"
    survey = cloud.survey_packet(movie, TIMES)
    require(len(survey.pictures) == 36, "Wrong number of previews")
    check_inputs(folder, survey)
    checks = {
        "survey": receipt(survey),
        "normalized": path_hash(movie),
        "even": receipt(even_packet(movie)),
    }
    return checks


def prepare(home: Path):
    key = {secrets.token_hex(6): x for x in select()}
    require(len(key) == 8, "Wrong selection size")
    home.mkdir(parents=True, exist_ok=False)
    private = home / "private"
    private.mkdir()
    save(private / "labels.json", key)
    manifest = {"labels": path_hash(private / "labels.json"), "protocol": path_hash(PROTOCOL)}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {code: pool.submit(prepare_one, home, code, row) for code, row in key.items()}
        manifest["tasks"] = {code: task.result() for code, task in jobs.items()}
    save(private / "inputs.json", manifest)
    save(home / "survey.json", {"ids": sorted(key), "seal": path_hash(private / "inputs.json")})
    print("Blind survey tasks", *sorted(key))


def read(path):
    return json.loads(path.read_bytes())


def load(home: Path):
    private = home / "private"
    queue = read(home / "survey.json")
    require(path_hash(private / "inputs.json") == queue["seal"], "Changed survey manifest")
    inputs = read(private / "inputs.json")
    require(path_hash(private / "labels.json") == inputs["labels"], "Changed labels")
    require(path_hash(PROTOCOL) == inputs["protocol"], "Changed protocol")
    require(len(queue["ids"]) == 8 and sorted(inputs["tasks"]) == queue["ids"], "Wrong survey queue")
    return inputs["tasks"]


def digest(folder: Path, task, close: bool):
    check_inputs(folder, task)
    path = folder / task.stage / "answer.json"
    if path.is_file():
        return path_hash(path)
    require(close, "Missing reply. Preserve the first answer before proceeding.")
    return None


def task_pair(home: Path, code: str, frozen: dict, close: bool):
    folder = home / "survey" / code
    movie = folder / "visit.mp4"
    require(path_hash(movie) == frozen["normalized"], "Changed input")
    survey = cloud.survey_packet(movie, TIMES)
    require(receipt(survey) == frozen["survey"], "Changed previews")
    fingerprint = digest(folder, survey, close)
    even = even_packet(movie)
    require(receipt(even) == frozen["even"], "Changed evenly spaced pictures")
    chosen = None
    if fingerprint:
        try:
            chosen = cloud.detail_packet(movie, survey, answer(folder, survey))
        except AnalysisError:
            pass
    return {"chosen": chosen, "even": even}, fingerprint


def detail(home: Path, close: bool = False):
    tasks = load(home)
    private = home / "private"
    require(not (home / "detail.json").exists(), "Detail tasks already frozen")
    pairs = {}
    for code, meta in tasks.items():
        pair, digest_value = task_pair(home, code, meta, close)
        pairs[code] = {"answer": digest_value}
        for arm, task in pair.items():
            if task is None:
                pairs[code][arm] = None
                continue
            blind = secrets.token_hex(6)
            folder = home / "reads" / blind
            folder.mkdir(parents=True, exist_ok=False)
            packet(folder, task)
            check_inputs(folder, task)
            pairs[code][arm] = {"code": blind, "receipt": receipt(task)}
    save(private / "pairs.json", pairs)
    queue = sorted(row[a]["code"] for row in pairs.values() for a in ARMS if row[a])
    save(home / "detail.json", {"ids": queue, "seal": path_hash(private / "pairs.json")})
    print("Blind detail tasks", *queue)


def source(start: int, ms: int) -> int:
    tick = round(ms * 12 / 1000)
    require(0 <= tick < SAMPLES and round(tick * 1000 / 12) == ms, "Timestamp not on the clip clock")
    return start + (tick * 30) // 12


def matched(intervals: list[Interval], anchors: list[int], tolerance: int = 0) -> set[int]:
    """An earlier expiry has priority, leaving the longest-lived option available."""
    taken = set()
    for frame in sorted(anchors):
        candidates = [
            (b, a, index)
            for index, (a, b) in enumerate(intervals)
            if index not in taken and a - tolerance <= frame <= b + tolerance
        ]
        if candidates:
            taken.add(min(candidates)[2])
    return taken


def covered(intervals: list[Interval], frames: list[int], minimum: int):
    return sum(
        any(t < a for t in frames) and sum(a <= t <= b for t in frames) >= minimum for a, b in intervals
    )


def reading(record, events, times):
    start = record["start"]
    anchors = [source(start, e.ms) for e in events or [] if e.kind == "reach"]
    frames = [source(start, ms) for ms in times]
    intervals = record["intervals"]
    return {
        "selected": bool(frames),
        "usable": events is not None,
        "reported": len(anchors),
        "covered": covered(intervals, frames, 1),
        "two_inside": covered(intervals, frames, 2),
        "exact": sorted(matched(intervals, anchors)),
        "tolerant": sorted(matched(intervals, anchors, 6)),
    }


def measure(total: int, reported: int, hits: int):
    return {
        "matched": hits,
        "missed": total - hits,
        "unmatched": reported - hits,
        "f1": round(2 * hits / (reported + total), 6) if reported + total else None,
    }


def summarize(rows):
    require(len(rows) == 8, "Expected eight paired clips")
    total = sum(row["labeled"] for row in rows)
    result = {"clips": len(rows), "seconds_per_clip": 18, "labeled": total}
    for arm in ARMS:
        block = [row[arm] for row in rows]
        counts = {
            key: sum(item[key] for item in block)
            for key in ("selected", "usable", "reported", "covered", "two_inside")
        }
        result[arm] = counts
        for mode in ("exact", "tolerant"):
            counts[mode] = measure(total, counts["reported"], sum(len(item[mode]) for item in block))
    for mode in ("exact", "tolerant"):
        both = first = second = wins = losses = 0
        for row in rows:
            a, b = (set(row[arm][mode]) for arm in ARMS)
            both += len(a & b)
            first += len(a - b)
            second += len(b - a)
            wins += len(a) > len(b)
            losses += len(a) < len(b)
        result[mode] = {
            "both": both,
            "chosen_only": first,
            "even_only": second,
            "neither": total - both - first - second,
            "people_chosen_more": wins,
            "people_even_more": losses,
            "people_tied": len(rows) - wins - losses,
        }
    return result


def grade(home, record, code, inputs, spec, close):
    pair, fingerprint = task_pair(home, code, inputs, close)
    require(fingerprint == spec["answer"], "Changed first selector response")
    row = {"labeled": len(record["intervals"])}
    for arm, task in pair.items():
        frozen = spec[arm]
        require((task is None) == (frozen is None), "Different selector validation")
        events = None
        times = []
        fingerprint = None
        if task:
            require(receipt(task) == frozen["receipt"], "Detail packet changed")
            times = task.times_ms
            folder = home / "reads" / frozen["code"]
            fingerprint = digest(folder, task, close)
            if fingerprint:
                try:
                    events, _ = cloud.parse_detail(task, answer(folder, task))
                except AnalysisError:
                    pass
        row[arm] = {"hash": fingerprint, **reading(record, events, times)}
    return row


def score(home: Path, close: bool = False):
    inputs = load(home)
    private = home / "private"
    labels = read(private / "labels.json")
    require(list(labels.values()) == select(), "Different source data or selection")
    queue = read(home / "detail.json")
    require(queue["seal"] == path_hash(private / "pairs.json"), "Pairing changed")
    pairs = read(private / "pairs.json")
    expected = sorted(pair[a]["code"] for pair in pairs.values() for a in ARMS if pair[a])
    require(queue["ids"] == expected and len(set(expected)) == len(expected), "Queue changed")
    rows = {
        code: grade(home, labels[code], code, meta, pairs[code], close) for code, meta in inputs.items()
    }
    save_or_match(private / "scored.json", rows)
    totals = summarize(list(rows.values()))
    save_or_match(home / "aggregates.json", totals)
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("prepare", "detail", "score"))
    cli.add_argument("--home", type=Path, default=HOME)
    cli.add_argument("--close-incomplete", action="store_true")
    args = cli.parse_args()
    if args.step == "prepare":
        prepare(args.home)
    elif args.step == "detail":
        detail(args.home, args.close_incomplete)
    else:
        score(args.home, args.close_incomplete)
