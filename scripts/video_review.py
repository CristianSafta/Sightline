"""Validate and normalize notes from a blind Codex Video Understanding review.

A reader's account of plugin output is useful for reproducibility. It is
not an independently verified provider receipt. No supplied video is uploaded here.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sightline import astra
from sightline.contracts import Analysis, Clip
from sightline.geometry import guide_image


def normalize_log(log: dict, clip: Clip) -> dict:
    meta = log["metadata"]
    if (
        meta["duration_seconds"] * 1000 != clip.duration_ms
        or meta["has_audio"] is not False
        or (meta["width"], meta["height"], meta["source_fps"]) != (1280, 720, 24)
        or log["requested_midpoints_ms"] != clip.times_ms()
    ):
        raise ValueError("Review notes do not match the demo video.")
    # The two independent readers used slightly different note layouts.
    if "pages" in log:
        pairs = [(p["requested"], p["returned"]) for p in log["pages"]]
    else:
        pairs = [(group["requested"], page) for group in log["windows"] for page in group["pages"]]
    stamps = set()
    observations = []
    for query, response in pairs:
        start, end = (
            query["window_seconds"] if "window_seconds" in query else (query["start"], query["end"])
        )
        times = response["frame_timestamps_seconds"]
        size = query["resolution"]
        if (
            type(query["fps"]) not in (int, float)
            or not 0 < query["fps"] <= 4
            or (query["fps"] != 4 and size["width"] != 1280)
            or query["modalities"] != ["frames"]
            or (size["width"], size["height"]) not in ((1280, 720), (768, 432))
            or response["timestamp_basis"] not in ("research_fps_grid", "source_pts")
            or (response["timestamp_basis"] == "source_pts" and size["width"] != 1280)
            or not 0 <= start < end <= clip.duration_ms / 1000
            or not times
            or not all(start <= t < end for t in times)
            or len(times) != response["image_count"]
            or len(times) != response["reported_frame_count"]
        ):
            raise ValueError("Unexpected timestamps, format or sample count in the review notes.")
        ms = [round(1000 * t, 3) for t in times]
        # Additional full-resolution reads may revisit grid times, never supply missing primary images.
        if any(
            t % 250
            or abs((t / 1000 - start) * query["fps"] - round((t / 1000 - start) * query["fps"])) > 1e-5
            for t in ms
        ):
            raise ValueError("Off-grid review timestamps.")
        if query["fps"] == 4 and size["width"] == 768:
            stamps.update(ms)
        page = dict(start_s=start, end_s=end, width=size["width"], height=size["height"], returned_ms=ms)
        if query["fps"] != 4:
            page["fps"] = query["fps"]
        if response["timestamp_basis"] != "research_fps_grid":
            page["timestamp_basis"] = response["timestamp_basis"]
        observations.append(page)
    if not set(range(0, clip.duration_ms, 250)).issubset(stamps) or not set(clip.times_ms()).issubset(
        stamps
    ):
        raise ValueError("The reader did not report the full requested grid.")
    return dict(
        fps=4,
        timestamp_basis="research_fps_grid",
        unique_frame_count=len(stamps),
        returned_image_count=sum(len(p["returned_ms"]) for p in observations),
        pages=observations,
    )


def codex_video(clip: Clip, reply: Path, folder: Path) -> Analysis:
    handoff = reply.parent
    if (handoff / "clip.mp4").read_bytes() != clip.path.read_bytes():
        raise ValueError("The reviewed movie differs from the packaged movie.")
    guide = guide_image(clip)
    if (handoff / "guide.png").read_bytes() != guide:
        raise ValueError("Wrong guide.")
    prompt = (handoff / "prompt.txt").read_text(encoding="utf-8")
    if prompt != astra.manual_prompt(clip):
        raise ValueError("Different prompt or geometry.")
    answer = reply.read_text(encoding="utf-8-sig")
    parsed = astra.parse_manual(clip, answer)
    log = normalize_log(json.loads((handoff / "readings.json").read_text(encoding="utf-8-sig")), clip)
    parsed.model = "GPT-6.3 Astra · Codex video"
    parsed.metadata.update(
        source="codex_video_review",
        session_model="gpt-6.3-astra",
        protocol="sightline-codex-video-v1",
        frame_interval_ms=250,
        plugin="Video Understanding",
        reported_frames=log["unique_frame_count"],
        reported_images=log["returned_image_count"],
        reported_pages=len(log["pages"]),
        notes="Blinded Codex video review with reader-recorded plugin timestamps. No API receipt or measured cost.",
    )
    record = {
        "source": parsed.metadata["source"],
        "movie_sha256": hashlib.sha256(clip.path.read_bytes()).hexdigest(),
        "guide_sha256": hashlib.sha256(guide).hexdigest(),
        "prompt": prompt,
        "answer": json.loads(answer),
        "reader_log": log,
    }
    (folder / "video-review.json").write_text(
        json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return parsed
