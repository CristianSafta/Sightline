"""Small shared contract for a single camera, a single shopper and one silent movie."""

import re
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from sightline.contracts import validate_shelf
from sightline.media import FPS, MAX_MS

TICKS = 12
MAX_FRAMES = MAX_MS * FPS // 1000
Density = Literal["standard", "detailed", "high"]
GazeMode = Literal[Density, "every"]
GAZE_RATES: dict[GazeMode, int] = {"standard": 1, "detailed": 2, "high": 4, "every": FPS}
# Budget for numbered JSON objects, with more room for reasoning and the
# whole-visit action timeline in the first answer. The second is gaze only.
OUTPUT_TOKENS = 10240
TOKENS_PER_LOOK = 24
SINGLE_LIMIT = (OUTPUT_TOKENS - 5056) // TOKENS_PER_LOOK
FOLLOWUP_LIMIT = (OUTPUT_TOKENS - 2464) // TOKENS_PER_LOOK
Mode = Literal["video", "stills"]
LocalModel = Literal["gazelle", "page"]
Coordinate = Annotated[float, Field(ge=0, le=1)]
Timestamp = Annotated[int, Field(ge=0, lt=MAX_MS)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
WarningText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
Kind = Literal[
    "reach",
    "touch",
    "lift",
    "inspect",
    "compare",
    "return",
    "basket",
    "held",
    "attempt",
    "obstruction",
    "adjust",
    "drop",
    "gap",
    "restock",
    "misplaced",
    "context",
    "other",
]


def sample_times(duration_ms: int, *, every_frame: bool = False) -> list[int]:
    """Shared 12-point schedule or the full normalized playback clock."""
    last = round(duration_ms * FPS / 1000) - 1
    if last < TICKS - 1 or duration_ms > MAX_MS:
        raise ValueError("Expected a normalized 1–45 second clip.")
    if every_frame:
        return [round(i * 1000 / FPS) for i in range(last + 1)]
    return [round(round(i * last / (TICKS - 1)) * 1000 / FPS) for i in range(TICKS)]


def gaze_plan(duration_ms: int, mode: GazeMode) -> list[list[int]]:
    """Evenly spaced, frame-aligned checks including both ends, split before submission."""
    frames = sample_times(duration_ms, every_frame=True)
    total = max(TICKS, (len(frames) * GAZE_RATES[mode] + FPS - 1) // FPS)
    times = [frames[round(i * (len(frames) - 1) / (total - 1))] for i in range(total)]
    if total <= SINGLE_LIMIT:
        return [times]
    cut = min(SINGLE_LIMIT, total // 2)
    if total - cut > FOLLOWUP_LIMIT:
        raise ValueError("This clip would require more than two Astra requests.")
    return [times[:cut], times[cut:]]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class CameraScale(Record):
    width_m: float = Field(ge=0.1, le=20)
    height_m: float = Field(ge=0.1, le=20)
    focal_px: float = Field(ge=10, le=50000)


class Shelf(Record):
    """Only the local calibration travels with a report. Never pass this to a provider."""

    source: Literal["frame", "photo"]
    corners: list[Annotated[list[Coordinate], Field(min_length=2, max_length=2)]] = Field(
        min_length=4, max_length=4
    )
    rows: int = Field(ge=1, le=4)
    cols: int = Field(ge=1, le=4)
    camera: CameraScale | None = None

    @model_validator(mode="after")
    def check(self) -> Self:
        tl, tr, br, bl = self.corners
        if not (tl[0] < tr[0] and bl[0] < br[0] and tl[1] < bl[1] and tr[1] < br[1]):
            raise ValueError("Expected top left, top right, bottom right and bottom left QR cards.")
        validate_shelf(self.corners)
        return self


class Point(Record):
    ms: Timestamp
    x: Coordinate | None = None
    y: Coordinate | None = None

    @model_validator(mode="after")
    def complete_point(self) -> Self:
        if (self.x is None) != (self.y is None):
            raise ValueError("A position needs both coordinates.")
        return self


class Sample(Point):
    state: Literal["target", "away", "unclear"]
    # Older reports and local models do not distinguish the source of a point.
    basis: Literal["eyes", "inferred"] | None = None
    head: tuple[Coordinate, Coordinate, Coordinate, Coordinate] | None = None
    reason: WarningText | None = None

    @model_validator(mode="after")
    def valid_target(self) -> Self:
        if (self.state == "target") != (self.x is not None):
            raise ValueError("Map only visible estimated targets.")
        if self.basis and self.state != "target":
            raise ValueError("Only mapped targets have an attention basis.")
        if self.head:
            left, top, right, bottom = self.head
            if left >= right or top >= bottom:
                raise ValueError("Expected a nonempty head box.")
        return self


class Event(Point):
    kind: Kind
    evidence_ms: list[Timestamp] = Field(min_length=1, max_length=6)
    product: Label | None = None
    detail: str = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def valid_evidence(self) -> Self:
        if self.ms not in self.evidence_ms or self.evidence_ms != sorted(set(self.evidence_ms)):
            raise ValueError("Each event must cite an ordered set of frames including its anchor.")
        return self


class VideoAudit(Record):
    """Non-identifying evidence from the server-side video reader."""

    density: GazeMode | None = None  # Older reports have a fixed 12-point schedule.
    verified_requests: int = Field(default=1, ge=1, le=2)
    reads: int = Field(ge=1, le=16)
    full_ms: list[Timestamp] = Field(min_length=1, max_length=MAX_FRAMES)
    gaze_ms: list[Timestamp | None] = Field(min_length=TICKS, max_length=MAX_FRAMES)
    remote_deleted: bool

    @model_validator(mode="after")
    def matching_frames(self) -> Self:
        found = [t for t in self.gaze_ms if t is not None]
        if self.full_ms != sorted(set(self.full_ms)) or found != sorted(set(found)):
            raise ValueError("Expected unique video timestamps in order.")
        if not set(found).issubset(self.full_ms):
            raise ValueError("Unconfirmed video read.")
        return self


class Reading(Record):
    model: Label
    version: Label = "1"
    gaze: list[Sample] = Field(max_length=MAX_FRAMES)
    events: list[Event] | None = Field(default=None, max_length=24)
    warnings: list[WarningText] = Field(default_factory=list, max_length=8)
    device: Label | None = None
    camera_moved: bool | None = None
    requests: int = Field(default=0, ge=0, le=3)
    frames: int = Field(default=0, ge=0, le=MAX_FRAMES)
    cost_usd: float | None = Field(default=None, ge=0)
    video: VideoAudit | None = None
    action_frames_ms: list[Timestamp] | None = Field(default=None, min_length=TICKS, max_length=TICKS)

    @model_validator(mode="after")
    def checked_inputs(self) -> Self:
        local_frames = (
            self.events is None
            and not self.requests
            and self.video is None
            and self.frames == len(self.gaze)
            and self.cost_usd is None
        )
        if len(self.gaze) > TICKS and not (local_frames or self.video):
            raise ValueError("Selected pictures support only 12 gaze samples.")
        if self.video is None and not local_frames and self.frames > 60:
            raise ValueError("Too many still images.")
        if self.video and (
            self.requests not in (1, 2)
            or self.frames != len(self.video.full_ms)
            or self.video.verified_requests > self.requests
            or not self.video.verified_requests <= self.video.reads <= 8 * self.video.verified_requests
            or (self.gaze and len(self.video.gaze_ms) != len(self.gaze))
        ):
            raise ValueError("Video counts do not match the evidence.")
        if self.action_frames_ms and (self.video or self.requests < 2):
            raise ValueError("Selected frames require a completed stills pass.")
        return self

    def checked(self, duration_ms: int, lane: str, *, every_frame: bool = False) -> Self:
        if every_frame and (lane != "local" or self.frames != len(self.gaze)):
            raise ValueError("Every frame requires a complete local reading.")
        times = sample_times(duration_ms, every_frame=every_frame)
        if self.video:
            plan = gaze_plan(duration_ms, self.video.density) if self.video.density else [times]
            times = [t for part in plan for t in part]
            if len(self.video.gaze_ms) != len(times) or self.requests != len(plan):
                raise ValueError("Mismatched video sampling plan.")
        if self.gaze and [s.ms for s in self.gaze] != times:
            raise ValueError("Mismatched gaze timestamps.")
        if not self.gaze and self.events is None:
            raise ValueError("Neither task produced a result.")
        if lane == "local" and (self.events is not None or self.requests or self.cost_usd):
            raise ValueError("Invalid local capabilities.")
        if any(t >= duration_ms for event in self.events or [] for t in event.evidence_ms):
            raise ValueError("Evidence outside the video.")
        if self.action_frames_ms:
            selected = self.action_frames_ms
            if (
                selected != sorted(set(selected))
                or selected[0]
                or selected[-1] != sample_times(duration_ms)[-1]
            ):
                raise ValueError("Invalid selection endpoints or order.")
            if any(round(round(t * FPS / 1000) * 1000 / FPS) != t for t in selected):
                raise ValueError("The selected frames must exist on the playback clock.")
            if any(t not in selected for event in self.events or [] for t in event.evidence_ms):
                raise ValueError("The action needs a supporting picture.")
        if self.video:
            full = set(self.video.full_ms)
            if not full.issubset(
                {round(i * 1000 / FPS) for i in range(round(duration_ms * FPS / 1000))}
            ):
                raise ValueError("Video evidence is not on the playback clock.")
            tolerance = 0 if self.video.density == "every" else 125
            for i, ms in enumerate(self.video.gaze_ms):
                if ms is None and self.gaze and self.gaze[i].state != "unclear":
                    raise ValueError("Gaze requires a confirmed frame.")
                if ms is not None and abs(times[i] - ms) > tolerance:
                    raise ValueError("Gaze evidence is too far from the requested time.")
            for event in self.events or []:
                if not full.issuperset(event.evidence_ms) or (
                    event.kind == "held" and event.ms != times[-1]
                ):
                    raise ValueError("Action evidence is missing from the video reads.")
        if re.search(r"(?i)sk-[\w.-]{12,}|bearer\s+[a-z0-9._-]{8,}", self.model_dump_json()):
            raise ValueError("Unexpected response.")
        return self
