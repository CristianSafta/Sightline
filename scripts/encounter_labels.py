"""Private MERL reach evaluation. Selection never uses pixels or earlier model responses."""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
from fractions import Fraction
from pathlib import Path

import av

from scripts.encounter_review import execute, packet, read_task, receipt, save
from sightline.contracts import AnalysisError
from sightline.encounters import cloud
from sightline.encounters.models import sample_times
from tools.merl.prepare import BASE, ROOT, open_data, require, sha

HOME = ROOT / ".local" / "report-check" / "labeled"
PROTOCOL = ROOT / "docs" / "encounter-labels.md"
PARTICIPANTS = range(9, 21)
TIMES = sample_times(4000)
Interval = tuple[int, int]


def path_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def rank(tag: str) -> str:
    return sha(f"encounter1/{tag}".encode("ascii"))


def choose(participant: int, n: int, groups, positive: bool) -> tuple[int, Interval | None]:
    choices: dict[int, Interval | None] = {}
    # Inclusive, one-based end frame must be at most n.
    for start in range(1831, n - 119 + 1, 15):
        end = start + 119
        reaches = [(int(a), int(b)) for a, b in groups[0] if a <= end + 9 and start - 9 <= b]
        if positive and len(reaches) == 1:
            a, b = reaches[0]
            if a - start >= 12 and end - b >= 12 and b - a + 1 >= 12:
                choices[start] = (a, b)
        if (
            not positive
            and not reaches
            and any(min(end, b) - max(start, a) + 1 >= 15 for group in groups[1:4] for a, b in group)
        ):
            choices[start] = None
    require(choices, "No eligible window. Verify the labels and frame clock.")
    chosen = min(choices, key=lambda first: rank(f"start/{participant}/{first}"))
    return chosen, choices[chosen]


def select():
    positive = sorted(PARTICIPANTS, key=lambda p: rank(f"class/{p}"))[:6]
    for p, groups in open_data(BASE, PARTICIPANTS):
        path = BASE / f"{p}_1_crop.mp4"
        with av.open(str(path)) as source:
            stream = source.streams.video[0]
            ctx = stream.codec_context
            require((ctx.width, ctx.height, ctx.pix_fmt) == (920, 680, "yuv420p"), "Wrong video format")
            require(stream.start_time == 0 and stream.average_rate == 30, "Wrong source clock")
            n = stream.frames
        start, interval = choose(p, n, groups, p in positive)
        yield {
            "person": p,
            "start": start,
            "reach": list(interval) if interval else None,
            "source_sha256": path_hash(path),
        }


def cut(source: Path, start: int, output: Path):
    """Re-encode exactly 120 source pictures and check every decoded YUV byte."""
    hashes = []
    with av.open(str(source)) as movie, av.open(str(output), mode="w") as result:
        old = movie.streams.video[0]
        old.codec_context.thread_count = 2
        new = result.add_stream("libx264", rate=30)
        ctx = new.codec_context
        ctx.width, ctx.height, ctx.pix_fmt = 920, 680, "yuv420p"
        ctx.thread_count = 1
        ctx.options = {"preset": "ultrafast", "crf": "0"}
        movie.seek(int(Fraction(start - 1, 30) / old.time_base), stream=old)
        for frame in movie.decode(old):
            position = frame.pts * frame.time_base * 30 + 1
            if position < start:
                continue
            require(position == start + len(hashes), "Source discontinuity")
            hashes.append(sha(frame.to_ndarray().tobytes()))
            frame.time_base = Fraction(1, 30)
            frame.pts = len(hashes) - 1
            result.mux(new.encode(frame))
            if len(hashes) == 120:
                break
        result.mux(new.encode())
    require(len(hashes) == 120, "Short clip")
    with av.open(str(output)) as decoded:
        frames = [
            (f.pts * f.time_base * 30, sha(f.to_ndarray().tobytes())) for f in decoded.decode(video=0)
        ]
    require(frames == list(enumerate(hashes)), "Cut differs from source images")


