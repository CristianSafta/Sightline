"""Alternate aborted reaches for ShopBench. Keep the original v1 episodes reproducible."""

from math import sin

import numpy as np

from tools.scene.transfer.motion import opening

from .director import STORIES, Visit, seat

SCENARIOS = {k for k, actions in STORIES.items() if any(a == "short" for a, _ in actions)}


def smooth(t):
    x = min(1.0, max(0.0, t))
    return x**3 * (10 - 15 * x + 6 * x**2)


class ReachVisit(Visit):
    def pose(self, f):
        pose = super().pose(f)
        a = next((a for a in self.actions if a.kind == "short" and a.start < f < a.end), None)
        if a is None:
            return pose

        # Interrupt the hand before it could close. A brief soft reversal spans
        # the original hesitation. The arm never sits frozen at the apex.
        phase = self.phase + a.start * 0.135
        variation = sin(phase)
        peak = a.close + (a.release - a.close) * (0.23 + 0.08 * variation)
        start = a.start + 0.16 * max(0, a.close - a.start - 11)
        span = peak - start if f <= peak else a.end - peak
        t = (f - peak) / span
        reach = (1 - smooth(abs(t))) * (1 - 0.23 * t * t)
        open_hand = smooth((f - start) / (peak - start) * 1.32) * (
            1 - smooth((f - peak) / (a.end - peak) * 1.33)
        )
        load = (
            0.61 * smooth((f - a.start) / (peak - a.start)) * (1 - smooth((f - peak) / (a.end - peak)))
        )

        # Move the wrist directly toward a pre-grasp pose. Larger rigs have a
        # longer forearm and require less shoulder rotation at the high shelf.
        tall = self.rig.startswith("Male")
        lower = a.row
        rest = self.rest_wrist(f)
        goal = seat(lower) + [
            (0.003 if lower else -0.018 - 0.019 * tall) + 0.006 * variation,
            0.232 + 0.013 * sin(phase * 2.1) + 0.005 * tall + 0.022 * lower,
            (0.029 if lower else -0.011) + 0.005 * variation,
        ]
        # Leave the fingers slightly curled and the thumb opposed, without
        # wrapping the fingers around an imaginary cylinder.
        relaxed = opening(1.0)
        relaxed[9:] *= 1.6
        extended = relaxed.copy()
        extended[2:9] = [-3, -4, 24, 0, -10, -2, -5]
        extended[9:] = np.array([2, 5, 4, 3, 6, 5, 5, 9, 6, 6, 13, 8]) * (1 + 0.13 * variation)
        curl = relaxed + (extended - relaxed) * open_hand

        arc = 4 * reach * (1 - reach)
        wrist = rest + (goal - rest) * reach
        wrist[0] -= arc * a.arc * (0.52 if f < peak else 0.15)
        wrist[2] += arc * (0.012 if f < peak else -0.012)
        wrist[1] -= 0.006 * reach * sin(3.1 * t)
        yaw = (5.0 - 3 * tall if lower else -1.5 - 10 * tall) + 2.4 * variation
        pitch = (12.0 - 3 * tall if lower else 24.5) + 2.5 * variation
        pose.update(
            wrist=wrist,
            angle=20 + (yaw - 20) * reach,
            pole=40 + (17 - 6 * lower + 2.5 * variation) * reach,
            extension=(pitch * reach, -(8 + 8 * lower) * open_hand, 3.6 * open_hand),
            params=curl,
            effort=load,
        )
        return pose
