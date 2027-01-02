"""Create and verify isolated, offline still-image readings of an authorized test clip.

Prediction tasks contain only the images and their own question. Keep the working
directory private. No API key, API calls, model output rewriting or automatic retries.
"""

import argparse
import hashlib
import json
from pathlib import Path

import av

from sightline.encounters import cloud, local
from sightline.encounters.cloud_protocol import VERSION, checked_review
from sightline.encounters.models import Reading, sample_times
from sightline.media import normalize


def packet(directory: Path, task: cloud.Packet):
    folder = directory / task.stage
    folder.mkdir(exist_ok=False)
    (folder / "question.txt").write_text(task.prompt(), encoding="utf-8")
    for number, image in enumerate(task.pictures, 1):
        (folder / f"{number:02d}.jpg").write_bytes(image)


def receipt(info: cloud.Packet) -> dict:
    return {
        "prompt_sha256": hashlib.sha256(info.prompt().encode()).hexdigest(),
        "times_ms": list(info.times_ms),
        "frames_sha256": [hashlib.sha256(frame).hexdigest() for frame in info.pictures],
    }


def read_task(folder: Path, task: cloud.Packet) -> str:
    where = folder / task.stage
    assert (where / "question.txt").read_text(encoding="utf-8") == task.prompt()
    for i, image in enumerate(task.pictures, 1):
        if (where / f"{i:02d}.jpg").read_bytes() != image:
            raise ValueError("The selected frames differ from the reviewed pictures.")
    return (where / "answer.json").read_text(encoding="utf-8-sig")


def save(path: Path, value: dict):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False, allow_nan=False)
        handle.write("\n")


def execute(step: str, folder: Path, video: Path | None):
    path = folder / "visit.mp4"
    if step == "prepare":
        if not video:
            raise ValueError("Provide the video with --video.")
        folder.mkdir(parents=True, exist_ok=False)
        with video.open("rb") as fp:
            normalize(fp, path)
    with av.open(path) as source:
        stream = source.streams.video[0]
        duration = round(stream.duration * stream.time_base * 1000)
    ticks = sample_times(duration)
    if step == "local":
        reading = local.analyze(path, ticks, lambda *_: None).checked(duration, "local")
        save(folder / "local.json", reading.model_dump(mode="json"))
        return
    gaze, survey = cloud.gaze_packet(path, ticks), cloud.survey_packet(path, ticks)
    if step == "prepare":
        packet(folder, gaze)
        if len(survey.pictures) > 12:
            packet(folder, survey)
        return
    choice = read_task(folder, survey) if len(survey.pictures) > 12 else ""
    detail = cloud.detail_packet(path, survey, choice)
    if step == "detail":
        packet(folder, detail)
        return
    answers = {t.stage: read_task(folder, t) for t in (gaze, detail)}
    if choice:
        answers["survey"] = choice
    events, warnings, movement = checked_review(detail, answers["detail"])
    tasks = [t for t in (gaze, survey, detail) if t.stage in answers]
    result = Reading(
        model="GPT-6.3 Astra · Codex",
        version=VERSION,
        gaze=cloud.parse_gaze(gaze, answers["gaze"]),
        events=events,
        camera_moved=movement,
        warnings=warnings,
        frames=sum(len(t.pictures) for t in tasks),
    ).checked(duration, "astra")
    save(folder / "astra.json", result.model_dump(mode="json"))
    save(
        folder / "receipts.json",
        {
            "source": "codex",
            "movie_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "duration_ms": duration,
            "tasks": {t.stage: receipt(t) for t in tasks},
            "answers_sha256": {k: hashlib.sha256(v.encode()).hexdigest() for k, v in answers.items()},
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["prepare", "detail", "local", "verify"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--video", type=Path)
    args = parser.parse_args()
    execute(args.step, args.folder, args.video)
