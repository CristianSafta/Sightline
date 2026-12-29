"""Causal reach proposals. Only OpenCV and NumPy, no data paths or label I/O.

Call cv2.setNumThreads(1) in the runner, fit on development sessions only,
and construct a new Detector per recording. Frames are 1-based at 30 Hz.
"""

from collections import deque
from typing import NamedTuple

import cv2
import numpy as np

TREES = 48
SEED = 31269
DEFAULT_CAP = 20
GATE_VOTES = 12  # Each of the last three ticks, out of 48
STRICT_VOTES = 38  # Last two ticks combined, out of 96
THRESHOLDS = tuple(range(2 * TREES + 1))


class Alert(NamedTuple):
    frame: int
    strict: bool
    votes: tuple[int, int, int]

    @property
    def score(self):
        return self.votes[-2] + self.votes[-1]


def motion_tile(previous, background, image):
    """Six fixed horizontal strips by ten cells by four channels."""
    dx, dy = cv2.split(cv2.calcOpticalFlowFarneback(previous, image, None, 0.5, 3, 15, 3, 5, 1.2, 0))

    def pool(z):
        return cv2.resize(np.clip(z, 0, 1), (10, 10), interpolation=cv2.INTER_AREA)[4:]

    up, down = pool(-dy / 5.0), pool(dy / 5.0)
    difference = cv2.absdiff(previous, image).astype(np.float32) / 40.0
    foreground = cv2.absdiff(cv2.convertScaleAbs(background), image).astype(np.float32) / 40.0
    return np.stack((up - down, pool(difference), pool(np.abs(dx) / 5.0), pool(foreground)), axis=2)


class Summary:
    """Four-tick trailing averages, maxima over columns and past differences."""

    def __init__(self):
        z = np.zeros((6, 10, 4), dtype=np.float64)
        self.total = deque([z] * 4, maxlen=4)
        self.history = deque([np.zeros(30, np.float32)] * 5, maxlen=5)

    def push(self, tile):
        cs = self.total[-1] + tile
        avg = ((cs - self.total[0]) / 4.0).astype(np.float32)
        self.total.append(cs)
        up, change, horiz, fg = (avg[:, :, i].max(axis=1) for i in range(4))
        down = avg[:, :, 0].min(axis=1)
        now = np.concatenate((up, down, change, horiz, fg))
        out = np.concatenate(
            (
                now,
                up - self.history[-4][:6],
                change - self.history[-5][12:18],
                fg - self.history[-5][24:30],
            )
        )
        self.history.append(now)
        return out


class Descriptor:
    def __init__(self):
        self.previous = self.background = None
        self.summary = Summary()

    def push(self, bgr):
        # Receive NEW native BGR observations at frames 3, 6, 9, ...
        if bgr.shape != (680, 920, 3) or bgr.dtype != np.uint8:
            raise ValueError("Expected native 920 x 680 BGR")
        im = cv2.cvtColor(cv2.resize(bgr, (230, 170), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        if self.previous is None:
            self.previous = im
            self.background = im.astype(np.float32)
        tile = motion_tile(self.previous, self.background, im)
        cv2.accumulateWeighted(im, self.background, 0.025)
        self.previous = im
        return self.summary.push(tile)


def targets(frames, intervals):
    """One training target per tick. Retain short and overlapping events."""
    t = np.asarray(frames)
    active = np.zeros(t.shape, np.int32)
    for first, last in intervals:
        active[(t >= first) & (t <= min(last, first + 29))] = 1
    return active


def fit(features, labels):
    """Concatenate training streams in fixed order before fitting."""
    cv2.setNumThreads(1)
    cv2.setRNGSeed(SEED)
    rt = cv2.ml.RTrees_create()
    rt.setMaxDepth(10)
    rt.setMinSampleCount(14)
    rt.setActiveVarCount(0)
    rt.setTermCriteria((cv2.TERM_CRITERIA_MAX_ITER, TREES, 0))
    x = np.ascontiguousarray(features, dtype=np.float32)
    y = np.ascontiguousarray(labels, dtype=np.int32)
    if x.ndim != 2 or x.shape[1] != 48 or y.shape != (len(x),) or set(np.unique(y)) != {0, 1}:
        raise ValueError("Training requires 48 features per tick and both binary classes")
    if not rt.train(x, cv2.ml.ROW_SAMPLE, y):
        raise RuntimeError("Could not fit development model")
    return rt


def votes(model, features):
    counts = model.getVotes(np.ascontiguousarray(features, dtype=np.float32), 0)
    if tuple(counts[0]) != (0, 1) or not np.all(counts[1:].sum(1) == TREES):
        raise ValueError("Unexpected classifier votes")
    return counts[1:, 1]


class Trigger:
    """Each session starts cold. A CPU veto never changes future candidate times."""

    def __init__(self, cap=DEFAULT_CAP):
        self.recent = deque(maxlen=3)
        self.last = 0
        self.frame = 0
        self.dropped = 0
        self.sent = deque()
        self.cap = cap  # None means unlimited, for a development ceiling.

    def push(self, count):
        self.frame += 3
        self.recent.append(int(count))
        if (
            self.frame < 18
            or min(self.recent) < GATE_VOTES
            or (self.last and self.frame - self.last < 30)
        ):
            return None
        # A sustained score may create a duplicate exactly one second later.
        self.last = self.frame
        while self.sent and self.frame - self.sent[0] >= 1800:
            self.sent.popleft()
        if self.cap is not None and len(self.sent) >= self.cap:
            self.dropped += 1
            return None
        self.sent.append(self.frame)
        a, b, c = self.recent
        return Alert(self.frame, b + c >= STRICT_VOTES, (a, b, c))


class Detector:
    """Call push once for each 10 Hz observation. No look-ahead or backdating."""

    def __init__(self, model, cap=DEFAULT_CAP):
        self.model = model
        self.descriptor = Descriptor()
        self.trigger = Trigger(cap)

    def push(self, frame_number, bgr):
        if frame_number != self.trigger.frame + 3:
            raise ValueError("Expected every third source frame in order, starting at 3")
        row = self.descriptor.push(bgr)
        return self.trigger.push(votes(self.model, row[None, :])[0])