def check_inputs(folder: Path, task: cloud.Packet):
    sub = folder / task.stage
    require((sub / "question.txt").read_text(encoding="utf8") == task.prompt(), "Changed prompt")
    files = [sub / f"{n:02d}.jpg" for n in range(1, len(task.pictures) + 1)]
    require(files == sorted(sub.glob("*.jpg")), "Unexpected pictures")
    for file, image in zip(files, task.pictures, strict=True):
        require(file.read_bytes() == image, "Picture changed")


def prepare(home: Path):
    rows = list(select())
    home.mkdir(parents=True, exist_ok=False)
    private = home / "private"
    private.mkdir()
    assignments = {secrets.token_hex(6): row for row in rows}
    require(len(assignments) == 12, "Duplicate or missing participant")
    save(private / "key.json", assignments)
    tasks = {}
    for code, record in assignments.items():
        folder = home / "packets" / code
        fragment = private / (code + ".mp4")
        source = BASE / f"{record['person']}_1_crop.mp4"
        cut(source, record["start"], fragment)
        execute("prepare", folder, fragment)
        path = folder / "visit.mp4"
        gaze = cloud.gaze_packet(path, TIMES)
        survey = cloud.survey_packet(path, TIMES)
        require(len(gaze.pictures) == 12 and len(survey.pictures) == 36, "Wrong picture count")
        check_inputs(folder, gaze)
        check_inputs(folder, survey)
        tasks[code] = {"normalized": path_hash(path), "gaze": receipt(gaze), "survey": receipt(survey)}
    save(
        private / "inputs.json",
        {"tasks": tasks, "key": path_hash(private / "key.json"), "protocol": path_hash(PROTOCOL)},
    )
    save(home / "queue.json", {"ids": sorted(tasks), "seal": path_hash(private / "inputs.json")})
    print("Survey tasks", *sorted(tasks))


def load(home: Path):
    queue = json.loads((home / "queue.json").read_bytes())
    private = home / "private"
    require(path_hash(private / "inputs.json") == queue["seal"], "Changed inputs")
    inputs = json.loads((private / "inputs.json").read_bytes())
    require(inputs["key"] == path_hash(private / "key.json"), "Changed label key")
    require(inputs["protocol"] == path_hash(PROTOCOL), "Protocol changed after freeze")
    tasks = inputs["tasks"]
    require(sorted(tasks) == queue["ids"] and len(tasks) == 12, "Wrong task queue")
    return tasks


def checked_survey(folder: Path, receipt_data: dict):
    path = folder / "visit.mp4"
    require(path_hash(path) == receipt_data["normalized"], "Movie changed")
    survey = cloud.survey_packet(path, TIMES)
    require(receipt(survey) == receipt_data["survey"], "Survey differs from frozen input")
    check_inputs(folder, survey)
    return survey


def answer(folder: Path, task: cloud.Packet) -> str:
    path = folder / task.stage / "answer.json"
    if path.stat().st_size > 128_000:
        raise AnalysisError("Oversized reply")
    try:
        return read_task(folder, task)
    except UnicodeError:
        raise AnalysisError("Reply must be UTF-8") from None


def save_or_match(path: Path, value: dict):
    if path.exists():
        require(json.loads(path.read_bytes()) == value, "Already frozen with a different value")
    else:
        save(path, value)


def detail(home: Path, ids):
    tasks = load(home)
    for code in ids or sorted(tasks):
        require(code in tasks, "Unknown packet code")
        folder = home / "packets" / code
        reply = folder / "survey" / "answer.json"
        if not reply.exists():
            continue
        private = home / "private"
        digest = path_hash(reply)
        save_or_match(private / (code + "-choices.json"), {"digest": digest})
        survey = checked_survey(folder, tasks[code])
        try:
            task = cloud.detail_packet(folder / "visit.mp4", survey, answer(folder, survey))
        except AnalysisError:
            print("Invalid selection. Preserve the first answer.", code)
            continue
        if not (folder / "detail").exists():
            packet(folder, task)
        check_inputs(folder, task)
        save_or_match(private / (code + "-detail.json"), receipt(task))
        print("Ready", code, flush=True)


