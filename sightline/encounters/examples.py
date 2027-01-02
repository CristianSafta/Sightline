"""Read-only replays of two paired 3D experiments. No private database or inference."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from .models import Mode, Reading, Record

EXAMPLE = Path(__file__).resolve().parents[2] / "demo" / "encounters"
TITLES = {
    "A": "Two drinks, one visit",
    "B": "The green can stays put",
    "C": "Two short reaches, then a pickup",
    "D": "Two short reaches, then a grip",
}
STUDY_STILLS = (
    "repeat-c-grasp.webp",
    "repeat-c-end.webp",
    "repeat-d-grasp.webp",
    "repeat-d-end.webp",
    "scene-grip.webp",
    "scene-carry.webp",
    "scene-release.webp",
    "shopbench-rest.webp",
    "shopbench-same.webp",
    "shopbench-other.webp",
)
REACH_MOVIES = ("shopbench-stop-original.mp4", "shopbench-stop-revised.mp4")
QR_MOVIES = ("berry-return.mp4", "apple-return.mp4", "berry-hold.mp4")
SHOWCASE = {
    "video.mp4": ("two-drinks.mp4", "video/mp4"),
    "frame.webp": ("two-drinks.webp", "image/webp"),
    "b.mp4": ("two-drinks-control.mp4", "video/mp4"),
    "c.mp4": ("repeat-c.mp4", "video/mp4"),
    "d.mp4": ("repeat-d.mp4", "video/mp4"),
    "repeat.webp": ("repeat.webp", "image/webp"),
    **{file: (file, "image/webp") for file in STUDY_STILLS},
    **{file: (file, "video/mp4") for file in REACH_MOVIES},
}
MODES: tuple[Mode, ...] = ("video", "stills")
Digest = Annotated[str, Field(pattern="^[a-f0-9]{64}$")]


class Run(Record):
    elapsed_ms: int = Field(ge=1)
    result: Reading


class Film(Record):
    sha256: Digest
    normalized_sha256: Digest
    stills_local_ms: int = Field(ge=1)
    video_local_ms: int = Field(ge=1)
    local: Reading
    video: Run
    stills: Run


class Study(Record):
    version: Literal["sightline.video-comparison.v1"] = Field(alias="schema")
    films: dict[Literal["A", "B", "C", "D"], Film]


def duration(case: str) -> int:
    return 12000 if case in ("A", "B") else 18000


def checked(data: bytes) -> Study:
    """Validate the same contracts as live reports. Never echo unexpected input."""
    try:
        study = Study.model_validate_json(data)
        if study.films.keys() != TITLES.keys():
            raise ValueError
        for case, film in study.films.items():
            ms = duration(case)
            film.local.checked(ms, "local")
            if film.local.model != "Gaze-LLE" or not film.local.gaze:
                raise ValueError
            for mode in MODES:
                reading = getattr(film, mode).result.checked(ms, "astra")
                if (
                    reading.model != "gpt-6.3-astra"
                    or bool(reading.video) != (mode == "video")
                    or reading.requests != (1 if mode == "video" else 3)
                    or reading.cost_usd is None
                    or reading.video
                    and not reading.video.remote_deleted
                ):
                    raise ValueError
        if re.search(r"(?i)[a-z]:[\\/]|/users/|/home/", study.model_dump_json()):
            raise ValueError
    except ValueError:
        raise ValueError("Expected four paired, sanitized video readings.") from None
    return study


def load_study(folder: Path = EXAMPLE, *, verify_media: bool = False) -> Study:
    study = checked((folder / "video-study.json").read_bytes())
    if verify_media:
        for case, film in study.films.items():
            filename = SHOWCASE["video.mp4" if case == "A" else case.lower() + ".mp4"][0]
            # "Run this video" uses the standard upload path. Each replay must
            # start with the original, including sources already at 12 fps.
            with (folder / filename).open("rb") as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != film.sha256:
                    raise ValueError("Bundled video does not match the saved experiment.")
    return study


def _lane(reading: Reading, elapsed_ms: int) -> dict:
    return {
        "status": "done",
        "stage": "Complete",
        "progress": 100,
        "elapsed_ms": elapsed_ms,
        "error": None,
        "mapped": sum(s.state == "target" for s in reading.gaze),
        "gaze_count": len(reading.gaze),
        "event_count": None if reading.events is None else len(reading.events),
        "result": reading.model_dump(mode="json"),
    }


def replay(study: Study, case: str, mode: Mode) -> dict:
    if case not in TITLES or mode not in MODES:
        raise ValueError("Unknown recording.")
    film = study.films[case]
    run = film.video if mode == "video" else film.stills
    return {
        "id": "example",
        "media_id": "example" if case == "A" else "example-" + case.lower(),
        "title": TITLES[case],
        "created": 0,
        "approved": False,
        "duration_ms": duration(case),
        "width": 1280,
        "height": 720,
        "source": "api",
        "astra_mode": mode,
        "lanes": {
            "astra": _lane(run.result, run.elapsed_ms),
            "local": _lane(film.local, film.video_local_ms if mode == "video" else film.stills_local_ms),
        },
    }
