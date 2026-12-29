"""Check the measured geometry and prove representative changes are rejected."""

import copy
import unittest

if __package__:
    from . import glance_audit as mesh
    from . import glance_plan as plan
    from . import glance_proof as proof
else:
    import glance_audit as mesh
    import glance_plan as plan
    import glance_proof as proof

RECORD = plan.HERE / "audit.json"


class Geometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = mesh.read(RECORD)

    def setUp(self):
        self.data = copy.deepcopy(self.record)
        self.rows = self.data["rows"]
        self.first = self.rows["aisle-up-N-A"]
        self.other = self.rows["aisle-up-N-B"]

    def reject(self, message):
        self.assertRaisesRegex(ValueError, message, mesh.geometry_checks, self.data)

    def test_structure(self):
        values = mesh.geometry_checks(self.data)
        self.assertEqual(values["matched_pairs"], 18)
        self.assertEqual(values["measured_rays"], 72)
        self.assertEqual(values["views"]["aisle"]["visible_pupils_per_image"], 1)
        self.assertEqual(values["views"]["side"]["visible_pupils_per_image"], 2)

    def test_missing_pose(self):
        del self.rows["side-down-A-B"]
        self.reject("Incomplete factorial")

    def test_eye_crosses_shelf(self):
        self.first["eyes"]["REye"]["blocker"] = "shelf"
        self.reject("Blocked gaze")

    def test_eye_points_elsewhere(self):
        self.first["eyes"]["REye"]["ray"][0] = 1
        self.reject("missed")

    def test_changed_pupil_projection(self):
        self.first["eyes"]["REye"]["pupil_px"][0] += 1
        self.reject("Projected pupil")

    def test_occluded_far_pupil(self):
        self.rows["side-mid-B-A"]["eyes"]["LEye"]["front_gap_mm"] = 10
        self.reject("Occluded pupil")

    def test_wrist_drift(self):
        self.rows["side-down-A-B"]["wrist"][2] += 0.0001
        self.reject("Wrist trajectory")

    def test_contact_instead_of_approach(self):
        self.rows["aisle-mid-B-A"]["drinks"]["B"]["gap_mm"][0] = 0
        self.reject("finger distances")

    def test_skin_follows_eye(self):
        self.other["fixed"] = "0" * 64
        self.reject("non-eye geometry")

    def test_moving_camera(self):
        self.data["cameras"]["side"]["camera_m"][0] += 0.01
        self.reject("Changed camera")

    def test_tilt_counterfactual(self):
        bad = copy.deepcopy(self.first)
        bad["head_forward"] = self.rows["aisle-down-N-A"]["head_forward"]
        self.assertRaisesRegex(ValueError, "Head target", mesh.verify_head, bad, self.other, "up")

    def test_wrong_source(self):
        self.data["spec"]["source"]["glance/worker.py"] = "0" * 64
        self.reject("Different rig")


class Photographs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = mesh.read(RECORD)

    def setUp(self):
        self.data = copy.deepcopy(self.record)

    def reject(self, message):
        self.assertRaisesRegex(ValueError, message, proof.verify, self.data)

    def test_publication(self):
        report = proof.examine(RECORD)
        self.assertEqual(report["distinct_pupil_rays"], 12)
        self.assertEqual(report["single_images"], 36)

    def test_duplicated_pixels(self):
        rows = self.data["rows"]
        rows["side-up-N-B"]["rgb_sha256"] = rows["side-up-N-A"]["rgb_sha256"]
        self.reject("Duplicate")

    def test_missing_pair(self):
        del self.data["pairs"]["side-down-B"]
        self.reject("Missing pair")

    def test_expanded_eye_window(self):
        self.data["pairs"]["side-down-B"]["eye_box_px"][0] -= 1
        self.reject("eye region")

    def test_impossible_local_difference(self):
        self.data["pairs"]["aisle-up-N"]["eye_changed_ge12_px"] = 1280 * 720
        self.reject("pixel counts")

    def test_changed_pixel_measurement(self):
        item = self.data["pairs"]["aisle-mid-B"]["can_mae"]
        item["A"] += 0.00001
        self.reject("summary")

    def test_summary(self):
        self.data["summary"]["measured_rays"] += 2
        self.reject("summary")


if __name__ == "__main__":
    unittest.main()