def source_frame(start: int, ms: int) -> int:
    tick = round(ms * 12 / 1000)
    require(0 <= tick < 48 and round(tick * 1000 / 12) == ms, "Off-clock evidence")
    return start + (30 * tick) // 12


def covered(start: int, reach: Interval, times) -> bool:
    a, b = reach
    native = [source_frame(start, t) for t in times]
    return any(t < a for t in native) and sum(a <= t <= b for t in native) >= 2


def classify(record, events, selected) -> dict:
    reach = record["reach"]
    positive = reach is not None
    start = record["start"]
    anchors = [source_frame(start, e.ms) for e in events or [] if e.kind == "reach"]
    broader = bool(anchors) or any(e.kind == "attempt" for e in events or [])
    row = {
        "positive": positive,
        "usable": events is not None,
        "selected": bool(selected),
        "reported": bool(anchors),
        "correct": events is not None and bool(anchors) == positive,
        "including_attempt": events is not None and broader == positive,
    }
    if positive:
        a, b = reach
        row.update(
            inside=any(a <= t <= b for t in anchors),
            tolerant=any(a - 6 <= t <= b + 6 for t in anchors),
            picked_coverage=covered(start, reach, selected),
            even_coverage=covered(start, reach, TIMES),
        )
    return row


def totals(rows):
    result = {}
    for name, positive in (("reach", True), ("control", False)):
        block = [r for r in rows if r["positive"] == positive]
        require(len(block) == 6, "Incomplete class")
        result[name] = {"n": len(block)}
        result[name].update(
            {key: sum(int(r[key]) for r in block) for key in block[0] if key != "positive"}
        )
    result["correct"] = sum(r["correct"] for r in rows)
    result["including_attempt"] = sum(r["including_attempt"] for r in rows)
    return result


def classify_task(home, code, task, record, close_incomplete):
    folder = home / "packets" / code
    private = home / "private"
    survey = checked_survey(folder, task)
    gaze = cloud.gaze_packet(folder / "visit.mp4", TIMES)
    check_inputs(folder, gaze)
    require(receipt(gaze) == task["gaze"], "Gaze task changed")
    selected = []
    events = None
    digests = {}
    try:
        choice = folder / "survey" / "answer.json"
        if not choice.exists():
            require(close_incomplete, "Missing survey answer")
        else:
            digests["survey"] = path_hash(choice)
            require(
                json.loads((private / (code + "-choices.json")).read_bytes())["digest"]
                == digests["survey"],
                "Changed selection",
            )
            review = cloud.detail_packet(folder / "visit.mp4", survey, answer(folder, survey))
            selected = review.times_ms
            check_inputs(folder, review)
            require(
                json.loads((private / (code + "-detail.json")).read_bytes()) == receipt(review),
                "Changed review pictures",
            )
            response = folder / "detail" / "answer.json"
            if not response.exists():
                require(close_incomplete, "Missing detail answer")
            else:
                digests["detail"] = path_hash(response)
                events, _ = cloud.parse_detail(review, answer(folder, review))
    except AnalysisError:
        # A malformed reply is a miss. Mismatched inputs stop the study instead.
        pass
    return {"hashes": digests, "result": classify(record, events, selected)}


def score(home: Path, close_incomplete: bool = False):
    tasks = load(home)
    private = home / "private"
    records = json.loads((private / "key.json").read_bytes())
    require(list(records.values()) == list(select()), "Reproduction differs from original selection")
    rows = {
        code: classify_task(home, code, tasks[code], records[code], close_incomplete)
        for code in sorted(tasks)
    }
    save_or_match(private / "scored.json", rows)
    result = totals([r["result"] for r in rows.values()])
    save_or_match(home / "aggregates.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=["prepare", "detail", "score"])
    cli.add_argument("--home", type=Path, default=HOME)
    cli.add_argument("--code", action="append", help="Prepare just this detail task, repeatable.")
    cli.add_argument("--close-incomplete", action="store_true")
    args = cli.parse_args()
    if args.step == "prepare":
        prepare(args.home)
    elif args.step == "detail":
        detail(args.home, args.code)
    else:
        score(args.home, args.close_incomplete)
