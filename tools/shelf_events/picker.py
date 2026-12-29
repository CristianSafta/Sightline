"""Exploratory shelf review picker. No files, annotations, network calls or training.

Input is one whole recording at native frames 3, 6, ... floor(N/3)*3.
The caller supplies a pre-existing development forest. Nothing here measures
actual item transfers, eye location, detection accuracy or live latency.
"""

from bisect import bisect_left
from dataclasses import dataclass
from itertools import groupby

import cv2
import numpy as np

from tools.merl import stream_trigger as st


def gray_tick(bgr):
    if bgr.dtype != np.uint8 or bgr.shape != (680, 920, 3):
        raise ValueError("Expected one native MERL BGR image.")
    return cv2.cvtColor(cv2.resize(bgr, (230, 170), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)


def features(gray):
    """Recompute flow and temporal features in the supplied order."""
    if gray.dtype != np.uint8 or gray.ndim != 3 or gray.shape[1:] != (170, 230) or len(gray) < 1:
        raise ValueError("Expected a nonempty T x 170 x 230 uint8 stack.")
    previous = gray[0]
    background = previous.astype(np.float32)
    summary = st.Summary()
    rows = []
    for current in gray:
        tile = st.motion_tile(previous, background, current)
        cv2.accumulateWeighted(current, background, 0.025)
        previous = current
        rows.append(summary.push(tile))
    return np.stack(rows)


def triggers(counts, *, reverse=False, strict=False):
    """Use the existing 10 Hz gate and map each alert back to 1-based 30 Hz source time."""
    timer = st.Trigger()
    alerts = []
    for vote in counts:
        if not 0 <= vote <= st.TREES:
            raise ValueError("Invalid vote.")
        alert = timer.push(vote)
        if alert and (alert.strict or not strict):
            # Reversing the sampled array maps input 3 to original 3T, not N-2.
            alerts.append(3 * (len(counts) + 1) - alert.frame if reverse else alert.frame)
    return sorted(alerts), timer.dropped


@dataclass(frozen=True)
class Proposal:
    cue: int
    picked: tuple[int, ...]
    backward: int | None
    clipped: bool


def distinct(ideal, n_frames):
    if n_frames < 5 or len(ideal) != 5 or list(ideal) != sorted(ideal):
        raise ValueError("Expected 5 chronological targets in a recording of at least 5 frames.")
    result = []
    for i, target in enumerate(ideal):
        low = 1 if not result else result[-1] + 1
        result.append(max(low, min(n_frames - 4 + i, target)))
    return tuple(result)


def bracket(forward, backward, n_frames, *, fallback=30):
    """One suggestion per forward cue, including failures with fixed-offset fallback.

    All input and output times are integer native (1-based 30 Hz) frames.
    Call with an empty backward list for the fixed-offset control.
    """
    for seq in (forward, backward):
        if list(seq) != sorted(set(seq)) or any(not 1 <= t <= n_frames for t in seq):
            raise ValueError("Expected distinct increasing in-range event times.")
    proposals = []
    for i, f in enumerate(forward):
        stop = forward[i + 1] if i + 1 < len(forward) else n_frames + 1
        j = bisect_left(backward, f + 9)
        b = backward[j] if j < len(backward) and backward[j] < stop and backward[j] <= f + 450 else None
        stop_sample = f + fallback if b is None else b
        ideal = (f - 30, f, (f + stop_sample) // 2, stop_sample, stop_sample + 30)
        picked = distinct(ideal, n_frames)
        proposals.append(Proposal(f, picked, b, ideal != picked))
    return proposals


def specialist_packets(classes, n_frames):
    """Offline comparator using the existing 0.4 s public model output clock.

    Pass one class per chunk in order for one session. None breaks a run.
    Represent chunk j by native frame 12*j+13, inside all eight timing maps.
    No ground-truth activity may be used as input. No gap bridging.
    """
    runs = []
    for name, group in groupby(enumerate(classes), lambda v: v[1]):
        if name not in (None, "reach", "withdraw", "inside", "shelf", "product", "other"):
            raise ValueError("Unexpected model output.")
        centers = [12 * j + 13 for j, _ in group]
        if centers[-1] > n_frames:
            raise ValueError("A model frame lies outside the recording.")
        runs.append((name, centers[0], centers[-1]))
    out = []
    for i, (name, start, end) in enumerate(runs):
        if name != "reach" or i + 1 >= len(runs):
            continue
        pause = runs[i + 1][0] == "inside"
        k = i + 1 + int(pause)
        if k >= len(runs) or runs[k][0] != "withdraw":
            continue
        _, left, right = runs[k]
        if right - start > 450:
            continue
        # The edge midway between adjacent chunk centers estimates an interval boundary.
        ideal = (
            start - 6 - 15,
            (start + end) // 2,
            (end + left) // 2,
            (left + right) // 2,
            right + 6 + 15,
        )
        picked = distinct(ideal, n_frames)
        out.append(Proposal((start + end) // 2, picked, None, picked != ideal))
    return out


def from_pair(f, b, n_frames, *, lead=30, tail=30):
    """The two cues are interior views. The central point need not show a pause."""
    if not 1 <= f < b <= n_frames:
        raise ValueError("Expected a pair of ordered cues")
    ideal = (f - lead, f, (f + b) // 2, b, b + tail)
    picked = distinct(ideal, n_frames)
    return Proposal(f, picked, b, ideal != picked)


def even(item):
    first, *_, last = item.picked
    return Proposal(
        item.cue,
        tuple(first + ((last - first) * i + 2) // 4 for i in range(5)),
        item.backward,
        item.clipped,
    )


def padded(item, n_frames, lead=30, tail=30):
    b = item.cue + 30 if item.backward is None else item.backward
    ideal = (item.cue - lead, item.cue, (item.cue + b) // 2, b, b + tail)
    picked = distinct(ideal, n_frames)
    return Proposal(item.cue, picked, item.backward, ideal != picked)
