"""Small motion and reference checks. No model, video files or Blender needed."""

import unittest

import reference
import staging as s


class MotionTests(unittest.TestCase):
    def test_branch_changes_only_after_grip(self):
        a, b = ([s.key(film, f) for f in range(s.N_FRAMES)] for film in s.FILMS)
        self.assertEqual(a[:231], b[:231])
        self.assertNotEqual(a[231], b[231])
        self.assertEqual(s.command("carry", 230), ("reachB", 35))
        self.assertEqual(s.command("release", 230), ("reachB", 35))
        self.assertEqual(s.command("carry", 287), ("reachB", 56))
        self.assertEqual(s.command("release", 287), ("reachB", 0))
        self.assertEqual(s.FORK, 231)

    def test_original_seating_and_turn(self):
        self.assertEqual(s.move(s.INSPECT, 91), s.INSPECT[0][1:])
        self.assertAlmostEqual(s.move(s.INSPECT, 139)[2], 1.4385)
        self.assertAlmostEqual(s.move(s.INSPECT, 126)[3] - s.move(s.INSPECT, 106)[3], 32.5)
        for f in range(92, 140):
            self.assertEqual(s.command("carry", f), ("reachA", 56))
        self.assertEqual(s.command("carry", 160), ("reachA", 35))
        self.assertEqual(s.command("carry", 194), ("reachA", 1))

    def test_shared_timebase(self):
        self.assertEqual(s.DURATION_MS, 12_000)
        self.assertEqual(
            [reference.ms(i) for i in s.PICKS],
            [0, 1083, 2167, 3250, 4333, 5417, 6500, 7583, 8667, 9750, 10833, 11917],
        )
        self.assertTrue(all(s.blink(i) == 0 for i in s.PICKS))

    def test_negative_control_has_no_second_lift(self):
        for film, lifted in (("carry", ["A", "B"]), ("release", ["A"])):
            events = reference.events(film)
            self.assertEqual([e["product"] for e in events if e["kind"] == "lift"], lifted)
            self.assertEqual([e["product"] for e in events if e["kind"] == "return"], ["A"])
            self.assertEqual([e["product"] for e in events if e["kind"] == "touch"], ["A", "B"])
            self.assertEqual(events[-1]["end_ms"], 12_000)

    def test_displacement_disagrees_with_control(self):
        rows = []
        for i in range(s.N_FRAMES):
            items = {}
            for slot, grip, clear, off in (
                ("A", 67 <= i < 165, 88 <= i < 144, 72 <= i < 160),
                ("B", 226 <= i < 257, False, False),
            ):
                items[slot] = dict(
                    surface_gaps_mm={"palm": 0.01 if grip else 0.1},
                    back_m=0.1 if clear else -0.01,
                    seat_intersections=[] if off else ["Seat " + slot],
                )
            rows.append(dict(drinks=items))
        self.assertEqual(reference.evidence("release", rows), reference.evidence("release"))
        rows[245]["drinks"]["B"]["seat_intersections"] = []
        with self.assertRaisesRegex(ValueError, "off_seat"):
            reference.evidence("release", rows)


if __name__ == "__main__":
    unittest.main()
