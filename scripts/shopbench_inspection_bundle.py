"""Build the v1.2 answer keys and complete offline release from verified v1.1 movies."""

import json
import shutil
from pathlib import Path

from scripts import shopbench_gallery, shopbench_score
from scripts.shopbench_reach_bundle import FULL, README, load, package_dataset, write
from scripts.shopbench_run import _sha
from tools.scene.shopbench import inspection
from tools.scene.shopbench.director import Visit
from tools.scene.shopbench.verify import require, verify

PARENT = "62ea5cf7a2331c385a091dd38561bab34e3af65b9838f44be764bb24f9464c08"
ROOT = FULL.parents[1] / "ShopBench-v1.2/shopbench"
ARCHIVE = ROOT.parents[1] / "ShopBench-v1.2.zip"

NOTES = """# ShopBench v1.2

Extract the complete folder and open index.html. The 576 movies and gaze tracks are unchanged from v1.1. Each movie has its own ground truth file. The manifest links to the parent by hash.

## Inspection

Inspect means the shopper turns a lifted drink or brings it close. The answer key is derived from product motion and body position. There is no minimum dwell time. This label describes motion and cannot establish interest or intent.

During the outward draw, require the gripped product to be visible (at least 80 pixels), move at least one package diameter toward the aisle (61 mm), and come at least one radius (30.5 mm) closer to the eye than at lift onset. The window spans the first through last qualifying frames before the return, hold or basket motion. A dedicated turn of more than 20 degrees in hand also qualifies. A continuous bring-close and turn is one event. The basis field distinguishes close, turn and both. Straightening an item in place is still adjust.

For this release every lift includes an approach. A model labeling every lift as inspection may score well. Use the turn annotation separately to study deliberate examination. Older turn-only results use v1.1. The benchmarks share video IDs and media hashes.

"""


def build():
    raw = (FULL / "manifest.json").read_bytes()
    require(_sha(raw) == PARENT, "Expected the complete v1.1 release")
    manifest = json.loads(raw)
    require(not ROOT.exists() and not ARCHIVE.exists(), "Use a new release directory")
    for folder in ("videos", "truth", "baselines"):
        (ROOT / folder).mkdir(parents=True)
    for name in ("attempts.json", "ROCKETBOX_LICENSE.txt"):
        shutil.copyfile(FULL / name, ROOT / name)
    expected = {}
    for case in manifest["cases"]:
        source = (FULL / case["truth"]).read_bytes()
        require(_sha(source) == case["truth_sha256"], "Modified v1.1 ground truth")
        ref = json.loads(source)
        visit = Visit(int(case["shopper"][1:]) - 1, case["scenario"])
        require(
            visit.id == case["id"] == ref["id"] and visit.events == ref["events"],
            "Wrong original script",
        )
        ref["inspection_rule"] = inspection.RULE
        ref["events"] = inspection.events(visit, ref["tracks"])
        write(ROOT / case["truth"], ref)
        case["truth_sha256"] = _sha((ROOT / case["truth"]).read_bytes())
        shutil.copyfile(FULL / case["video"], ROOT / case["video"])
        expected[case["video"]] = case["sha256"]
        expected[case["truth"]] = case["truth_sha256"]
    manifest.update(revision="1.2", parent=PARENT, inspection_rule=inspection.RULE)
    manifest["source"]["tools/scene/shopbench/inspection.py"] = _sha(
        Path(inspection.__file__).read_bytes()
    )
    write(ROOT / "manifest.json", manifest)
    digest = _sha((ROOT / "manifest.json").read_bytes())
    print("Verifying", digest, flush=True)
    check = verify(ROOT, decode=True)
    write(ROOT / "verified.json", check)
    print(check["events"], flush=True)
    methods = {}
    prior = load(FULL / "comparison.json")
    for method in ("gazelle", "page", "center"):
        name = f"baselines/{method}.json"
        data = load(FULL / name)
        require(data["manifest_sha256"] == PARENT, "Unexpected local predictions")
        write(ROOT / name, dict(data, manifest_sha256=digest, source_manifest_sha256=PARENT))
        methods[method] = ROOT / name
    comparison = shopbench_score.score(methods, root=ROOT)
    for method in methods:
        require(
            comparison["methods"][method]["overall"]["gaze"]
            == prior["methods"][method]["overall"]["gaze"],
            "Gaze changed",
        )
    write(ROOT / "comparison.json", comparison)
    shopbench_gallery.build(ROOT)
    notes = (
        NOTES
        + "## Scores and splits"
        + README.split("## Scores and splits")[1].replace("ShopBench-v1.1", "ShopBench-v1.2")
    )
    (ROOT / "README.md").write_bytes(notes.encode())
    package_dataset(ROOT, ARCHIVE, expected, methods)


if __name__ == "__main__":
    build()
