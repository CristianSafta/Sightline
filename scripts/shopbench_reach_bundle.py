"""Package the complete corrected movies with ground truth and local gaze overlays."""

import hashlib
import json
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from scripts import shopbench_gallery, shopbench_score
from scripts import shopbench_reach_astra as rerun
from scripts.shopbench_run import _sha, select_cases
from tools.scene.shopbench.director import DATA
from tools.scene.shopbench.reach_paths import BASE, DEV, FULL
from tools.scene.shopbench.verify import require

ARCHIVE = FULL.parents[1] / "ShopBench-v1.1.zip"
README = """# ShopBench v1.1

Extract the whole folder and open index.html in Chrome or Edge. This is an independent dataset. Keep the original v1 folder intact to replay v1 results. All 576 silent movies have a separate JSON answer file in truth. Inputs are the MP4 and playback clock alone.

## What changed

The hand now extends toward the drink with a straighter wrist and open fingers, slows, then withdraws without forming a grip. The change covers 240 stopped reaches in 168 videos. The other 408 movies and their references are byte-identical to v1. The manifest uses the v1 schema with revision 1.1 and the parent manifest hash. Video identifiers stay stable for pairing. Use the movie and manifest hashes to distinguish versions.

Select stop short or try d6c901f84def for an upper shelf, 934fcdd701e6 for a lower shelf, dd0f55e951a1 for a switch or 806e994d067f for repeated attempts before a lift and return. Each entry in attempts.json records the zero-based frame of closest approach, a conservative lower bound on clearance in millimetres and the forearm-to-palm angle in degrees at that frame. The reach labels and camera are unchanged.

## Scores and splits

The six development shoppers contribute 144 visits. The three baselines contain fresh 12-sample readings for all 42 changed development movies and the original readings for the 102 identical movies. Each baseline includes both run identities and the source of each prediction. Only these development visits have overlays. The 432 visits from 18 other shoppers remain held out. The gaze tracks are generated directions. They cannot establish real human interest or intent.

Keep the movies, labels, baselines and gallery together. From a Sightline checkout, supply the extracted folder as the data root. For example, with the folder under output/ShopBench-v1.1, run the following commands.

```sh
python -m tools.scene.shopbench.verify --root output/ShopBench-v1.1/shopbench --decode
python -m scripts.shopbench_score gazelle=output/ShopBench-v1.1/shopbench/baselines/gazelle.json page=output/ShopBench-v1.1/shopbench/baselines/page.json center=output/ShopBench-v1.1/shopbench/baselines/center.json --root output/ShopBench-v1.1/shopbench --split dev --output output/shopbench/reach/replay.json
```

The adult characters use [Microsoft Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox) assets under the [MIT license](ROCKETBOX_LICENSE.txt). The project supplies the shelf and drink artwork.
"""


