"""Prepare blinded study photographs, bind first replies, or replay input checks.

Reads only synthetic films. The collect step performs real local Gaze-LLE
inference. No step uses a hosted API or emits any private study material.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from collections.abc import Iterator
from pathlib import Path

import cv2

from scripts.archives import fresh_inputs, latest_inputs
from scripts.prepare_demo import write_json
from sightline import photos
from sightline.app import ROOT
from sightline.contracts import Clip, Layout
from sightline.demo import fixture_key, read_demo
from sightline.examples import SOURCES, picture_path, sample_times, source_path
from sightline.photos import review
from sightline.sampling import display_frames

READERS = {"demo": "single-a", "subtle": "single-c"}


def jpeg_samples(clip: Clip) -> Iterator[tuple[int, bytes]]:
    times = sample_times(clip.duration_ms)
    for step in display_frames(clip.path, times):
        for at in step.requests_ms:
            if at != step.time_ms:
                raise ValueError("This example requires an exact frame at the sample time.")
            ok, data = cv2.imencode(
                ".jpg", step.frame.to_ndarray(format="bgr24"), [cv2.IMWRITE_JPEG_QUALITY, 94]
            )
            if not ok:
                raise ValueError("Could not encode a synthetic still.")
            yield at, data.tobytes()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inputs(clip: Clip, at: int, jpeg: bytes, head: list[float]):
    layout = Layout.model_validate({**clip.layout.model_dump(), "head": head})
    body = photos.Photo(image=base64.b64encode(jpeg).decode("ascii"), permission=True, layout=layout)
    rgb = body.decode()
    check = photos._check(layout, photos._digest(rgb))
    guide = base64.b64decode(photos._guide(rgb, layout))
    prompt = review.prompt(layout, check).encode()
    data = {
        "ms": at,
        "head": list(layout.head),
        "check": check,
        "jpeg_sha256": sha(jpeg),
        "guide_sha256": sha(guide),
        "prompt_sha256": sha(prompt),
    }
    return layout, rgb, guide, prompt, data


def prepare(root: Path, sid: str, boxes: Path):
    _, clip, movie, _ = read_demo(source_path(root, sid))
    directory = fresh_inputs(READERS[sid])
    heads = json.loads(boxes.read_text(encoding="utf-8-sig"))
    if [v["t_ms"] for v in heads] != clip.times_ms() or any(
        o["frame"] * 1000 != o["t_ms"] * 24 for o in heads
    ):
        raise ValueError("The projected head rectangles do not match the study clock.")
    cases = []
    for at, jpeg in jpeg_samples(clip):
        head = heads[clip.times_ms().index(at)]["head"]
        _, _, guide, prompt, case = inputs(clip, at, jpeg, head)
        # The reader gets only this single folder, with no image order or time label.
        sub = directory / case["check"]
        sub.mkdir()
        (sub / "image.png").write_bytes(guide)
        (sub / "prompt.txt").write_bytes(prompt)
        cases.append(case)
        print(sub, flush=True)
    if [r["ms"] for r in cases] != sample_times(movie.duration_ms):
        raise ValueError("Incomplete set of supplied examples.")
    write_json(
        directory / "input-checks.json",
        {"schema": "sightline-stills-v1", "key": fixture_key(clip.layout, movie), "cases": cases},
    )


def verify(root: Path, sid: str, *, collect: bool = False):
    _, clip, movie, _ = read_demo(source_path(root, sid))
    folder = root / "stills"
    path = folder / (sid + ".json")
    directory = latest_inputs(READERS[sid]) if collect else folder
    data = json.loads(((directory / "input-checks.json") if collect else path).read_bytes())
    if data["key"] != fixture_key(clip.layout, movie) or data["schema"] != "sightline-stills-v1":
        raise ValueError("These examples use a different master or layout.")
    if [r["ms"] for r in data["cases"]] != sample_times(movie.duration_ms):
        raise ValueError("Unexpected selection of photo examples.")
    pending = {}
    for (at, jpeg), case in zip(jpeg_samples(clip), data["cases"], strict=True):
        grid, rgb, guide, prompt, expected = inputs(clip, at, jpeg, case["head"])
        if any(case[k] != v for k, v in expected.items()):
            raise ValueError(f"Changed input to the blind photo reading at {at} ms.")
        if collect:
            sub = directory / case["check"]
            if (sub / "image.png").read_bytes() != guide or (sub / "prompt.txt").read_bytes() != prompt:
                raise ValueError("The supplied photograph or prompt was changed.")
            answer = (sub / "answer.json").read_text(encoding="utf-8-sig")
            review.parse(grid, case["check"], answer)
            case["answer"] = json.loads(answer)
            case["gaze"] = photos._gaze(rgb, grid).model_dump()
            pending[folder / f"{sid}-{at:05}.jpg"] = jpeg
        else:
            if jpeg != picture_path(root, sid, at).read_bytes():
                raise ValueError("The stored JPEG does not match the master frame.")
            review.parse(grid, case["check"], json.dumps(case["answer"]))
            review.Prediction.model_validate(case["gaze"])
    if collect:
        folder.mkdir(parents=True, exist_ok=True)
        for dest, jpeg in pending.items():
            dest.write_bytes(jpeg)
        write_json(path, data)
    return len(data["cases"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("prepare", "collect", "verify"))
    parser.add_argument("--study", choices=SOURCES, required=True)
    parser.add_argument("--root", type=Path, default=ROOT / "demo")
    parser.add_argument("--boxes", type=Path)
    args = parser.parse_args()
    if args.step == "prepare":
        if not args.boxes:
            parser.error("--boxes must point to the projected head_truth.json for this render.")
        prepare(args.root, args.study, args.boxes)
    else:
        count = verify(args.root, args.study, collect=args.step == "collect")
        print("Validated", count, "synthetic photos.")


if __name__ == "__main__":
    main()
