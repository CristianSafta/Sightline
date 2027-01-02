"""Perspective-correct projection between a shelf plane and a fixed camera."""

import cv2
import numpy as np

from sightline.contracts import Clip, Layout, Point
from sightline.media import first_frame, movie_bytes

SQUARE = np.float32([(0, 0), (1, 0), (1, 1), (0, 1)])


def _project(matrix: np.ndarray, x: float, y: float) -> Point:
    a, b, w = matrix @ [x, y, 1]
    if abs(w) < 1e-10:
        return -1.0, -1.0
    return float(a / w), float(b / w)


def shelf_point(layout: Layout, u: float, v: float) -> Point:
    return _project(cv2.getPerspectiveTransform(SQUARE, np.float32(layout.corners)), u, v)


def zone_at(layout: Layout, x: float, y: float) -> str:
    h = cv2.getPerspectiveTransform(np.float32(layout.corners), SQUARE)
    u, v = _project(h, x, y)
    u, v = round(u, 6), round(v, 6)
    if not (0 <= u <= 1 and 0 <= v <= 1):
        return "off"
    col = min(int(u * layout.cols), layout.cols - 1)
    row = min(int(v * layout.rows), layout.rows - 1)
    return layout.zones[row * layout.cols + col]


def zone_polygons(layout: Layout) -> dict[str, list[Point]]:
    h = cv2.getPerspectiveTransform(SQUARE, np.float32(layout.corners))
    result = {}
    for i, zone in enumerate(layout.zones):
        r, c = divmod(i, layout.cols)
        result[zone] = [
            _project(h, (c + dx) / layout.cols, (r + dy) / layout.rows)
            for dx, dy in [(0, 0), (1, 0), (1, 1), (0, 1)]
        ]
    return result


def guide_image(clip: Clip, *, snapshot: bytes | None = None) -> bytes:
    """Return the same anonymized zone IDs used in the UI. No product names or labels."""
    if snapshot is None:
        snapshot = movie_bytes(clip.path, clip.digest)
    return marked_guide(first_frame(snapshot).to_ndarray(format="bgr24"), clip.layout)


def marked_guide(image: np.ndarray, layout: Layout) -> bytes:
    """Mark a BGR frame in place and return a PNG with zone IDs and the chosen head."""
    height, width = image.shape[:2]
    scale = max(width, height) / 1280

    def pixel(x: float, y: float) -> tuple[int, int]:
        return round(x * (width - 1)), round(y * (height - 1))

    cyan = (240, 247, 0)
    dark = (30, 22, 15)
    for i, (name, points) in enumerate(zone_polygons(layout).items()):
        polygon = np.array([pixel(*p) for p in points], np.int32)
        for color, depth in ((dark, 4), (cyan, 2)):
            cv2.polylines(image, [polygon], True, color, max(round(depth * scale), 1), cv2.LINE_AA)
        r, c = divmod(i, layout.cols)
        cx, cy = pixel(*shelf_point(layout, (c + 0.5) / layout.cols, (r + 0.5) / layout.rows))
        size = max(0.4, min(0.75 * scale, np.ptp(polygon[:, 0]) / 65, np.ptp(polygon[:, 1]) / 44))
        thick = 2 if size > 0.55 else 1
        (tw, th), _ = cv2.getTextSize(name, cv2.FONT_HERSHEY_SIMPLEX, size, thick)
        x, y = cx - tw // 2, cy + th // 2
        cv2.rectangle(image, (x - 4, y - th - 4), (x + tw + 4, y + 5), dark, -1)
        cv2.putText(image, name, (x, y), cv2.FONT_HERSHEY_SIMPLEX, size, cyan, thick, cv2.LINE_AA)
    a, b, c, d = layout.head
    cv2.rectangle(image, pixel(a, b), pixel(c, d), (14, 177, 255), max(2, round(3 * scale)), cv2.LINE_AA)
    return cv2.imencode(".png", image)[1].tobytes()
