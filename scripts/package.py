"""Build and verify an offline reviewer bundle and a clean application archive."""

from __future__ import annotations

import argparse
import hashlib
import posixpath
import re
import subprocess
import tempfile
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from scripts.audit_release import audit
from scripts.cues import render as render_cues
from scripts.pairs import OUTPUT as PAIRS
from scripts.pairs import build as build_pairs
from scripts.showcase import OUTPUT, third_party
from scripts.site import OUTPUT as SITE
from scripts.site import build as build_site
from sightline.app import ROOT
from sightline.examples import SOURCES, sample_times
from sightline.interactions import MEDIA as INTERACTIONS
from sightline.storage import SAMPLES

RELEASE = ROOT / "release"
APP = RELEASE / "Sightline-local.zip"
REVIEW = RELEASE / "Sightline-review.zip"
PRACTICE = RELEASE / "Sightline-practice.html"
SHELF = RELEASE / "Sightline-photo-shelf.glb"
CAMERA = RELEASE / "Sightline-camera.json"
ROOT_FILES = (
    ".editorconfig",
    ".gitattributes",
    ".gitignore",
    ".prettierrc",
    ".python-version",
    "index.html",
    "package.json",
    "playwright.config.ts",
    "pnpm-lock.yaml",
    "pyproject.toml",
    "tsconfig.json",
    "uv.lock",
    "vite.config.ts",
    "README.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "PROJECT_CONTEXT.md",
    "Start Sightline.cmd",
    "public/mark.svg",
    "scripts/pairs.html",
    "scripts/pairs.css",
    "scripts/pairs.js",
    "scripts/cues.html",
    "scripts/cues.css",
    "scripts/cues.js",
    "scripts/action-sampler.html",
    "spatial/Cargo.toml",
    "spatial/Cargo.lock",
    "spatial/src/lib.rs",
    "spatial/version.json",
    "spatial/NOTICE.txt",
    "spatial/sightline_pose.wasm",
    "spatial/markers/Cargo.toml",
    "spatial/markers/Cargo.lock",
    "spatial/markers/src/lib.rs",
    "spatial/markers/NOTICE.txt",
    "spatial/markers/version.json",
    "spatial/markers/sightline_marks_bg.wasm",
    "spatial/markers/sightline_marks_bg.wasm.d.ts",
    "spatial/markers/sightline_marks.d.ts",
    "spatial/markers/sightline_marks.js",
    "demo/registration/setup.png",
    "demo/registration/Sightline-cards.pdf",
    "demo/revisit/manifest.json",
    "demo/customer/films.json",
    "sightline/gaze/LICENSE.dinov2",
    "sightline/gaze/LICENSE.gazelle",
    "tools/scene/ROCKETBOX_LICENSE.txt",
    "dist/index.html",
    "dist/mark.svg",
)
CODE = {
    "sightline": ("**/*.py",),
    "scripts": ("*.py", "*.mjs"),
    "tests": ("*.py",),
    "ui": ("*.tsx", "*.ts", "*.css"),
    "e2e": ("*.py", "*.spec.ts"),
    "tools/scene": ("*.py",),
    "tools/fixtures": ("README.md", "*.py", "manifest.json", "measurements.json"),
    "tools/track": ("README.md", "*.py", "*.mjs", "sources.json"),
    "tools/soup": ("*.py", "*.mjs"),
    "tools/owl": ("*.py", "requirements.txt"),
    "tools/packs": ("*.py", "KLASSON_LICENSE.txt", "ZXING_NOTICE.txt"),
    "tools/aisle": ("*.py",),
    "tools/angles": ("*.py", "SOURCES.md"),
    "tools/barcodes": ("*.py", "*.mjs"),
    "tools/domain": (
        "*.py",
        "*.mjs",
        "SOURCES.md",
        "PORTAL.md",
        "anchor-observations.json",
        "robot-poses.json",
    ),
    "tools/metric": ("*.py", "*.md", "*.json"),
    "tools/spatialcheck": ("*.mjs", "*.md", "*.obj", "*.json"),
    "tools/carton_ocr": ("*.py", "requirements.txt"),
    "tools/scene/reach": ("*.py", "lab.ps1", "measurements.json", "previews.json"),
    "tools/scene/transfer": ("*.py", "blender.ps1", "assets.json", "README.md", "path-notes.md"),
    "tools/scene/revisit": ("*.py", "blender.ps1", "README.md"),
    "tools/scene/customer": ("*.py", "README.md", "audit.json"),
    "tools/customer": ("*.py", "*.mjs", "README.md"),
    "tools/head_control": ("*.py",),
    "tools/workcell": ("*.py", "sources.json"),
    "tools/shelf_scale": ("*.py", "readings.json"),
    "tools/shelf_events": ("*.py", "*.mjs", "inputs.json"),
    "tools/triage": ("*.py", "*.mjs", "inputs.json"),
    "tools/turn_pairs": ("*.py",),
    "tools/virtual_shelf": ("*.py",),
    "tools/glance": ("*.py",),
    "tools/referent": ("*.py",),
    "tools/elevation": ("*.py", "archives.json", "masks.json", "window.json", "LICENSE-OMZ.txt"),
    "tools/visit_pilot": ("*.py",),
    "tools/scene/glance": ("*.py", "README.md", "audit.json"),
    "tools/mogaze": ("*.py", "README.md"),
    "tools/kit_lift": ("*.py", "README.md"),
    "tools/merl": ("*.py", "*.mjs", "MAPPING.md", "ANCHORS.md", "*.sha256", "README.md"),
    "tools/scene/scale": ("*.png", "*.json"),
    "dist/assets": ("index-*.js", "index-*.css", "*.woff2"),
}
DOCS = (
    "README",
    "api",
    "architecture",
    "credits",
    "evidence",
    "field-guide",
    "customer",
    "customer-protocol",
    "compare-reports",
    "head-control",
    "head-control-protocol",
    "workcell",
    "shelf-scale",
    "workcell-protocol",
    "turn-calibration",
    "turn-pairs",
    "turn-pairs-protocol",
    "shelf-events",
    "shelf-events-protocol",
    "edge-browser",
    "triage",
    "edge-browser-protocol",
    "triage-protocol",
    "moment-selection",
    "virtual-shelf",
    "virtual-shelf-protocol",
    "glance-protocol",
    "glance-local-protocol",
    "glance-repeat-protocol",
    "glance-close-protocol",
    "glance-alignment",
    "referent",
    "referent-sensitivity",
    "referent-stress",
    "elevation",
    "elevation-routing",
    "elevation-turn",
    "delayed-check",
    "referent-protocol",
    "referent-stress-protocol",
    "elevation-protocol",
    "elevation-routing-protocol",
    "elevation-timing",
    "elevation-turn-protocol",
    "delayed-check-protocol",
    "visit-packets",
    "visit-pilot",
    "glance",
    "visit-replies-protocol",
    "visit-replies",
    "visit-timing-protocol",
    "visit-timing",
    "visit-windows",
    "hand-timing",
    "visit-windows-protocol",
    "hand-timing-protocol",
    "kit-lift",
    "kit-lift-protocol",
    "mogaze",
    "mogaze-protocol",
    "gaze-refresh-protocol",
    "gaze-refresh",
    "attention-order",
    "after-protocol",
    "after",
    "action-chains",
    "actions",
    "action-protocol",
    "action-test-protocol",
    "action-test",
    "can",
    "can-protocol",
    "astra",
    "batch",
    "batch-protocol",
    "visits",
    "visits-protocol",
    "camera-fallback",
    "camera-protocol",
    "camera-results",
    "benchmark",
    "confirmation-protocol",
    "confirmation",
    "comparison-protocol",
    "cues",
    "demo",
    "detection",
    "domain",
    "metric",
    "metric-protocol",
    "store-map",
    "robot",
    "robot-protocol",
    "anchor-protocol",
    "engineering",
    "findings",
    "gaze",
    "glb",
    "markers",
    "research",
    "fixtures",
    "motion-evidence",
    "path-control",
    "path-protocol",
    "path-results",
    "clip-protocol",
    "clip",
    "track-protocol",
    "recovery-protocol",
    "recovery-routing",
    "recovery-audit",
    "owl-protocol",
    "cartons-protocol",
    "carton-ocr-protocol",
    "cartons",
    "aisle-protocol",
    "aisle-encoder-protocol",
    "aisle",
    "barcode-protocol",
    "barcode",
    "inspection-protocol",
    "inspection",
    "angles-protocol",
    "angles",
    "recovery",
    "stream",
    "stream-protocol",
    "reach",
    "reach-protocol",
    "scale-protocol",
    "scale",
    "paired-protocol",
    "photos",
    "pilot",
    "render-protocol",
    "render-results",
    "reproduction",
    "retail-sequences",
    "revision",
    "robustness",
    "placement",
    "placement-protocol",
    "rows-protocol",
    "rows-results",
    "scene",
    "sequence-protocol",
    "shelf-reports",
    "site",
    "spatial",
    "stills-protocol",
    "subtle",
    "survey-protocol",
    "survey-results",
    "transfer-results",
)
DATA = (
    "customer",
    "glance",
    "glance-local",
    "glance-repeat",
    "glance-close",
    "glance-alignment",
    "glance-pixels",
    "referent",
    "referent-sensitivity",
    "referent-stress",
    "elevation",
    "elevation-routing",
    "elevation-turn",
    "elevation-intervals",
    "workcell",
    "shelf-scale",
    "turn-calibration",
    "turn-pairs",
    "turn-pairs-intervals",
    "shelf-events",
    "edge-browser",
    "triage",
    "delayed-check",
    "head-control",
    "visit-timing",
    "virtual-shelf",
    "visit-poses",
    "visit-counts",
    "visit-replies",
    "visit-windows",
    "hand-timing",
    "hand-clock",
    "kit-lift",
    "mogaze",
    "gaze-refresh",
    "attention-order",
    "after",
    "action-chains",
    "action-pilot",
    "action-test",
    "can-films",
    "can-path",
    "path-control",
    "path-results",
    "clip-results",
    "track-results",
    "recovery-media",
    "recovery-motion",
    "recovery-results",
    "owl-results",
    "cartons-results",
    "carton-ocr-results",
    "aisle-results",
    "aisle-encoder-results",
    "aisle-media",
    "barcode-readings",
    "barcode-results",
    "domain-example",
    "domain-proof",
    "domain-scan",
    "anchor-results",
    "fixture-plans",
    "metric-results",
    "robot-results",
    "inspection-cases",
    "inspection-readings",
    "angles-choices",
    "angles-readings",
    "angles-results",
    "angles-media",
    "can-results",
    "fixtures",
    "stream",
    "reach",
    "confirmation",
    "visits",
    "batch-results",
    "batch-replay",
    "camera-joint",
    "camera-results",
    "blind-choices",
    "comparison-control",
    "cross-store",
    "detected-gaze",
    "detector-intel",
    "detector-results",
    "diagnostics",
    "extension-choices",
    "full-comparison",
    "gaze-results",
    "local-acceptance-cpu",
    "local-acceptance-intel",
    "marker-results",
    "marker-retry",
    "card-scale",
    "paired-counts",
    "paired-results",
    "pose-results",
    "render-baseline",
    "render-checks",
    "robustness",
    "placement-results",
    "rows-choices",
    "rows-results",
    "retail-sequences",
    "sequence-cameras",
    "sequence-choices",
    "sequence-diagnostics",
    "survey-choices",
    "survey-results",
)
MEDIA = (
    "detector.json",
    "empty.webp",
    "frame-review.json",
    "gaze.json",
    "manifest.json",
    "manual.json",
    "scene.json",
    "scene.mp4",
    "scene.webp",
    "video-review.json",
    "video.json",
)


