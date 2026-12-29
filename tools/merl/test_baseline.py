"""Only synthetic reference decisions are ever queried in these tests."""

import unittest
from unittest.mock import patch

from tools.merl import baseline as b


class MappingChecks(unittest.TestCase):
    def setUp(self):
        # Five isolated events intentionally occupy out-of-order columns.
        self.order = (3, 5, 0, 4, 2)
        self.rows = [tuple(1.0 if col == active else 0.0 for col in range(6)) for active in self.order]
        self.events = [[(6 * i - 1, 6 * i - 1, 1.0)] for i in range(5)]

    def test_permutation_and_background(self):
        labels, rules = b._assignment(self.rows, self.events)
        self.assertEqual(labels, ("inside", "other", "shelf", "reach", "product", "withdraw"))
        self.assertEqual(rules, ((-1, False),))

    def test_inclusive_maximum(self):
        # This second detection only passes if the end chunk is included.
        self.events[2].append((-1, 11, 1.0))
        b._assignment(self.rows, self.events)

    def test_literal_file_indices(self):
        events = [[(6 * i + 1, 6 * i + 6, 1.0)] for i in range(5)]
        labels, rules = b._assignment(self.rows, events)
        self.assertEqual(labels[1], "other")
        self.assertIn((1, False), rules)

    def test_no_outlier_trimming_or_relative_tolerance(self):
        self.events[0].append((-1, -1, 1.0 - 1.9e-5))
        b._assignment(self.rows, self.events)
        self.events[0].append((-1, -1, 1.0 - 2.1e-5))
        with self.assertRaises(b.ReferenceError):
            b._assignment(self.rows, self.events)

    def test_nonunique_is_rejected(self):
        with self.assertRaises(b.ReferenceError):
            b._assignment([(1.0,) * 6] * 5, self.events)

    def test_noninjective_is_rejected(self):
        self.events[1] = self.events[0]
        with self.assertRaises(b.ReferenceError):
            b._assignment(self.rows, self.events)

    def test_bad_anchors_are_rejected(self):
        for interval in [(-1, -2, 1.0), (-1, 29, 1.0), (5, -1, 1.0)]:
            self.events[0] = [interval]
            with self.assertRaises(b.ReferenceError):
                b._assignment(self.rows, self.events)

    def test_bad_seal_is_rejected(self):
        with patch.object(b, "PLAN_SHA", "0" * 64):
            with self.assertRaises(b.ReferenceError):
                b.load_reference()

    def test_unexpected_zip_is_rejected(self):
        with self.assertRaises(b.ReferenceError):
            b.load_reference(b.HERE / "MAPPING.md")


class ClockChecks(unittest.TestCase):
    def setUp(self):
        # Fictional subjects and fabricated choices. No real release lookups.
        self.fake = b.Reference(
            {(901, 1): b.Session(1, 15), (902, 1): b.Session(3, 15)},
            [(1.0, 0.0), (0.0, 1.0), (1.0, 0.0), (1.0, 0.0)],
            ("reach", "withdraw"),
            (),
        )

    def test_nominal_and_robust_regions(self):
        for f in range(1, 40):
            p = self.fake.predict(901, 1, f)
            self.assertEqual(len({v.phase for v in p.variants}), 8)
            self.assertEqual(p.variants[0].phase, "a1_b1_floor")
            self.assertEqual(p.length_compatible, None)
            self.assertEqual(p.covered, 7 <= f <= 30)
            self.assertEqual(p.row, (1 if f <= 18 else 2) if p.covered else None)
            expected = "reach" if 10 <= f <= 17 else "withdraw" if 22 <= f <= 29 else None
            self.assertEqual(p.robust_label, expected)

    def test_different_rows_same_class_are_ambiguous(self):
        p = self.fake.predict(902, 1, 18)
        self.assertEqual(p.possible_rows, (3, 4))
        self.assertTrue(p.ambiguous)
        self.assertTrue(p.all_covered)
        self.assertIsNone(p.robust_label)

    def test_session_boundary_never_clamps_or_spills(self):
        self.assertEqual(self.fake.predict(902, 1, 13).row, 3)
        self.assertEqual(self.fake.predict(902, 1, 6).possible_rows, (3,))
        self.assertEqual(self.fake.predict(902, 1, 1).possible_rows, ())
        # a=0, b=2, floor still refers to the last thumbnail at f=33.
        self.assertEqual(self.fake.predict(901, 1, 33).possible_rows, (2,))
        self.assertEqual(self.fake.predict(901, 1, 34).possible_rows, ())
        self.assertIsNone(self.fake.predict(901, 1, 6).label)

    def test_lengths(self):
        too_short = self.fake.predict(901, 1, 13, frame_count=28)
        self.assertFalse(too_short.length_compatible)
        self.assertFalse(too_short.covered)
        self.assertEqual(too_short.length_warning, "too_short")
        partial = self.fake.predict(901, 1, 13, frame_count=29)
        self.assertTrue(partial.covered)
        self.assertFalse(partial.all_covered)
        self.assertEqual(partial.length_warning, "partial_phase_support")
        ok = self.fake.predict(901, 1, 13, frame_count=32)
        self.assertTrue(ok.length_compatible)
        self.assertEqual(ok.robust_label, "reach")
        tail = self.fake.predict(901, 1, 13, frame_count=152)
        self.assertEqual(tail.length_warning, "long_unlisted_tail")
        self.assertTrue(tail.ambiguous)
        self.assertIsNone(tail.robust_label)
        self.assertFalse(self.fake.predict(901, 1, 30, frame_count=29).covered)

    def test_tie_uses_first_and_flags_it(self):
        tied = b.Reference({(901, 1): b.Session(1, 9)}, [(0.5, 0.5)], ("inside", "shelf"), ())
        p = tied.predict(901, 1, 13)
        self.assertEqual(p.label, "inside")
        self.assertTrue(p.ambiguous)
        self.assertTrue(all(v.tied for v in p.variants))
        self.assertIsNone(p.robust_label)

    def test_invalid_inputs(self):
        for f in (0, -1, 3.0, "1", False):
            with self.assertRaises((TypeError, ValueError)):
                self.fake.predict(901, 1, f)
        with self.assertRaises(ValueError):
            self.fake.predict(901, 2, 12)


@unittest.skipUnless(b.ARCHIVE.exists(), "Optional MERL results release is absent")
class ReleaseIntegrityOnly(unittest.TestCase):
    def test_internal_consistency_without_queries(self):
        with patch.object(b.Reference, "predict", side_effect=AssertionError("no queries")):
            ref = b.load_reference()
        self.assertEqual(ref.columns, b.ACTIONS + ("other",))
        self.assertEqual(ref.conventions, ((-1, False),))
        self.assertEqual(len(ref.sessions), 28)
        self.assertEqual(ref.sessions[(27, 1)], b.Session(1, 1983))
        self.assertEqual(ref.sessions[(41, 2)], b.Session(9161, 1803))

    def test_reader_stops_at_scores(self):
        class Monitor(b._Mat):
            def matrix(self, name):
                dims, end = super().matrix(name)
                if name == b"result":
                    self.end = end
                    seen.append(self)
                return dims, end

        seen = []
        with b._verified_archive(b.ARCHIVE) as z, patch.object(b, "_Mat", Monitor):
            for i in range(1, 6):
                b._detections(z.read(f"Results/DetectedActions/{i}.mat"))
        self.assertEqual(len(seen), 5)
        self.assertTrue(all(obj.pos < obj.end for obj in seen))


if __name__ == "__main__":
    unittest.main()
