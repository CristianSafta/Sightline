"""Validate timed pilot review files without persisting the files or participant codes."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError

from sightline.contracts import AnalysisError
from sightline.cues import SCHEMA, schedule

ShortFile = Annotated[str, Field(min_length=1, max_length=8192)]
Outcome = Literal["A1", "A2", "A3", "B1", "B2", "B3", "off", "unknown"]


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class CueFiles(Strict):
    primary: ShortFile
    secondary: ShortFile | None = None


class CueSave(CueFiles):
    confirmed: StrictBool
    revision: int = Field(ge=0)
    values: list[Outcome] = Field(min_length=40, max_length=40)


class Review(Strict):
    version: str = Field(alias="schema", max_length=40)
    cohort: Literal["practice", "development", "held-out"]
    participant: str = Field(min_length=1, max_length=8)
    condition: Literal["turn", "steady", "occlusion"]
    order: int = Field(ge=1, le=3)
    seed: int = Field(ge=0, le=2147483647)
    rows: int
    cols: int
    duration_ms: int
    step_ms: int
    reviewed: StrictBool
    targets: list[Outcome] = Field(min_length=8, max_length=8)
    cue_ms: list[int] = Field(min_length=8, max_length=8)
    hold_ms: list[int] = Field(min_length=8, max_length=8)
    end_ms: int
    reference: list[Outcome] = Field(min_length=40, max_length=40)

    def delays(self):
        return [
            *(ms - i * 2500 for i, ms in enumerate(self.cue_ms)),
            *(ms - i * 2500 - 500 for i, ms in enumerate(self.hold_ms)),
            self.end_ms - 20000,
        ]


def distinct(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Repeated field.")
    return data


def read_review(raw: str) -> Review:
    try:
        data = json.loads(raw, object_pairs_hook=distinct)
        review = Review.model_validate(data)
    except (ValueError, ValidationError, RecursionError, OverflowError):
        raise AnalysisError("Choose a complete, unmodified Sightline cue review JSON.") from None
    if review.version != SCHEMA or not review.reviewed:
        raise AnalysisError("Use a confirmed review from the current cue runner.")
    if review.cohort == "practice":
        raise AnalysisError("Practice files are for rehearsal. Choose a development or held-out review.")
    if (review.rows, review.cols, review.duration_ms, review.step_ms) != (2, 3, 20000, 500):
        raise AnalysisError("Use a 20-second review with a 2 × 3 grid and half-second windows.")
    if review.cue_ms[0] != 0 or any(delay < 0 or delay > 125 for delay in review.delays()):
        raise AnalysisError("The cue timer falls outside the allowed 125 ms delay. Check the recording.")
    sequence = schedule(review.cohort, review.seed).get(review.participant)
    if not sequence or sequence[review.order - 1] != {
        "condition": review.condition,
        "targets": review.targets,
    }:
        raise AnalysisError("The cues do not match this participant, condition and schedule.")
    for i, value in enumerate(review.reference):
        target = review.targets[i // 5] if i % 5 else "unknown"
        if value not in ("unknown", target):
            raise AnalysisError("Movements must be unknown. Each hold must match its cue or be unknown.")
    return review


@dataclass(frozen=True)
class Checked:
    first: Review
    values: list[str]
    conflicts: list[int]
    summary: dict

    def preview(self):
        # These extra fields exist only for checking identity in the open review.
        return dict(
            **self.summary,
            participant=self.first.participant,
            order=self.first.order,
            peak_delay_ms=max(self.first.delays()),
            values=self.values,
            conflicts=self.conflicts,
        )

    def confirm(self, body: CueSave) -> dict:
        if not body.confirmed:
            raise AnalysisError("Confirm the clip, viewing direction and timing before saving.")
        if any(
            v not in (original, "unknown") for v, original in zip(body.values, self.values, strict=True)
        ):
            raise AnalysisError("Only additional exclusions can be made during a timed review.")
        return dict(
            **self.summary, scorable=40 - body.values.count("unknown"), revision=body.revision + 1
        )


def check(files: CueFiles) -> Checked:
    first = read_review(files.primary)
    values = list(first.reference)
    conflicts = []
    held_agreements = None
    unclear_agreements = None
    if files.secondary is not None:
        other = read_review(files.secondary)
        if other.model_dump(exclude={"reference"}) != first.model_dump(exclude={"reference"}):
            raise AnalysisError(
                "The two files must come from the same timed attempt. Check their codes and timestamps."
            )
        held_agreements = 0
        unclear_agreements = 0
        # Exclude the eight forced transitions from the agreement denominator.
        for i, (a, b) in enumerate(zip(first.reference, other.reference, strict=True)):
            if i % 5 == 0:
                continue
            if a != b:
                conflicts.append(i)
                values[i] = "unknown"
            elif a == "unknown":
                unclear_agreements += 1
            else:
                held_agreements += 1
    summary = dict(
        schema=SCHEMA,
        cohort=first.cohort,
        condition=first.condition,
        reviews=1 if files.secondary is None else 2,
        agreed_held=held_agreements,
        agreed_unknown=unclear_agreements,
        disputed=len(conflicts) if files.secondary is not None else None,
        supported=40 - values.count("unknown"),
    )
    return Checked(first, values, conflicts, summary)
