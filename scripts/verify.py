"""Run the reproducible application and evidence checks against a fresh frontend build."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".local/verification"
REPORT = OUT / "results.json"
HTML = OUT / "Sightline.html"
PYTHON_DIRS = (
    "sightline",
    "scripts",
    "tests",
    "e2e",
    "tools/customer",
    "tools/head_control",
    "tools/turn_pairs",
    "tools/triage",
    "tools/shelf_events",
    "tools/workcell",
    "tools/shelf_scale",
    "tools/virtual_shelf",
    "tools/glance",
    "tools/referent",
    "tools/elevation",
    "tools/visit_pilot",
    "tools/scene/glance",
    "tools/kit_lift",
    "tools/mogaze",
    "tools/scene/customer",
    "tools/scene/encounter",
    "tools/scene/shopbench",
    "tools/merl",
    "tools/fixtures",
    "tools/aisle",
    "tools/angles",
    "tools/barcodes",
    "tools/domain",
    "tools/metric",
    "tools/packs",
    "tools/carton_ocr",
    "tools/owl",
    "tools/soup",
    "tools/track",
    "tools/scene/transfer",
    "tools/scene/revisit",
)
OFFLINE_SPECS = (
    "encounters",
    "handoff",
    "camera-check",
    "grid-file",
    "inspection",
    "angles",
    "packs",
    "domain",
    "store-map",
    "shopper",
    "visit-review",
    "visit-counts",
    "visit-astra",
    "openai",
    "visit-recheck",
    "shelf-scale",
)
BROWSER_PROBES = (
    "showcase",
    "sample",
    "photo-tracking",
    "portable-photos",
    "survey",
    "comparison",
    "visits",
    "spatial",
    "action-sampler",
    "actions",
    "products",
    "tracker",
)


def environment():
    # Never send a credential or the user's data paths to a test or the test server.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("OPENAI_", "SIGHTLINE_"))}
    env.update(PYTHONUTF8="1", SIGHTLINE_TEST_PYTHON=sys.executable)
    return env


def plan(*, browser: bool):
    py = (sys.executable, "-m")
    yield "Python style", (*py, "ruff", "format", "--check", *PYTHON_DIRS)
    yield "Python lint", (*py, "ruff", "check", *PYTHON_DIRS)
    yield (
        "Web style",
        (
            "pnpm",
            "exec",
            "prettier",
            "--check",
            "ui",
            "*.config.ts",
            "index.html",
            "e2e/*.ts",
            "scripts/*.mjs",
            "scripts/pairs.css",
            "scripts/pairs.js",
            "tools/track/*.mjs",
            "tools/customer/*.mjs",
            "tools/merl/*.mjs",
            "tools/shelf_events/*.mjs",
            "tools/triage/*.mjs",
            "tools/barcodes/*.mjs",
            "tools/domain/*.mjs",
            "tools/spatialcheck/*.mjs",
            "tools/soup/*.mjs",
            "tools/scene/shopbench/gallery.js",
        ),
    )
    yield "Production UI", ("pnpm", "build")
    yield "Python tests", (*py, "pytest", "-q")
    if (ROOT / "demo/shopbench/manifest.json").is_file():
        yield "ShopBench video and answer checks", (*py, "tools.scene.shopbench.verify")
    yield "Video input comparison", (*py, "scripts.encounter_video")
    yield "Native frame coverage", (*py, "scripts.encounter_density")
    # Windows is the reference encoder for the recorded input digests.
    strict = ("--require-match",) if sys.platform == "win32" else ()
    yield "Example uploads", (*py, "scripts.verify_encounter_local", "--media-only", *strict)
    yield "Temporal reference", (*py, "pytest", "-q", "tools/merl")
    yield (
        "Product motion and recognition",
        (
            *py,
            "pytest",
            "-q",
            "--import-mode=importlib",
            "tools/track",
            "tools/aisle",
            "tools/angles",
            "tools/barcodes",
            "tools/domain",
            "tools/metric",
            "tools/soup",
            "tools/packs",
            "tools/carton_ocr",
            "tools/owl",
        ),
    )
    yield "Shelf motion", (sys.executable, "-B", "tools/scene/transfer/test_transfer.py")
    yield "Matched eye pairs", (sys.executable, "-B", "tools/scene/glance/test_glance.py")
    yield "Shopper motion", (sys.executable, "-B", "tools/scene/customer/test_customer.py")
    yield "Shopper geometry", (sys.executable, "-B", "tools/scene/customer/test_audit.py")
    yield "Two drinks", (sys.executable, "-B", "tools/scene/encounter/test_scene.py")
    yield "Two endings", (sys.executable, "-B", "tools/scene/encounter/build.py", "verify")
    yield "Frame selection", (sys.executable, "-B", "tools/scene/encounter/upload_check.py")
    yield "Inspection cameras", (sys.executable, "-B", "tools/scene/revisit/test_revisit.py")
    yield "Web tests", ("pnpm", "test")
    yield "Two reports", ("node", "scripts/check-reports.mjs", sys.executable)
    yield "Independent arithmetic", (*py, "scripts.recheck")
    yield "Release evidence", (*py, "scripts.audit_release")
    yield "QR trial inputs", (*py, "scripts.markers", "--trials")
    yield "QR control views", (*py, "tools.scene.scale_views")
    yield "Reread 24 QR setups", ("node", "scripts/scale-study.mjs")
    yield "Spatial surfaces", ("node", "tools/spatialcheck/check.mjs")
    yield "Rehearsal", (*py, "scripts.pilot", "--practice")
    pairs = str(OUT / "Sightline-pairs.html")
    yield "Compact preview", (*py, "scripts.pairs", "--output", pairs)
    yield "Offline file", (*py, "scripts.showcase", "--output", str(HTML))
    if not browser:
        return
    playwright = ("pnpm", "exec", "playwright", "test")
    yield "Installed browser", playwright
    yield "Offline browser", (*playwright, *(f"e2e/{name}.spec.ts" for name in OFFLINE_SPECS))
    yield "Check pairs", ("node", "scripts/check-pairs.mjs", pairs)
    for name in BROWSER_PROBES:
        yield f"Check {name}", ("node", f"scripts/check-{name}.mjs", str(HTML), str(OUT / name))
    yield "Long video inputs", (*py, "tools.scene.transfer.cycle", "--folder", "verification")
    yield "Check cycle", ("node", "scripts/check-cycle.mjs", "verification", "--check", str(HTML))
    for name in ("cues", "glb", "product-track", "track-video"):
        yield f"Check {name}", ("node", f"scripts/check-{name}.mjs")
    site = str(OUT / "Sightline-site.zip")
    yield "Static site", (*py, "scripts.site", "--output", site)
    yield "Check site", ("node", "scripts/check-site.mjs", site)


def sizes():
    files = sorted((ROOT / "dist/assets").glob("*"))
    return {
        "html_bytes": HTML.stat().st_size,
        "gzip_bytes": {
            p.name: len(gzip.compress(p.read_bytes(), compresslevel=9, mtime=0))
            for p in files
            if p.suffix in {".css", ".js"}
        },
    }


def verify(*, browser: bool):
    if sys.flags.optimize:
        raise SystemExit("The evidence checks require normal Python without -O.")
    env = environment()
    commands = list(plan(browser=browser))
    OUT.mkdir(parents=True, exist_ok=True)
    report = {"complete": False, "browser": browser, "checks": []}
    started = monotonic()

    def note():
        report["elapsed_seconds"] = round(monotonic() - started, 2)
        REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    note()
    for i, (label, command) in enumerate(commands, 1):
        print(f"\n[{i}/{len(commands)}] {label}", flush=True)
        exe = shutil.which(command[0])
        if not exe:
            raise SystemExit(f"Missing {command[0]}. See the setup section in README.md.")
        proc_env = env if label != "Offline browser" else {**env, "SIGHTLINE_TEST_HTML": str(HTML)}
        start = monotonic()
        # The detailed audit and rehearsal contain hundreds of lines of public
        # measurements. Keep them for inspection without burying test failures.
        if label in {"Release evidence", "Rehearsal"}:
            dest = OUT / ("audit.json" if label == "Release evidence" else "rehearsal.json")
            with dest.open("wb") as log:
                status = subprocess.run(
                    [exe, *command[1:]], env=proc_env, cwd=ROOT, stdout=log, check=False
                ).returncode
            if status == 0:
                json.loads(dest.read_bytes())
                print(f"Saved {dest.relative_to(ROOT)}", flush=True)
        else:
            status = subprocess.run([exe, *command[1:]], env=proc_env, cwd=ROOT, check=False).returncode
        report["checks"].append(
            {"name": label, "exit_code": status, "seconds": round(monotonic() - start, 2)}
        )
        note()
        if status:
            print(f"Stopped at {label}. See .local/verification/results.json.", file=sys.stderr)
            return status
    report.update(sizes())
    report["complete"] = True
    note()
    print(f"\nPassed {len(commands)} checks in {report['elapsed_seconds']} seconds.")
    if not browser:
        print("Browser tests were omitted by request.")
    print("Results and isolated HTML in .local/verification.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Run static, unit, evidence and build checks without Chrome.",
    )
    args = parser.parse_args()
    sys.exit(verify(browser=not args.no_browser))
