"""Astra video analysis and offline handoff. Importing this package never calls a service."""

from .client import analyze, available
from .protocol import manual_prompt, parse_manual

__all__ = ["analyze", "available", "manual_prompt", "parse_manual"]