def allowed_files():
    yield from ROOT_FILES
    for base, patterns in CODE.items():
        for pattern in patterns:
            for path in (ROOT / base).glob(pattern):
                if any(p.startswith(".") or p == "__pycache__" for p in path.relative_to(ROOT).parts):
                    continue
                yield path.relative_to(ROOT).as_posix()
    yield from ("docs/" + name + ".md" for name in DOCS)
    yield from ("docs/" + name + ".json" for name in DATA)
    yield "docs/images/workspace.png"
    yield "docs/images/shopper.png"
    yield "docs/images/suggested.png"
    yield "docs/images/photo-survey.png"
    yield "docs/images/camera-check.png"
    yield "docs/images/ink-scale.png"
    yield "docs/images/confirmation.png"
    yield "docs/images/review-heads.png"
    yield "docs/images/photo-shelf.png"
    yield "docs/images/visit-search.png"
    for path, _ in INTERACTIONS.values():
        yield path
    for name in SAMPLES:
        prefix = "demo/" if name == "scene" else f"demo/{name}/"
        yield from (prefix + member for member in MEDIA)
    for sid in SOURCES:
        yield f"demo/stills/{sid}.json"
        for at in sample_times(20_000 if sid == "demo" else 10_000):
            yield f"demo/stills/{sid}-{at:05}.jpg"
    for at in sample_times(20_000):
        yield f"demo/stills/rotation-{at:05}.jpg"


