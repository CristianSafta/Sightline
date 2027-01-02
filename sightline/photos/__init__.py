"""Single-photo survey. Only an explicit save creates a database row."""

import base64
import hashlib
import secrets
import time
from collections.abc import Callable
from io import BytesIO
from typing import Annotated

import cv2
import numpy as np
from fastapi import APIRouter
from PIL import Image
from pydantic import Field, StrictBool, StringConstraints, field_validator

from sightline.contracts import AnalysisError, Layout, Record
from sightline.gaze import detector, provider
from sightline.gaze.estimate import MIN_SCORE, classify, peak_from
from sightline.geometry import marked_guide
from sightline.jobs import Workers
from sightline.storage import Conflict, Method, Store

from . import history, reports, review
from .review import Prediction


class Photo(Record):
    image: Annotated[str, StringConstraints(min_length=1, max_length=4_000_000, strip_whitespace=False)]
    layout: Layout
    permission: StrictBool

    @field_validator("permission")
    @classmethod
    def authorized(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Confirm permission to analyze this photo.")
        return value

    def decode(self) -> np.ndarray:
        try:
            data = base64.b64decode(self.image, validate=True)
            # Canvas JPEGs have a single end marker. Do not silently read the first of two pictures.
            if not data.endswith(b"\xff\xd9") or data.count(b"\xff\xd9") != 1:
                raise ValueError
            with Image.open(BytesIO(data), formats=("JPEG",)) as image:
                # Bound the decoded allocation before asking Pillow to materialize any pixels.
                if min(image.size) < 96 or max(image.size) > 1280:
                    raise AnalysisError("Use a photo with both dimensions between 96 and 1280 pixels.")
                if image.format != "JPEG" or image.getexif().get(274, 1) != 1:
                    raise ValueError
                return np.array(image.convert("RGB"))
        except (OSError, ValueError, SyntaxError, TypeError, IndexError, Image.DecompressionBombError):
            raise AnalysisError("Provide one upright JPEG photo as raw base64.") from None


class Predict(Photo):
    method: Method
    consent: StrictBool
    revision: int | None = Field(default=None, ge=0, strict=True)
    answer: str = Field(max_length=review.MAX_ANSWER)


def _check(layout: Layout, digest: bytes) -> str:
    # The photo answer is reusable after a purely local rename, but never after moving the head.
    binding = layout.model_dump_json(exclude={"names"}).encode()
    return hashlib.sha256(review.VERSION.encode() + digest + binding).hexdigest()[:16]


def _digest(rgb: np.ndarray) -> bytes:
    # Ignore JPEG metadata. Include dimensions so reshaping identical pixel bytes changes the check.
    digest = hashlib.sha256(str(rgb.shape).encode())
    digest.update(rgb)
    return digest.digest()


def _guide(rgb: np.ndarray, layout: Layout) -> str:
    try:
        png = marked_guide(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), layout)
    except cv2.error:
        raise AnalysisError("Could not mark this image. Check the photo and grid.") from None
    return base64.b64encode(png).decode("ascii")


def _gaze(rgb: np.ndarray, layout: Layout) -> Prediction:
    try:
        model = provider._load()
    except (AnalysisError, ImportError, RuntimeError, OSError, ValueError):
        raise Conflict(
            "Local gaze estimation is unavailable. Check the model and device setup."
        ) from None
    try:
        peak = peak_from(*model.predict(rgb, layout.head))
        if not (0 <= peak.strength <= 1 and 0 <= peak.in_frame <= 1):
            raise ValueError
        zone, reason = classify(peak, layout.head, layout)
        return Prediction(
            model=provider.MODEL,
            version=(
                f"dinov2_vitb14_inout@v1.0.0 / {model.device} {model.backend}"
                f" / {review.VERSION} / min score {MIN_SCORE}"
            ),
            zone=zone,
            reason=reason,
            point=peak.point if zone != "unknown" else None,
            score=round(peak.score, 5),
        )
    except Exception:
        raise AnalysisError("Local photo inference failed. Check the model and device setup.") from None


def _suggest_head(rgb: np.ndarray, layout: Layout) -> dict:
    """The operator selects the subject. Never choose between multiple candidates."""
    try:
        model = detector.get_detector()
    except (AnalysisError, OSError, RuntimeError, ImportError, ValueError):
        raise Conflict("Local head suggestions are unavailable. Draw the box by hand.") from None
    try:
        boxes = model.predict(rgb)
    except Exception:
        raise AnalysisError(
            "The local detector could not read this photo. Draw the box by hand."
        ) from None
    if len(boxes) != 1:
        return {"status": "multiple" if boxes else "missing", "head": None}
    # The detector can return a box below the survey's minimum width or height.
    try:
        proposal = Layout.model_validate(layout.model_dump() | {"head": boxes[0]})
    except ValueError:
        return {"status": "invalid", "head": None}
    return {"status": "suggested", "head": proposal.head}


def make_router(db: Callable[[], Store], workers: Callable[[], Workers]) -> APIRouter:
    router = APIRouter(prefix="/api/photos")
    secret = secrets.token_bytes(32)

    @router.post("/suggest-head")
    def suggest_head(body: Photo):
        rgb = body.decode()
        return workers().one_shot(lambda: _suggest_head(rgb, body.layout))

    @router.post("/guide")
    def guide(body: Photo):
        rgb = body.decode()
        check = _check(body.layout, _digest(rgb))
        return {"guide": _guide(rgb, body.layout), "prompt": review.prompt(body.layout, check)}

    @router.post("/predict")
    def predict(body: Predict):
        start = time.monotonic()
        layout = body.layout
        rgb = body.decode()
        digest = _digest(rgb)
        check = _check(layout, digest)
        if body.method == "manual":
            zone, reason = review.parse(layout, check, body.answer)
            result = Prediction(model="Manual import (unverified)", zone=zone, reason=reason)
        elif body.method == "gaze":
            result = workers().one_shot(lambda: _gaze(rgb, layout))
        else:
            worker = workers()
            if not body.consent:
                raise AnalysisError(
                    "Confirm permission to send this marked photo to OpenAI and incur charges."
                )
            revision = worker.openai.require_revision(body.revision)
            result = worker.one_shot(
                lambda: review.hosted(
                    layout,
                    check,
                    _guide(rgb, layout),
                    get_key=lambda: worker.openai.key(revision),
                )
            )
        token = reports.issue(secret, layout, digest, (rgb.shape[1], rgb.shape[0]), body.method, result)
        return dict(
            result.model_dump(),
            token=token,
            method=body.method,
            elapsed_ms=round((time.monotonic() - start) * 1000),
        )

    reports.add_reports(router, db, secret)
    history.add_history(router, db)
    return router
