"""The shared estimator protocol. All coordinates are image fractions, with y growing down."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

Unit = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Point = tuple[Unit, Unit]
Box = tuple[Unit, Unit, Unit, Unit]
Corners = tuple[Point, Point, Point, Point]
Zone = Annotated[str, Field(pattern=r"^([A-D][1-4]|unknown|off)$")]


class AnalysisError(Exception):
    """An estimator failure with a safe message suitable for the operator."""


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


def validate_shelf(q: Sequence[Sequence[float]]) -> None:
    area2 = 0.0
    for i, (x, y) in enumerate(q):
        bx, by = q[(i + 1) % 4]
        cx, cy = q[(i + 2) % 4]
        if (bx - x) * (cy - by) - (by - y) * (cx - bx) < 0.001:
            raise ValueError("Shelf corners must form a convex, clockwise quadrilateral.")
        area2 += x * by - y * bx
    if area2 < 0.02:
        raise ValueError("Mark a shelf covering at least 1% of the frame.")


class Layout(Record):
    corners: Corners
    head: Box
    rows: int = Field(default=2, ge=1, le=4)
    cols: int = Field(default=3, ge=1, le=4)
    names: dict[str, Annotated[str, Field(min_length=1, max_length=40)]] = Field(default_factory=dict)

    @property
    def zones(self) -> list[str]:
        return [f"{chr(65 + r)}{c + 1}" for r in range(self.rows) for c in range(self.cols)]

    @model_validator(mode="after")
    def check_geometry(self) -> Self:
        validate_shelf(self.corners)
        x1, y1, x2, y2 = self.head
        if x2 - x1 < 0.0199999 or y2 - y1 < 0.0199999:
            raise ValueError("The head box must cover at least 2% along each dimension.")
        if not self.names.keys() <= set(self.zones):
            raise ValueError("A display name references a zone outside the grid.")
        return self


@dataclass(frozen=True)
class Clip:
    path: Path
    duration_ms: int
    layout: Layout
    step_ms: int = 500
    digest: str | None = None

    def windows(self) -> list[tuple[int, int]]:
        return [
            (a, min(a + self.step_ms, self.duration_ms))
            for a in range(0, self.duration_ms, self.step_ms)
        ]

    def times_ms(self) -> list[int]:
        return [(a + b) // 2 for a, b in self.windows()]


class Observation(Record):
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    zone: Zone
    reason: str = Field(min_length=1, max_length=280)
    point: Point | None = None
    head: Box | None = None
    score: Unit | None = None


class Analysis(Record):
    model: str = Field(min_length=1, max_length=120)
    version: str = Field(min_length=1, max_length=160)
    observations: list[Observation] = Field(min_length=1)
    metadata: dict[str, JsonValue] = Field(default_factory=dict)

    def check(self, clip: Clip) -> Self:
        """Reject gaps, duplicates, overlaps and unknown zone IDs instead of papering over them."""
        if [(o.start_ms, o.end_ms) for o in self.observations] != clip.windows():
            raise AnalysisError("The analysis does not cover the clip in order. Check the sample times.")
        valid = {*clip.layout.zones, "off", "unknown"}
        if any(o.zone not in valid for o in self.observations):
            raise AnalysisError("This analysis references a different shelf grid.")
        return self