def checked(name: str) -> bytes:
    source = ROOT / name
    if source.resolve() != source or not source.is_file():
        raise ValueError("Missing or redirected release file " + name)
    data = source.read_bytes()
    if source.suffix not in (".mp4", ".jpg", ".webp", ".png", ".woff2", ".wasm", ".pdf"):
        text = data.decode("utf-8-sig")
        if any(
            path.as_posix().casefold() in text.replace(chr(92), "/").casefold()
            for path in (ROOT, Path.home())
        ):
            raise ValueError("Contains a local absolute path " + name)
        if re.search(r"\bsk-[a-zA-Z0-9_-]{36,}", text):
            raise ValueError("Unexpected credentials in " + name)
        data = text.replace("\r\n", "\n").encode()
        if name.endswith(".cmd"):
            data = data.replace(b"\n", b"\r\n")
    return data


def sum256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def manifest(files: dict[str, bytes]) -> bytes:
    return "".join(f"{sum256(files[key])}  {key}\n" for key in sorted(files)).encode()


def valid_path(name: str):
    path = PurePosixPath(name)
    if (
        not name
        or path.is_absolute()
        or ".." in path.parts
        or path.as_posix() != name
        or any(x in name for x in ("\\", "\n", "\r", ":", "\0"))
        or set(path.parts) & {".local", ".git", ".venv", "node_modules", "__pycache__"}
    ):
        raise ValueError("Invalid release member " + name)


