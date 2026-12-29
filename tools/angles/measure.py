"""Local, clocked comparisons on the three upper shelving regions. See angles-protocol.md."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import av
import cv2
import numpy as np

from tools.angles.calibration import ROWS
from tools.angles.source import Member, verify
from tools.packs.cases import need

FRAMES = {"P07_P08": 4162, "P17_P18": 4546}
SHIFT = (-8, 0, 8)
PROPOSE = (0, 45, 90, 128, 150)
ENDPOINTS = (0, 150, 180)
PAIR = (0, 90, 135, 150, 180)
BOUNDS = {
    1: (
        (1370, 11),
        (1483, 11),
        (1447, 149),
        (1397, 316),
        (1353, 450),
        (1289, 301),
        (1288, 191),
        (1327, 39),
    ),
    2: ((193, 171), (392, 22), (498, 33), (519, 299), (555, 461), (473, 668), (276, 344)),
}


def starts(pair: str) -> range:
    # Zero based. 150 motion comparisons per decision. Allow a wait and a shoulder.
    return range(30, FRAMES[pair] - 188, 150)


def lip(corners):
    a, b, c, d = np.asarray(corners, np.float64)
    return np.array([d + (a - d) * 0.25, c + (b - c) * 0.25, c, d])


def patches(pair, camera, edge=False):
    need(not edge or camera == 1, "Only K1 has an edge rule")
    masks = []
    for corners in ROWS[pair][camera]:
        xy = (lip(corners) if edge else np.asarray(corners)) // 3
        masks.append(cv2.fillPoly(np.zeros((360, 640), np.uint8), [xy.astype(np.int32)], 1))
    return np.array(masks, dtype=bool)


def clip_geometry(camera):
    points = np.array(BOUNDS[camera], np.int32)
    x, y, w, h = cv2.boundingRect(points)
    mask = cv2.fillPoly(np.zeros((h, w), np.uint8), [points - (x, y)], 255)
    return (x, y, w, h), mask


def crop(frame, geometry):
    (x, y, w, h), mask = geometry
    return cv2.bitwise_and(frame[y : y + h, x : x + w], frame[y : y + h, x : x + w], mask=mask)


def changed(initial, *later):
    # Require the same pixel but allow any channel and either sign at each endpoint.
    return np.logical_and.reduce([np.max(cv2.absdiff(initial, other), axis=2) > 32 for other in later])


def fractions(masks, difference):
    return [float(np.mean(difference[m])) for m in masks]


def moving_peak(series):
    values = np.asarray(series)
    need(values.shape == (150, 3), "Wrong motion series length")
    sums = np.concatenate((np.zeros((1, 3), dtype=np.int64), np.cumsum(values, axis=0)))
    return np.max(sums[15:] - sums[:-15], axis=0)


def choose(values):
    return 1 + int(np.argmax(values))


def proposal(state, regions, edge, changes, start):
    diff = changed(state[start], state[start + 142], state[start + 150])
    sizes = np.count_nonzero(edge, axis=(1, 2))
    # Displacement i is between frames i and i + 1. No future or previous-window frames here.
    m = (moving_peak(changes[start : start + 150]) / (sizes * 15)).tolist()
    d = fractions(regions, diff)
    return dict(
        difference=d,
        motion=m,
        check=max(d + m) >= 0.04,
        choices=dict(difference=choose(d), motion=choose(m), fixed=2),
    )


def k2_measure(state, regions, start):
    masks = []
    for shift in SHIFT:
        masks.append(changed(*(state[start + shift + n] for n in ENDPOINTS)))
    return dict(
        nominal=fractions(regions, masks[1]),
        stable=fractions(regions, np.logical_and.reduce(masks)),
    )


@dataclass
class Run:
    pictures: dict[int, np.ndarray]
    decisions: dict[int, dict]
    trace: np.ndarray
    quality: dict


def decode(source: Member, *, reveal: bool = False) -> Run:
    pair, camera = source.pair, source.camera
    need(reveal or camera == 1, "K2 is sealed")
    verify(source, source.path)
    moments = starts(pair)
    # The reader sees only the packets below. Keep anonymous timing and measures separate.
    pictures = set(PAIR) | {p + d for p in ENDPOINTS for d in SHIFT} if reveal else set(PROPOSE)
    wanted = {t + p for t in moments for p in pictures}
    compare = {0, 142, 150} if camera == 1 else {p + d for p in ENDPOINTS for d in SHIFT}
    points = {t + p for t in moments for p in compare}
    geometry = clip_geometry(camera)
    rows = patches(pair, camera)
    edges = patches(pair, 1, True)
    valid = np.any(rows, axis=0)
    history = deque(maxlen=7)
    previous = None
    state, images = {}, {}
    movement, trace = [], []
    same = near = count = 0
    with av.open(str(source.path)) as container:
        video = container.streams.video[0]
        need(video.average_rate == 30 and video.frames == FRAMES[pair], "Unexpected clock")
        video.thread_type = "AUTO"
        video.thread_count = 2
        for i, frame in enumerate(container.decode(video)):
            count += 1
            need((frame.width, frame.height, frame.rotation) == (1920, 1080, 0), "Camera shape")
            need(frame.pts is not None and frame.pts * frame.time_base * 30 == i, "Presentation gap")
            full = frame.to_ndarray(format="bgr24")
            if i in wanted:
                images[i] = crop(full, geometry)
            small = cv2.resize(full, (640, 360), interpolation=cv2.INTER_AREA)
            grey = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            history.append(small[valid])
            if i in points:
                need(len(history) == 7, "Insufficient median samples")
                # Sparse regions are cheaper than forming the median over the full frame.
                state[i] = np.zeros_like(small)
                state[i][valid] = np.median(np.stack(history), axis=0).astype(np.uint8)
            if previous is not None:
                delta = cv2.absdiff(grey, previous)
                mask = delta > 9
                same += int(not np.any(delta))
                near += int(delta.mean() < 0.25)
                trace.append(float(mask.mean()))
                if camera == 1:
                    movement.append([int(np.count_nonzero(mask[m])) for m in edges])
            previous = grey
    need(count == FRAMES[pair] and set(images) == wanted and set(state) == points, "Short decode")
    decisions = {
        t: proposal(state, rows, edges, movement, t) if camera == 1 else k2_measure(state, rows, t)
        for t in moments
    }
    quality = dict(frames=count, exactGrey=same, lowGrey=near, source=source.sha256)
    return Run(images, decisions, np.sqrt(trace), quality)


def lag(a, b):
    # A positive offset compares K1[i] to K2[i + offset], so K2's event appears later.
    need(len(a) == len(b) and len(a) > 180, "Trace lengths")
    kernel = np.ones(5) / 5
    x, y = (np.convolve(v, kernel, mode="same") for v in (a, b))

    def one(index):
        index = index[15:-15]
        scores = [float(np.corrcoef(x[index], y[index + d])[0, 1]) for d in range(-15, 16)]
        need(np.isfinite(scores).all(), "Static trace")
        best = int(np.argmax(scores))
        return dict(offset=best - 15, peak=round(scores[best], 4), zero=round(scores[15], 4))

    ids = np.arange(len(a))
    return dict(whole=one(ids), thirds=[one(ii) for ii in np.array_split(ids, 3)])
