"""Turn one spatial model output into an explicit decision or an abstention."""

from dataclasses import dataclass

import numpy as np

from sightline.contracts import Box, Layout, Point
from sightline.geometry import zone_at

# A heuristic operating point, never a calibrated probability of being right.
MIN_SCORE = 0.14


@dataclass(frozen=True)
class Peak:
    point: Point
    strength: float
    in_frame: float

    @property
    def score(self) -> float:
        return self.strength * self.in_frame


def peak_from(heat: np.ndarray, in_frame: float) -> Peak:
    y, x = np.unravel_index(heat.argmax(), heat.shape)
    # Quantize to the center of the winning cell, rather than its top-left corner.
    point = (float(x + 0.5) / heat.shape[1], float(y + 0.5) / heat.shape[0])
    return Peak(point, float(heat[y, x]), in_frame)


def classify(peak: Peak, head: Box, layout: Layout, threshold: float = MIN_SCORE) -> tuple[str, str]:
    x, y = peak.point
    x1, y1, x2, y2 = head
    if x1 <= x <= x2 and y1 <= y <= y2:
        return "unknown", "Predicted target overlaps the marked head."
    if peak.in_frame < 0.5:
        return "unknown", "No clear target in the camera view."
    if peak.score < threshold:
        return "unknown", "The target signal is too weak."
    zone = zone_at(layout, x, y)
    if zone == "off":
        return zone, "The strongest target falls outside the shelf."
    return zone, f"The strongest target falls in {zone}."