def archive(target: Path, files: dict[str, bytes]):
    if "SHA256SUMS.txt" in files or len({name.casefold() for name in files}) != len(files):
        raise ValueError("Duplicate or reserved name.")
    for name in files:
        valid_path(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".partial")
    with ZipFile(temp, "w") as output:
        for name, data in sorted({**files, "SHA256SUMS.txt": manifest(files)}.items()):
            # A fixed timestamp and stable order avoid unrelated binary drift on each rebuild.
            item = ZipInfo("Sightline/" + name, date_time=(2026, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            output.writestr(item, data, compress_type=ZIP_DEFLATED, compresslevel=7)
    verify(temp)
    temp.replace(target)
    print(f"{target.name}   {len(files)} files   {target.stat().st_size / 1e6:.2f} MB")


def verify(path: Path):
    with ZipFile(path) as z:
        packed = {}
        for entry in z.infolist():
            if not entry.filename.startswith("Sightline/"):
                raise ValueError("Unexpected package root.")
            name = entry.filename.removeprefix("Sightline/")
            valid_path(name)
            if name in packed or (entry.external_attr >> 16) & 0o170000 != 0o100000:
                raise ValueError("Duplicate or non-regular file.")
            packed[name] = z.read(entry)
        if packed.pop("SHA256SUMS.txt", None) != manifest(packed):
            raise ValueError("Package checksum mismatch.")
    return set(packed)


def check_links(files: dict[str, bytes]):
    """Check local paths and heading links against the actual ZIP payload."""
    headings = {}
    for name, content in files.items():
        if name.endswith(".md"):
            # The guides use ATX headings and GitHub's lowercase, hyphenated anchors.
            titles = re.findall(r"^#{1,6} +(.+)$", content.decode("utf-8"), re.MULTILINE)
            headings[name] = {
                re.sub(r"[^\w -]", "", t.lower()).strip().replace(" ", "-") for t in titles
            }
    for name, content in files.items():
        if not name.endswith(".md"):
            continue
        for href in re.findall(r"\]\(([^)]+)\)", content.decode("utf-8")):
            link = urlsplit(href)
            if link.scheme in {"http", "https", "mailto"}:
                continue
            path = (
                posixpath.normpath(posixpath.join(posixpath.dirname(name), unquote(link.path)))
                if link.path
                else name
            )
            valid_path(path)
            if path not in files and not any(f.startswith(path + "/") for f in files):
                raise ValueError(f"Missing local link in {name} to {href}")
            if link.fragment and path in headings and unquote(link.fragment) not in headings[path]:
                raise ValueError(f"Missing Markdown heading in {name} to {href}")


def local_archive():
    audit()
    paths = list(allowed_files())
    if len(paths) != len(set(paths)):
        raise ValueError("Overlapping release lists.")
    files = {name: checked(name) for name in paths}
    files["THIRD-PARTY.txt"] = third_party().encode()
    files["START HERE.txt"] = b"""Sightline | Local application and source

Extract this folder first. On Windows, install uv from https://docs.astral.sh/uv/
and open Start Sightline.cmd. The first run downloads the Python environment.
If uv is missing from PATH, start from a fresh window after installation.
The browser opens once the server is ready. Keep its window open while using the
app. Ctrl+C stops it. Close an earlier server if the port is already in use.

Choose Shopper. Play the visit, then switch between Pair 1 and Pair 2.
The row totals stay fixed. The number of reaches to the original row changes.
In Counts choose Out and back, then Upper row under First look and Lower row
under Reached for. Open the matching visit. Compare it with a seated grip.
Choose Evidence > Shelf scale. Compare the blue bags at the start and end.
Select Show the middle pictures, then Earlier interval. The camera and scale
clocks differ. This is one selected example.

In Try a clip, select Practice visit 2 of 14 and Open example clip.
Use Key views, then Review five pictures. Inspect all five. Choose Import
replies, Load recorded replies and Check both replies. Select Out 3 and
Back 5, then Count this visit.
Save the counts and reopen them in Library. Exported reader packets contain
full-size pictures. Counts omit the pictures and the marks.

For the original photo project, open Explore the eight-photo heatmap.
Choose Replay Astra QR batch, Load saved replies, then Import
8 answers. Choose Upper row to inspect the four pictures behind the total.
Inspect SQLite run shows the original import order and restart test.
Open Check 78 retail photos and choose Camera 0. Both methods counted four
photos on the lower shelf. See which assignments matched the instructions.
Choose Check shelf calls on 156 photos. Inspect B2, then try Whole bay.
Choose Auki calibration to see why an aligned shelf can still have the wrong scale.

To build a survey, open Photos, choose New photo survey, then Try a sample
photo. Select Two rows and Mark shopper. Check the marks and choose Prepare
guide, Fill example answer, Import answer, then Review counts. This exercise
uses a synthetic photo and a saved answer. No model setup or payment is needed.

See README.md for source setup, optional inference, storage and verification.
The installed app keeps uploaded clips and results in an unencrypted local folder.
Use only authorized material. Do not expose the local server to the internet.

For an offline preview without installation, use the separate Sightline-review ZIP.
"""
    check_links(files)
    index = files["dist/index.html"].decode()
    for ref in re.findall(r'(?:src|href)="(/[^"]+)"', index):
        if "dist" + ref not in files:
            raise ValueError("Missing built asset " + ref)
    archive(APP, files)


def example_downloads(html: Path):
    """Exercise the actual file we ship. Never package a user's prior downloads."""
    with tempfile.TemporaryDirectory(prefix="sightline-spatial-") as tmp:
        subprocess.run(
            ["node", "scripts/check-sample.mjs", str(html), tmp],
            check=True,
            timeout=240,
            cwd=ROOT,
        )
        return {p.name: (Path(tmp) / p.name).read_bytes() for p in (SHELF, CAMERA)}


def review_archive():
    build_pairs(PAIRS)
    practice = render_cues("practice").encode()
    PRACTICE.write_bytes(practice)
    spatial = example_downloads(OUTPUT)
    notes = """Extract the folder. For a quick introduction open Sightline-pairs.html.
Choose Play both. Switch to Apple first and follow the crossed paths.
The two views share one playback clock. Click Look, Grip or Lift to compare.

Open Sightline.html for the full demonstration in desktop Chrome or Edge.
The interactive file works offline. No accounts or API keys are required.
If a preview window blocks scripts, open the local file directly in the browser.

Start in Shopper. Play the seven-second visit. Switch between Pair 1 and Pair 2.
Each row still has one look and one reach. How many reaches went to the first
row the person looked at? In Counts select Out and back, then Upper row under
First look and Lower row under Reached for. Open the matching visit to inspect
Astra's recorded answers. These are recombinations of two scripted openings
and seven endings. Use Evidence for separate experimental checks.

Choose Evidence > Shelf scale. A blue bag is visible in both pictures.
Select Show the middle pictures. Check picture 4 and the 111 g drop.
Try Earlier interval. The two clocks differ. This is one selected visit.

In Counts, choose Pair 1, Check first looks, then Change one look.
One different reading could erase the lead. Ignore first looks keeps
the observations about the hand and the product. Neither edits the data.
In Astra readings, try Gaze change and select Head tilt disagrees.

Try a clip can review short, authorized local video without an upload.
Use Mark a reach to change the middle pictures. Review all five views.
Mark the picture of a raised item, then a later picture if it came back.
Recheck a doubtful look or hand movement separately in the draft.
Reader ZIPs include full images. Share only with an authorized reviewer.
Counts JSON holds counts and report metadata. Reopen it under Counts.
For an example, open Sightline-visit-counts.json from Counts > Open counts.
A single visit can still reveal the outcome. The installed app adds saving
to the local library.

Open Explore the eight-photo heatmap and choose photo 4.
Zero lower-row calls hid a real target in the animation.
Choose Replay Astra QR batch, Load saved replies, then Import 8 answers.
Select Upper row to inspect its photos. Inspect SQLite run shows the restart test.
Choose Check 78 retail photos, then Camera 0. Compare the lower shelf calls.
Choose Check shelf calls on 156 photos. Inspect B2, then try Whole bay.
Try Auki calibration. Choose Camera and switch between Size +5% and Original.
The two views align closely even as the estimated camera position changes.
In Photos choose A2 and switch between its estimates and targets.
In Compare surveys, Reshuffle pairs keeps the true counts fixed.
Choose Moved products. Blood orange got one look in the later layout.
Compare photos 6 and 7 to see why that count is misleading.
To make your own counts, try Photos > New photo survey > Try a sample photo.

Sightline-tour.mp4 is a silent two-minute walkthrough. The save and restart
sequence shows the installed app importing archived Astra answers.
Sightline-tour.txt contains the transcript with timestamps.
Sightline-brief.pdf summarizes the main findings on one page.
Sightline-practice.html is a 20-second timed rehearsal with no recording.

The 3D example folder holds exports made in the browser from this demo.
Open the GLB in a glTF viewer. The measured shelf is 1.44 m wide and 0.76 m
high. The row labels show counts from the eight photos. The separate camera
JSON describes the Auki PnP Lab pose for the original QR marks. The origin
is at the bottom left of the shelf. X points right, Y up and Z into the aisle.
These files contain no shopper photographs.

The customer animations are scripted. Real replay includes a licensed,
cropped recording of a table. The MERL studies include aggregate results only.
Astra results are Codex reviews. No paid API performance is claimed.
The separate Sightline-local ZIP contains the full app and source.
"""
    files = {
        OUTPUT.name: OUTPUT.read_bytes(),
        PAIRS.name: PAIRS.read_bytes(),
        PRACTICE.name: practice,
        "START HERE.txt": notes.encode(),
        "Sightline-visit-counts.json": (ROOT / "docs/visit-counts.json").read_bytes(),
        "Sightline-tour.mp4": (RELEASE / "Sightline-tour.mp4").read_bytes(),
        "Sightline-tour.txt": (RELEASE / "Sightline-tour.txt").read_bytes(),
        "Sightline-brief.pdf": (ROOT / "output/pdf/Sightline-brief.pdf").read_bytes(),
        "THIRD-PARTY.txt": third_party().encode(),
        **{"3D example/" + key: data for key, data in spatial.items()},
    }
    archive(REVIEW, files)
    for p in (SHELF, CAMERA):
        p.write_bytes(spatial[p.name])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=("local", "review", "site"))
    args = parser.parse_args()
    if args.only in (None, "local"):
        local_archive()
    if args.only in (None, "review"):
        review_archive()
    if args.only in (None, "site"):
        build_site(SITE)
    if not args.only:
        artifacts = [
            APP,
            REVIEW,
            SITE,
            OUTPUT,
            PAIRS,
            PRACTICE,
            SHELF,
            CAMERA,
            RELEASE / "Sightline-tour.mp4",
            RELEASE / "Sightline-tour.txt",
        ]
        (RELEASE / "SHA256SUMS.txt").write_bytes(manifest({p.name: p.read_bytes() for p in artifacts}))


if __name__ == "__main__":
    main()
