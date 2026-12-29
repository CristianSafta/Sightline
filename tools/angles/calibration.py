"""Check the paired RGB streams and crop only pre-reviewed shelf patches at frame zero."""

from __future__ import annotations

import json

import av
import cv2
import numpy as np

from tools.angles import source

# Top to bottom, in unrotated native pixels. These nominal patches were drawn on
# development pair P29_P30 and checked against each new pair's opening support edges.
_K1 = (
    ((1370, 11), (1483, 11), (1447, 149), (1376, 38)),
    ((1327, 39), (1439, 186), (1397, 316), (1328, 168)),
    ((1288, 191), (1389, 352), (1353, 450), (1289, 301)),
)
_K2 = (
    ((193, 171), (392, 22), (498, 33), (276, 344)),
    ((300, 376), (496, 129), (519, 299), (392, 535)),
    ((406, 549), (526, 351), (555, 461), (473, 668)),
)
ROWS = {pair: {1: _K1, 2: _K2} for pair in ("P07_P08", "P17_P18")}
_PARTIAL = {("P07_P08", 1): [3], ("P07_P08", 2): [], ("P17_P18", 1): [3], ("P17_P18", 2): [2, 3]}


def _opening(member: source.Member) -> tuple[np.ndarray, dict]:
    source.verify(member, member.path)
    with av.open(str(member.path)) as container:
        stream = container.streams.video[0]
        frame = next(container.decode(stream))
        if (
            frame.pts != 0
            or frame.rotation != 0
            or (frame.width, frame.height) != (1920, 1080)
            or stream.average_rate != 30
        ):
            raise ValueError("Unexpected first frame or nominal timing")
        return frame.to_ndarray(format="bgr24"), {
            "frame": 0,
            "pts": frame.pts,
            "time_base": str(stream.time_base),
            "reported_frames": stream.frames,
            "nominal_fps": 30,
            "rotation": frame.rotation,
            "native_wh": [frame.width, frame.height],
        }


def _preview(frame: np.ndarray, pair: str, camera: int) -> tuple[np.ndarray, dict]:
    polygons = np.array(ROWS[pair][camera], np.int32)
    masks = []
    for polygon in polygons:
        mask = cv2.fillPoly(np.zeros(frame.shape[:2], np.uint8), [polygon], 255)
        masks.append(mask)
    counts = [cv2.countNonZero(mask) for mask in masks]
    # Removing the inner edge in the preview excludes the partially obstructed
    # areas without changing the fixed measurement polygons.
    if camera == 1:
        masks[2][:, :1350] = 0
    else:
        masks[1][:, 470:] = 0
        masks[2][:, 510:] = 0
    mask = np.bitwise_or.reduce(masks)
    x, y, w, h = cv2.boundingRect(polygons.reshape(-1, 2))
    preview = cv2.bitwise_and(frame, frame, mask=mask)[y : y + h, x : x + w]
    return preview, {
        "shelf_side": "right" if camera == 1 else "left",
        "opening_rows_with_partial_obstruction": _PARTIAL[pair, camera],
        "nominal_rows_xy": polygons.tolist(),
        "nominal_pixels": counts,
        "preview_crop_xywh": [x, y, w, h],
        "preview_pixels": [cv2.countNonZero(mask) for mask in masks],
        "preview_restrictions": {"3": "x >= 1350"} if camera == 1 else {"2": "x < 470", "3": "x < 510"},
    }


def calibrate() -> None:
    views = []
    for member in source.MEMBERS:
        frame, timing = _opening(member)
        preview, geometry = _preview(frame, member.pair, member.camera)
        path = member.path.with_name(f"k{member.camera}-shelf.png")
        ok, encoded = cv2.imencode(".png", preview)
        if not ok:
            raise OSError("Shelf preview encoding failed")
        path.write_bytes(encoded.tobytes())
        views.append(
            {
                "pair": member.pair,
                "camera": member.camera,
                "source_sha256": member.sha256,
                "preview": path.relative_to(source.OUT).as_posix(),
                **timing,
                **geometry,
            }
        )
    report = {
        "source": "downloads.json",
        "selection": "First decoded frame only. No seeking or playback.",
        "coordinates": "Native pixels from top left, x right, y down. Supports counted from the top.",
        "modifications": "Shelf-only crops. Black outside masked patches. Extra masking at inner edges.",
        "timing": "Container counts and rates only. Frame-level synchrony is unverified.",
        "views": views,
    }
    (source.OUT / "calibration.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    calibrate()
