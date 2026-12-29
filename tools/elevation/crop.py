"""Construct one fixed crop and matched occlusions for a pair of photographs."""

from io import BytesIO

import numpy as np
from PIL import Image

from tools.elevation.measure import SIZE

Rect = tuple[int, int, int, int]
FILL, GAP = 128, 16


def union(boxes) -> Rect:
    x, y, u, v = zip(*boxes, strict=True)
    return min(x), min(y), max(u), max(v)


def frame(first: Rect, second: Rect) -> Rect:
    """A common square with 10% spare width and height, shifted at the sensor edges."""
    x, y, u, v = union((first, second))
    side = (11 * max(u - x, v - y) + 9) // 10
    if not (0 <= x < u <= SIZE[0] and 0 <= y < v <= SIZE[1] and side <= min(SIZE)):
        raise ValueError("Invalid crops")
    left = max(0, min(SIZE[0] - side, (x + u - side) // 2))
    top = max(0, min(SIZE[1] - side, (y + v - side) // 2))
    return left, top, left + side, top + side


def band_boxes(crop: Rect, relative: Rect) -> dict[str, Rect]:
    """Use the same pixels on both sides, either over the eyes or eight pixels below that band."""
    a, b, c, d = crop
    left, top, right, bottom = relative
    x, y, u, v = left + a, top + b, right + a, bottom + b
    lower_y = v + 8
    lower_end = lower_y + (v - y)
    if not (a <= x < u <= c and b <= y < v < lower_y < lower_end <= d):
        raise ValueError("Paired bands must fit the same frame")
    return {"eyes": (x, y, u, v), "lower": (x, lower_y, u, lower_end)}


def propose(heads, eyes) -> Rect:
    """Propose the common eye-region mask. Save the rectangle to avoid hardware-dependent rounding."""
    a, b, c, _ = frame(*heads)
    if eyes is None:
        x0, y0, x1, y1 = union(heads)
        dx = round((x1 - x0) * 0.09)
        x, u = x0 + dx, x1 - dx
        y, v = y0 + round((y1 - y0) * 0.235), y0 + round((y1 - y0) * 0.465)
    else:
        if len(eyes) != 4:
            raise ValueError("Need both eyes in both images")
        x, y, u, v = union(eyes)
    mx, my = (c - a + 15) // 16, (c - a + 63) // 64
    rect = x - a - mx, y - b - my, u - a + mx, v - b + my
    band_boxes(frame(*heads), rect)
    return rect


def encode(images, crop: Rect, order: str, mask: Rect | None = None) -> bytes:
    """The second source (steeper or later) is left for A, right for B."""
    if order not in ("A", "B") or len(images) != 2:
        raise ValueError("Expected two pictures in A or B order")
    x, y, u, v = crop
    w = u - x
    if not (0 <= x < u <= SIZE[0] and 0 <= y < v <= SIZE[1] and v - y == w):
        raise ValueError("Bad frame")
    canvas = np.full((w, w * 2 + GAP, 3), FILL, dtype=np.uint8)
    for i, rgb in enumerate(images[::-1] if order == "A" else images):
        if rgb.shape != (SIZE[1], SIZE[0], 3) or rgb.dtype != np.uint8:
            raise ValueError("Unexpected RGB array")
        offset = i * (w + GAP)
        canvas[:, offset : offset + w] = rgb[y:v, x:u]
        if mask is not None:
            a, b, c, d = mask
            if not (x <= a < c <= u and y <= b < d <= v):
                raise ValueError("Invalid band")
            canvas[b - y : d - y, offset + a - x : offset + c - x] = FILL
    buffer = BytesIO()
    Image.fromarray(canvas).save(buffer, "PNG", compress_level=3)
    return buffer.getvalue()
