"""Build and verify an offline reviewer bundle and a clean application archive."""

from __future__ import annotations

import argparse
import hashlib
import json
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
from sightline.encounters.examples import QR_MOVIES, SHOWCASE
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
    "Start Sightline Astra.cmd",
    "public/mark.svg",
    "scripts/pairs.html",
    "scripts/attention-cues.html",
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
    *("demo/encounters/" + name for name, _ in SHOWCASE.values()),
    *("demo/encounters/qr/" + name for name in QR_MOVIES),
    "demo/encounters/report.json",
    "demo/encounters/video-study.json",
    "demo/encounters/density-study.json",
    "demo/encounters/script.json",
    "demo/encounters/script-secondary.json",
    "demo/encounters/control-readings.json",
    "sightline/gaze/LICENSE.dinov2",
    "sightline/gaze/LICENSE.gazelle",
    "tools/scene/ROCKETBOX_LICENSE.txt",
)
CODE = {
    "sightline": ("**/*.py",),
    "scripts": ("*.py", "*.mjs"),
    "tests": ("*.py",),
    "ui": ("*.tsx", "*.ts", "*.css"),
    "ui/encounters": ("*.tsx", "*.ts", "*.css"),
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
    "tools/scene/encounter": ("*.py",),
    "tools/scene/shopbench": (
        "*.py",
        "README.md",
        "assets.txt",
        "gallery.html",
        "gallery.js",
        "review.html",
        "reach_review.html",
    ),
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
}
DOCS = (
    "shopbench",
    "shopbench-running",
    "shopbench-scoring",
    "shopbench-phase1",
    "shopbench-phase2",
    "shopbench-path-audit",
    "shopbench-reach",
    "shopbench-inspection",
    "shopbench-heldout",
    "benchmark-audit",
    "shopbench-hand",
    "shopbench-timing",
    "shopbench-track",
    "README",
    "encounters",
    "encounter-astra",
    "encounter-local",
    "encounter-scene",
    "encounter-video-protocol",
    "encounter-density-protocol",
    "encounter-density",
    "encounter-native-reach-protocol",
    "attention-cues-protocol",
    "attention-cues",
    "encounter-native-reach",
    "encounter-results",
    "encounter-cycles",
    "encounter-selection",
    "encounter-labels",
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
    "library-gaze-check",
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
    "shopbench-dev",
    "shopbench-dense",
    "shopbench-openings",
    "shopbench-opening-readings",
    "shopbench-phase2",
    "shopbench-phase2-readings",
    "shopbench-reach",
    "shopbench-reach-readings",
    "shopbench-inspection",
    "shopbench-contact",
    "shopbench-heldout",
    "benchmark-audit",
    "shopbench-hand",
    "shopbench-frames",
    "shopbench-timing",
    "shopbench-windows",
    "shopbench-track",
    "encounter-page",
    "page-retail",
    "page-transfer",
    "attention-cues",
    "encounter-checks",
    "encounter-pair",
    "encounter-video",
    "encounter-density",
    "encounter-retail",
    "encounter-native-reach",
    "encounter-selection",
    "encounter-labels",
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


def production_files(dist: Path) -> set[str]:
    """Use the build graph, including deferred modules. Reject stray or missing output."""
    graph = json.loads((dist / "assets.json").read_bytes())
    if not graph.get("index.html", {}).get("isEntry"):
        raise ValueError("Missing production entry in Vite manifest.")
    if not graph.get("style.css", {}).get("file", "").endswith(".css"):
        raise ValueError("Missing production stylesheet in Vite manifest.")
    pending = ["index.html", "style.css"]
    seen = set()
    names = {"index.html", "mark.svg", "assets.json"}
    while pending:
        key = pending.pop()
        if key in seen:
            continue
        seen.add(key)
        if key not in graph:
            raise ValueError("Missing module in Vite manifest.")
        entry = graph[key]
        pending.extend(entry.get("imports", []))
        pending.extend(entry.get("dynamicImports", []))
        names.update(entry.get("assets", []))
        names.add(entry["file"])
    # The single stylesheet and its fonts must be reachable too. Demo media stay under demo/.
    declared = set()
    for entry in graph.values():
        name = entry["file"]
        if not re.fullmatch(r"assets/[\w.-]+\.(js|css|woff2)", name):
            raise ValueError("Unexpected production asset " + name)
        if name not in names:
            raise ValueError("Unreferenced production asset " + name)
        declared.add(name)
    if names - declared != {"index.html", "mark.svg", "assets.json"}:
        raise ValueError("Missing asset declaration in Vite manifest.")
    actual = {p.relative_to(dist).as_posix() for p in dist.rglob("*") if p.is_file()}
    if actual != names:
        raise ValueError("Production output differs from its manifest. Rebuild with pnpm build.")
    return names


def allowed_files(*, include_dist: bool = True):
    yield from ROOT_FILES
    # Tests can inspect the source allowlist before the first frontend build.
    if include_dist and (ROOT / "dist/assets.json").is_file():
        yield from ("dist/" + name for name in sorted(production_files(ROOT / "dist")))
    for base, patterns in CODE.items():
        for pattern in patterns:
            for path in (ROOT / base).glob(pattern):
                if any(p.startswith(".") or p == "__pycache__" for p in path.relative_to(ROOT).parts):
                    continue
                yield path.relative_to(ROOT).as_posix()
    yield from ("docs/" + name + ".md" for name in DOCS)
    yield from ("docs/" + name + ".json" for name in DATA)
    yield "docs/images/encounter-overview.png"
    yield "docs/images/encounter-report.png"
    yield "docs/images/encounter-analyze.png"
    yield "docs/images/encounter-evidence.png"
    yield "docs/images/encounter-local.png"
    yield "docs/images/encounter-reaches.png"
    yield "docs/images/encounter-comparison.png"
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


def checked(name: str, *, root: Path = ROOT) -> bytes:
    source = root / name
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


def installed_ui() -> dict[str, bytes]:
    """Research JSON is compiled into the UI. Never pair stale chunks with new source."""
    with tempfile.TemporaryDirectory(prefix="sightline-app-") as directory:
        dist = Path(directory).resolve()
        subprocess.run(
            ["node", "scripts/web-site.mjs", str(dist), "--installed"],
            cwd=ROOT,
            check=True,
            timeout=120,
        )
        return {"dist/" + name: checked(name, root=dist) for name in production_files(dist)}


def local_archive():
    audit()
    paths = list(allowed_files(include_dist=False))
    if len(paths) != len(set(paths)):
        raise ValueError("Overlapping release lists.")
    files = installed_ui()
    if files.keys() & set(paths):
        raise ValueError("Production files overlap source inputs.")
    files.update((name, checked(name)) for name in paths)
    files["THIRD-PARTY.txt"] = third_party().encode()
    files["START HERE.txt"] = b"""Sightline | Local application and source

Extract this folder first. On Windows, install uv from https://docs.astral.sh/uv/
and open Start Sightline.cmd. The first run downloads the Python environment.
If uv is missing from PATH, start from a fresh window after installation.
The browser opens once the server is ready. Keep its window open while using the
app. Ctrl+C stops it. Close an earlier server if the port is already in use.

Start on Analyze. Open the recorded example to explore a completed report
without using an API key or installing model weights. Switch between Astra,
Gaze-LLE and PaGE. Select a gaze sample or an event to inspect it in the video.
Open Experiments to replay four animated clips. Each has a recorded
native video report and a separate stills report from the same movie.

To make a new report, choose a short video of one shopper with a steady
camera. Preview it and select Astra, a local gaze model or both. Local
analysis requires separate model downloads. See README.md for setup.

For Astra, choose Connect OpenAI and enter your project key in the masked
field. Native video uploads one silent MP4. Adaptive lets you choose
Standard, Detailed or High density for about 1, 2 or 4 gaze checks per
second, with at least 12 checks. Every frame requests all 12 frames per
second and uses two paid requests for clips over 18 seconds. Other video
runs use one paid request. Each allows up to eight video reads.

Selected stills sends up to 60 images in up to three paid requests.
Both modes can show faces. Check your permission, the request count and
your API balance before approving a run. The key stays in server memory
for this session. Disconnect when finished.

History lists reports saved on this computer. Use Experiments for the
controlled studies, real-clip checks and the 512-photo retail benchmark.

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
    notes = """Extract the folder and open Sightline.html in Chrome or Edge.
This is the main demo. It opens a recorded 12-second shopper video report
and works offline. No account, API key or model installation is needed.

Switch between Astra and Gaze-LLE to compare the attention heatmaps.
Select a numbered sample to inspect the frame. In the Astra view, select
an action to see the evidence for the product movement. A dash indicates
a field the model did not assess. No purchase or preference is inferred.

The two drinks are animated. Open Experiments to compare both input modes on
four scripted films, then see how often each workflow matched a labeled reach
in eight real MERL Shopping videos. The source recordings and individual
reports for that study stay private. Other checks include a 512-photo benchmark.

- Sightline-tour.mp4 walks through the report. A text transcript is included.
- Sightline-brief.pdf summarizes the results and the engineering in one page.

Optional material from earlier studies
- Sightline-pairs.html compares two first looks with different reaches.
- Sightline-practice.html is the staged review exercise.
- Sightline-visit-counts.json holds saved counts from the animations.
- The 3D example folder contains a synthetic shelf and its camera pose.

To run new video reports and keep local history, use the separate
Sightline-local ZIP with the app, source and setup guide.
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
