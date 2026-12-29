"""Fast inspection checks. Byte-level tests run when the local build is available."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

if __package__:
    from . import run
else:
    import run


class RecipeTests(unittest.TestCase):
    def test_both_views_preserve_the_physical_orientation(self):
        self.assertEqual(run.geometry("front")["target_px"], {"A": [352, 168], "B": [353, 360]})
        self.assertEqual(run.geometry("side")["target_px"], {"A": [359, 170], "B": [359, 353]})
        for name in run.CAMERAS:
            view = run.geometry(name)
            targets, markers = view["target_px"], view["marker_px"]
            self.assertLess(targets["A"][1], targets["B"][1])
            self.assertLess(markers["A"][1], markers["B"][1])
            for tag in "AB":
                self.assertGreater(markers[tag][0], targets[tag][0])
                self.assertGreater(markers[tag][1], targets[tag][1])

    def test_balanced_cases_and_withholding(self):
        for camera in run.CAMERAS:
            self.assertCountEqual(
                [slot for view, slot in run.CASES.values() if camera == view and slot], ["A", "B"]
            )
        self.assertEqual(run.expected(run.CASES["blocked"][1]), {"A": "unknown", "B": "unknown"})

    def test_only_shelf_inputs(self):
        pins = run.asset_pins()
        self.assertEqual(len(pins), 22)
        self.assertTrue(all(name.endswith((".png", ".ttf")) for name in pins))

    def test_only_source_digest_ignores_line_endings(self):
        run.WORK.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=run.WORK) as folder:
            path = Path(folder) / "sample.py"
            path.write_bytes(b"x = 2\n")
            digest = run.sha256(path)
            path.write_bytes(b"x = 2\r\n")
            self.assertEqual(run.source_sha256(path), digest)
            self.assertNotEqual(run.sha256(path), digest)


class RenderTests(unittest.TestCase):
    def setUp(self):
        run.WORK.mkdir(parents=True, exist_ok=True)
        scratch = tempfile.TemporaryDirectory(dir=run.WORK)
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.source = run.default_input()
        self.record = run.verify(self.source)
        for entry in self.record["views"].values():
            shutil.copyfile(self.source / entry["file"], self.folder / entry["file"])

    def test_cannot_assert_occupancy_behind_sign(self):
        self.record["views"]["blocked"]["expected"] = run.expected("B")
        (self.folder / "manifest.json").write_text(json.dumps(self.record), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "mismatch"):
            run.verify(self.folder)

    def swap_and_rehash(self, a, b):
        for source, dest in [(a, b), (b, a)]:
            shutil.copyfile(self.source / f"{source}.webp", self.folder / f"{dest}.webp")
        data = run.manifest(self.folder, self.record["render"]["blender"])
        (self.folder / "manifest.json").write_text(json.dumps(data), encoding="utf-8")

    def test_rehashed_swapped_positions_are_still_rejected(self):
        self.swap_and_rehash("front-a", "front-b")
        with self.assertRaisesRegex(ValueError, "Unexpected pixels"):
            run.verify(self.folder)

    def test_rehashed_swapped_cameras_are_still_rejected(self):
        self.swap_and_rehash("front-a", "side-a")
        with self.assertRaisesRegex(ValueError, "Missing printed marker"):
            run.verify(self.folder)


if __name__ == "__main__":
    unittest.main()
