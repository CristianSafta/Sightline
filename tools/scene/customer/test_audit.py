"""Offline replay and sensitivity checks for the published can animation."""

import copy
import json
import unittest

if __package__:
    from . import audit
else:
    import audit


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(audit.normalized(audit.HERE / "audit.json"))

    def test_published(self):
        verified = audit.verify()
        self.assertEqual((verified["pupil_rays"], verified["unique_poses"]), (544, 149))
        overlap = verified["projected_hand_overlap"]["by_film_frame"]
        self.assertGreater(overlap["55"]["A"], overlap["68"]["A"])
        self.assertGreater(verified["hand_gap_mm_through_approach"]["A"], 50)

    def test_seam(self):
        altered = copy.deepcopy(self.record)
        altered["order"]["lookB"][-1] = altered["order"]["lookB"][12]
        self.assertRaisesRegex(ValueError, "frame composition", audit.check, altered)

    def test_sightline(self):
        altered = copy.deepcopy(self.record)
        pose = altered["poses"][altered["order"]["lookA"][12]]
        pose["eyes"]["REye"]["ray"][0] = 1
        self.assertRaisesRegex(ValueError, "Ray missed", audit.check, altered)

    def test_grip(self):
        altered = copy.deepcopy(self.record)
        pose = altered["poses"][altered["order"]["reachA"][56]]
        pose["drinks"]["A"]["offset"][0] += 0.005
        self.assertRaisesRegex(ValueError, "Hand slipped", audit.check, altered)

    def test_grip_surface(self):
        altered = copy.deepcopy(self.record)
        pose = altered["poses"][altered["order"]["reachA"][56]]
        pose["drinks"]["A"]["gap_mm"][-1] = 0.1
        self.assertRaisesRegex(ValueError, "Unexpected physical event", audit.check, altered)

    def test_rgb_digest(self):
        altered = copy.deepcopy(self.record)
        altered["poses"][0]["rgb_sha256"] = "0" * 64
        self.assertRaisesRegex(ValueError, "frame composition", audit.check, altered)

    def test_control(self):
        altered = copy.deepcopy(self.record)
        altered["events"]["cases"]["approachA"]["A"]["closed_grip"] = [[67, 136]]
        self.assertRaisesRegex(ValueError, "Recorded events", audit.check, altered)


if __name__ == "__main__":
    unittest.main()