def load(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.write_bytes((json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n").encode())


def baselines(rows, full_hash):
    folder = FULL / "baselines"
    folder.mkdir(exist_ok=True)
    outputs = {}
    for method in ("gazelle", "page", "center"):
        old = load(DATA / "baselines" / (method + ".json"))
        original = old.pop("cases")
        runs = rerun.ROOT / "local" / method
        meta = load(runs / "_run.json")
        require(
            meta["manifest_sha256"] == rerun.SOURCE and old["manifest_sha256"] == BASE, "Wrong baselines"
        )
        require(meta["runner_sha256"] == old["runner_sha256"], "Runner changed")
        cases = {}
        for case in rows:
            cid = case["id"]
            first = original[cid]
            if case["sha256"] == first["sha256"]:
                cases[cid] = dict(first, source="original")
                continue
            file = cid + ".json"
            status = load(runs / "_status" / file)
            raw = (runs / file).read_bytes()
            require(
                status["state"] == "complete"
                and case["sha256"] == status["sha256"]
                and _sha(raw) == status["prediction_sha256"],
                "Wrong revision or incomplete run",
            )
            reading = shopbench_score._reading(raw, case)
            require(reading.model == first["reading"]["model"], "Model changed")
            cases[cid] = dict(
                sha256=case["sha256"],
                source="corrected",
                normalized_sha256=status["normalized_sha256"],
                reading=json.loads(raw),
            )
        require(sum(e["source"] == "corrected" for e in cases.values()) == 42, "Wrong changed subset")
        outputs[method] = folder / (method + ".json")
        write(
            outputs[method],
            dict(
                version=1,
                variant=method,
                split="dev",
                manifest_sha256=full_hash,
                runs=dict(original=old, corrected=meta),
                cases=cases,
            ),
        )
    return outputs


def build():
    rows = load(FULL / "manifest.json")["cases"]
    full_hash = _sha((FULL / "manifest.json").read_bytes())
    verified = load(FULL / "verified.json")
    require(verified["manifest_sha256"] == full_hash and verified["decoded"], "Verify movies first")
    require(
        _sha((DATA / "manifest.json").read_bytes()) == BASE
        and _sha((DEV / "manifest.json").read_bytes()) == rerun.SOURCE,
        "Different source",
    )
    old = {r["id"]: r for r in load(DATA / "manifest.json")["cases"]}
    expected = {}
    for row in rows:
        for sub, digest in (("video", "sha256"), ("truth", "truth_sha256")):
            expected[row[sub]] = row[digest]
    require(len(rows) == 576 and sum(r == old[r["id"]] for r in rows) == 408, "Wrong changed movies")
    methods = baselines(select_cases(rows), full_hash)
    report = shopbench_score.score(methods, root=FULL)
    write(FULL / "comparison.json", report)
    for method, detail in report["methods"].items():
        g = detail["overall"]["gaze"]
        print(method, g["hits"], g["eligible"], flush=True)
    shopbench_gallery.build(FULL)
    (FULL / "README.md").write_bytes(README.encode())
    package_dataset(FULL, ARCHIVE, expected, methods)


def package_dataset(root, archive, expected, methods):
    names = [
        *expected,
        "README.md",
        "verified.json",
        "index.html",
        "gallery.js",
        "manifest.json",
        "attempts.json",
        "comparison.json",
        "ROCKETBOX_LICENSE.txt",
    ]
    names.extend(p.relative_to(root).as_posix() for p in methods.values())
    require(
        set(names) == {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()},
        "Unexpected bundle contents",
    )
    hashes = {}
    pending = archive.with_suffix(".partial")
    with ZipFile(pending, "x") as package:
        for name in sorted(names) + ["SHA256SUMS.txt"]:
            if name == "SHA256SUMS.txt":
                blob = "".join(f"{v}  {k}\n" for k, v in hashes.items()).encode()
            else:
                blob = (root / name).read_bytes()
                hashes[name] = _sha(blob)
                if name in expected:
                    require(expected[name] == hashes[name], "Input bytes changed")
            info = ZipInfo("shopbench/" + name, (2026, 12, 31, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            package.writestr(
                info, blob, compress_type=ZIP_STORED if name.endswith(".mp4") else ZIP_DEFLATED
            )
    with ZipFile(pending) as package:
        lines = package.read("shopbench/SHA256SUMS.txt").decode().splitlines()
        require(len(lines) == len(hashes) == len(package.infolist()) - 1, "Bad archive length")
        for line in lines:
            checksum, name = line.split("  ", 1)
            require(
                checksum == _sha(package.read("shopbench/" + name)) == hashes[name], "Archive mismatch"
            )
    pending.replace(archive)
    with archive.open("rb") as f:
        checksum = hashlib.file_digest(f, "sha256").hexdigest()
    archive.with_suffix(".zip.sha256").write_bytes((checksum + "  " + archive.name + "\n").encode())
    print(archive, archive.stat().st_size, checksum)


if __name__ == "__main__":
    build()
