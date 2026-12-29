"""Fast motion regression checks. No assets, renderer or output folder required."""

import unittest

import motion
import numpy as np
import validation


class TransferMotionTests(unittest.TestCase):
    def test_source_pose_reuse(self):
        order, sources = motion.poses()
        self.assertEqual(sorted(order), list(range(133)))
        self.assertEqual(order[: len(motion.ANCHORS)], list(motion.ANCHORS))
        self.assertEqual(len(set(sources.values())), 119)
        for i in order:
            k = sources[i]
            self.assertLessEqual(order.index(k), order.index(i))
            np.testing.assert_array_equal(
                motion.controls(motion.sample(i)), motion.controls(motion.sample(k))
            )

    def test_reverse_and_return_paths(self):
        routes = motion.routes()
        self.assertEqual(routes["AB"], list(range(133)))
        self.assertEqual(routes["BA"], routes["AB"][::-1])
        for route, hold in (("AA", 56), ("BB", 76)):
            self.assertEqual(routes[route], routes[route][::-1])
            self.assertEqual(routes[route][56:77], [hold] * 21)

    def test_hand_closes_before_lift_and_opens_after_seating(self):
        for route in ("AB", "BA", "AA", "BB"):
            states = [motion.sample(i, route) for i in range(motion.LAST + 1)]
            closed = [p["frame"] for p in states if p["openness"] == 0]
            lifted = [p["frame"] for p in states if p["lift"] > 0]
            self.assertEqual(validation.intervals(closed), [[31, 101]])
            self.assertEqual(validation.intervals(lifted), [[36, 96]])
            for i in closed:
                p = states[i]
                np.testing.assert_array_equal(p["params"], motion.GRIP)
                self.assertAlmostEqual(p["beta"] + p["spin"], motion.SPIN)

    def test_withdrawal_clearance_and_destination(self):
        for route in ("AB", "BA", "AA", "BB"):
            for i, tag in ((0, route[0]), (132, route[1])):
                seat = {"A": 1.432, "B": 1.242}[tag]
                np.testing.assert_allclose(motion.sample(i, route)["can"], [0.4, -0.046, seat])
            for i in range(56, 77):
                x, y, _ = motion.sample(i, route)["can"]
                self.assertAlmostEqual(x, 0.4)
                self.assertAlmostEqual(y, 0.094)
                self.assertGreater(y - 0.0305, validation.CARD_FRONT)

    def test_variant_coverage(self):
        selected = set(motion.VARIANT_FRAMES)
        self.assertEqual(len(selected), 13)
        self.assertEqual(selected, set(motion.VARIANT_ORDER))
        for route in motion.routes().values():
            self.assertLessEqual({route[i] for i in selected}, selected)

    def test_unknown_pose_rejected(self):
        for frame, route in ((-1, "AB"), (133, "BA"), (0, "AX")):
            with self.assertRaises(ValueError):
                motion.sample(frame, route)


if __name__ == "__main__":
    unittest.main()
