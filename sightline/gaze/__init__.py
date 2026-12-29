"""Local Gaze-LLE provider. Importing the application does not require PyTorch."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Literal, TypedDict

from sightline.contracts import Analysis, Clip

from .weights import weights_ready

__all__ = ["analyze", "analyze_detection", "available", "status"]


class Status(TypedDict):
    available: bool
    device: Literal["cpu", "intel-gpu", "invalid"]
    error: str | None


def status() -> Status:
    device = os.getenv("SIGHTLINE_DEVICE", "cpu").strip().lower()
    if device not in ("cpu", "intel-gpu"):
        return {
            "available": False,
            "device": "invalid",
            "error": "Set SIGHTLINE_DEVICE to cpu or intel-gpu and restart the server.",
        }
    if device == "intel-gpu":
        from .intel import setup_error

        error = setup_error()
    elif not weights_ready():
        error = "Install the local model with uv run --extra local scripts/setup_gaze.py."
    else:
        error = None
    return {"available": error is None, "device": device, "error": error}


def available() -> bool:
    return status()["available"]


def analyze(clip: Clip, progress: Callable[[int], None]) -> Analysis:
    from .provider import run

    return run(clip, progress)


def analyze_detection(clip: Clip, progress: Callable[[int], None]) -> Analysis:
    from .provider import run

    return run(clip, progress, detect=True)
