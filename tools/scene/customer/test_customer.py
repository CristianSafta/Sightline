"""Offline checks for deterministic, crossed looks and reaches."""

import math
import sys
import unittest
from collections import Counter
from hashlib import sha256
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "transfer")]

import motion  # noqa: E402
import projection  # noqa: E402
import timing as t  # noqa: E402
from audit import sidewall  # noqa: E402
from events import branches  # noqa: E402
from pairing import video_digests  # noqa: E402


class Visit(unittest.TestCase):
    def test_projected_fraction_uses_the_can_denominator(self):
        can = (4.0, 1.0, 7.0, 5.0)
        self.assertEqual(projection.fraction((0, 0, 4, 4), can), 0)
        self.assertEqual(projection.fraction((3, 0, 8, 6), can), 1)
        self.assertEqual(projection.fraction((5, 2, 8, 4), can), 1 / 3)
        self.assertRaises(ValueError, projection.fraction, (0, 0, 0, 1), can)

    def test_analytic_sightline(self):
        # Turn a face normal toward the observer. Its distance to the centre
        # is the apothem of the regular 40-gon at the label height.
        spin = -math.degrees(0.25 + math.pi / 40)
        origin = (0.40, 0.0, 0.107)
        can = (0, 0, 0)
        hit = sidewall(origin, (-1, 0, 0), can, spin)
        self.assertAlmostEqual(hit[0], 0.0305 * math.cos(math.pi / 40), places=10)
        self.assertEqual(hit[1:], (0, 0.107))
        for ray in ((0, 1, 0), (1, 0, 0), (-1, 1, 0)):
            self.assertRaises(ValueError, sidewall, origin, ray, can, spin)

    def test_duration_and_condition_names(self):
        self.assertEqual(t.PREFIX + t.TAIL, 7 * t.FPS)
        self.assertEqual(t.FPS, 24)
        self.assertEqual(t.DRINKS, {"A": "Berry", "B": "Apple"})
        self.assertEqual(
            set(t.controls()), {"idle", "reachA", "reachB", "gripA", "gripB", "approachA", "approachB"}
        )
        for key, paths in t.controls().items():
            self.assertEqual(len(paths), 132, key)
            for section, num in t.branch(key):
                self.assertTrue(0 <= num < t.SECTIONS[section])

    def test_equal_margins_unequal_pairs(self):
        same = (("A", "A"), ("B", "B"))
        crossed = (("A", "B"), ("B", "A"))
        self.assertFalse(set(same).intersection(crossed))

        def collect(runs):
            return [
                Counter(p for x, y in runs for p in group(x, y))
                for group in (
                    lambda x, y: [t.file("look" + x, i) for i in range(t.PREFIX)],
                    lambda x, y: t.controls()["reach" + y],
                )
            ]

        self.assertEqual(collect(same), collect(crossed))

    def test_visible_opening_then_neutral_seam(self):
        for slot in t.SLOTS:
            for i in range(24):
                cue = t.segment("look" + slot, i)
                self.assertEqual((cue["weight"], cue["blink"], cue["step"]), (1, 0, 0))
                self.assertEqual(cue["slot"], slot)
            references = [t.segment("look" + slot, 35)]
            references.extend(t.segment(*t.branch(k)[i]) for k in t.controls() for i in [0, -1])
            for ref in references:
                self.assertEqual((ref["weight"], ref["blink"], ref["step"], ref["drift"]), (0, 0, 0, 0))

    def test_full_and_truncated_paths(self):
        for slot in t.SLOTS:
            base = t.branch("reach" + slot)
            for mode, limit in (("reach", 56), ("grip", 35), ("approach", 19)):
                path = t.branch(mode + slot)
                self.assertEqual(path[: limit + 1], base[: limit + 1])
                self.assertEqual(path, path[::-1])
                self.assertEqual(max(i for _, i in path), limit)
                if mode == "reach":
                    self.assertEqual(
                        [t.segment("reach" + slot, i) for i in range(t.TAIL)],
                        [t.segment(n, f) for n, f in path],
                    )
                else:
                    for _, step in path:
                        pos = motion.sample(step, slot + slot)
                        self.assertEqual(pos["lift"], 0)
                        self.assertEqual(pos["out"], 0)
                        self.assertGreaterEqual(pos["openness"], 0 if mode == "grip" else 0.79)
        self.assertTrue(all(t.segment(*item)["step"] == 0 for item in t.branch("idle")))

    def test_motion(self):
        for s in t.SLOTS:
            path = [motion.sample(i, s + s) for _, i in t.branch("reach" + s)]

            def times(rule, path=path):
                return [t.PREFIX + i for i, p in enumerate(path) if rule(p)]

            self.assertEqual(times(lambda p: p["openness"] == 0), list(range(67, 137)))
            self.assertEqual(times(lambda p: p["lift"] > 0), list(range(72, 132)))
            self.assertEqual(times(lambda p: p["out"] == 1), list(range(92, 112)))
            self.assertEqual(times(lambda p: p["can"][1] - 0.0305 > 0.0467), list(range(88, 116)))
            self.assertTrue(math.isclose(path[0]["can"][1], -0.046))

    def test_bad_frames(self):
        for section, i in (("reachA", 132), ("lookB", 36), ("other", 0), ("lookA", -1)):
            self.assertRaises(ValueError, t.segment, section, i)
            self.assertRaises(ValueError, t.file, section, i)
        self.assertRaises(ValueError, t.branch, "pickupC")

    def test_intervals_observe_the_seat(self):
        frames = {}
        for name, n in t.SECTIONS.items():
            for i in range(n):
                command = t.segment(name, i)
                drinks = {}
                for k in t.SLOTS:
                    step = command["step"] if k == command["slot"] else 0
                    p = motion.sample(step, k * 2)
                    drinks[k] = dict(
                        grip=p["openness"] == 0,
                        surface_gaps_mm={i: 0.008 if p["openness"] == 0 else 5 for i in range(6)},
                        position_m=p["can"].tolist(),
                        back_m=float(p["can"][1] - 0.0305),
                        seat_intersections=[] if p["lift"] else ["Seat " + k],
                    )
                frames[t.file(name, i)] = dict(drinks=drinks)
        cases = branches(dict(frames=frames))["cases"]
        for slot in t.SLOTS:
            self.assertEqual(cases["reach" + slot][slot]["fully_clear"], [[88, 115]])
            self.assertEqual(cases["grip" + slot][slot]["closed_grip"], [[67, 136]])
            self.assertEqual(cases["grip" + slot][slot]["off_seat"], [])
            self.assertTrue(all(not times for times in cases["idle"][slot].values()))
            self.assertTrue(all(not times for times in cases["approach" + slot][slot].values()))
        frames[t.file("reachA", 56)]["drinks"]["A"]["back_m"] = 0.045
        self.assertEqual(
            branches(dict(frames=frames))["cases"]["reachA"]["A"]["fully_clear"], [[88, 91], [112, 115]]
        )
        # The command is still closed. Losing one of six contact samples
        # must remove the corresponding frames from the measured grip.
        frames[t.file("reachA", 56)]["drinks"]["A"]["surface_gaps_mm"][0] = 0.1
        self.assertEqual(
            branches(dict(frames=frames))["cases"]["reachA"]["A"]["closed_grip"],
            [[67, 91], [112, 136]],
        )

    def test_changed_neutral_frame(self):
        record = {}
        for name, n in t.SECTIONS.items():
            for i in range(n):
                key = t.file(name, i)
                pose = t.segment(name, i)
                token = key if pose["weight"] else "neutral"
                record[key] = {"sha256": sha256(token.encode()).hexdigest()}
        self.assertEqual(len(set(video_digests(dict(files=record)).values())), 4)
        record[t.file("lookB", 35)]["sha256"] = "0" * 64
        self.assertRaisesRegex(ValueError, "Join changed", video_digests, dict(files=record))


if __name__ == "__main__":
    unittest.main()
