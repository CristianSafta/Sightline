"""Build a standalone HTML with immutable demo data from a fresh database."""

import base64
import gzip
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.encounter_demo import EXAMPLE_ROUTE, public_visit
from sightline import examples
from sightline.app import ROOT
from sightline.contracts import Layout
from sightline.demo import install_demo
from sightline.encounters.examples import MODES, SHOWCASE, load_study, replay
from sightline.export import csv_run, export_run
from sightline.geometry import guide_image
from sightline.interactions import CUSTOMER_CLIPS, CUSTOMER_PICTURES
from sightline.interactions import MEDIA as INTERACTIONS
from sightline.photos import review
from sightline.registration import REGISTRATION
from sightline.research import transfer
from sightline.sensitivity import sensitivity
from sightline.shelf_reports import packet
from sightline.storage import SAMPLES, Store

OUTPUT = ROOT / "release" / "Sightline.html"

# The report, the paired animation experiment and the notices can open
# while the browser is still parsing the rest of the offline library.
LANDING_MEDIA = {
    "/notices.txt",
    *(f"{EXAMPLE_ROUTE}/{name}" for name in ("video.mp4", "frame.webp")),
    *(f"/api/interactions/{name}" for name in CUSTOMER_PICTURES),
    *(f"/api/interactions/{name}" for name in CUSTOMER_CLIPS if "-reach" in name),
}


def encoded(payload: bytes):
    return base64.b64encode(payload).decode("ascii")


def third_party() -> str:
    sections = ["Sightline | Software, type and media credits"]
    sections.append((ROOT / "spatial" / "NOTICE.txt").read_text(encoding="utf-8"))
    sections.append((ROOT / "spatial" / "markers" / "NOTICE.txt").read_text(encoding="utf-8"))
    for module in (
        "react",
        "react-dom",
        "scheduler",
        "fflate",
        "lucide-react",
        "@fontsource-variable/inter",
        "@fontsource-variable/jetbrains-mono",
    ):
        folder = ROOT / "node_modules" / module
        if module == "scheduler" and not folder.is_dir():
            folder = (ROOT / "node_modules" / "react-dom").resolve().parent / module
        version = json.loads((folder / "package.json").read_bytes())["version"]
        text = (folder / "LICENSE").read_text(encoding="utf-8-sig")
        sections.append(f"{module} {version}\n{text}")
    sections.append(
        "Character adapted from Microsoft Rocketbox\n"
        + (ROOT / "tools" / "scene" / "ROCKETBOX_LICENSE.txt").read_text(encoding="utf-8-sig")
    )
    sections.append(
        "Original synthetic shelf footage. Gaze benchmark photos are excluded.\n"
        "GOO: A Dataset for Gaze Object Prediction in Retail Environments, Tomas et al., CVPRW 2021.\n"
        "https://github.com/upeee/GOO-GAZE2021\n"
        "Gaze-LLE: Gaze Target Estimation via Large-Scale Learned Encoders, Ryan et al., CVPR 2025.\n"
        "https://github.com/fkryan/gazelle\n"
        "Backbone: DINOv2, Meta. https://github.com/facebookresearch/dinov2\n"
        "Retail Gaze, Senarath et al., DASA 2022. https://doi.org/10.1109/DASA54658.2022.9765224\n"
        "Head detector: Tinylens. https://huggingface.co/tinylens/head-detector-base"
    )
    sections.append(
        "Real tabletop photos and masks from YCBMultiTrack, Point2Pose (ECCV 2026).\n"
        "Tzu-Yuan Lin, Ho Jae Lee, Kevin Doherty, Yonghyeon Lee and Sangbae Kim.\n"
        "https://huggingface.co/datasets/tzuyuanlin/YCBMultiTrack\n"
        "https://creativecommons.org/licenses/by/4.0/ (CC BY 4.0)\n"
        "Changes include removing the top 96 pixels, WebP recompression, binary mask encoding, "
        "optional overlays and analysis. No endorsement implied.\n"
        "Contains information from RoboTrack-Bench by Ai2 and the University of Washington.\n"
        "https://huggingface.co/datasets/allenai/RoboTrack-Bench\n"
        "Available under the Open Data Commons Attribution License 1.0.\n"
        "https://opendatacommons.org/licenses/by/1-0/"
    )
    sections.append(
        "SKUs on shelves PL, release 1.0, ShelfWise by FORM.\n"
        "https://huggingface.co/datasets/shelfwise-by-form/SKUs_on_shelves_PL\n"
        "https://creativecommons.org/licenses/by/4.0/ (CC BY 4.0)\n"
        "Co-financed from European Funds under ‘Recognition of store products using image analysis’.\n"
        "Sightline crops source photos, removes metadata, encodes lossless WebP and overlays "
        "the original and shifted windows for comparison. All predictions and review recommendations "
        "are ours. No endorsement implied."
    )
    sections.append(
        "Supplementary vision encoder comparison. No model weights are packaged.\n"
        "SigLIP 2, Google. https://huggingface.co/google/siglip2-large-patch16-384\n"
        "https://huggingface.co/onnx-community/siglip2-large-patch16-384-ONNX"
    )
    sections.append(
        "Grocery Store Dataset, Klasson, Zhang and Kjellstrom. Numerical results only.\n"
        "https://github.com/marcusklasson/GroceryStoreDataset\n"
        + (ROOT / "tools" / "packs" / "KLASSON_LICENSE.txt").read_text(encoding="utf-8")
    )
    sections.append(
        "Multi-sensor Dataset of Multiple Sequential Human-to-Human Object Handovers in Shelving "
        "and Un-shelving Tasks. Alap Kshirsagar, Raphael Fortuna, Zhiming Xie and Guy Hoffman.\n"
        "Zenodo (2023), https://doi.org/10.5281/zenodo.7895500\n"
        "https://creativecommons.org/licenses/by/4.0/ (CC BY 4.0)\n"
        "Sightline extracts stills, masks shelf regions and encodes lossless WebP. "
        "View selection, overlays and interpretations are ours. No endorsement implied."
    )
    sections.append(
        "METRIC — Multi-Eye to Robot Indoor Calibration Dataset. Davide Allegro, Matteo Terreran "
        "and Stefano Ghidoni. https://doi.org/10.5281/zenodo.7976757\n"
        "https://creativecommons.org/licenses/by/4.0/ (CC BY 4.0)\n"
        "Real ChArUco recordings, small workcell, L515 camera 1, frames 0012 and 0157. "
        "Two unmodified PNGs shown with a cropped viewport and overlays. "
        "Camera and pose data subset, marker detection and numerical analysis. No endorsement implied."
    )
    sections.append(
        "Gaze4HRI, Sezer et al. https://gazeforhri.github.io/\n"
        "https://creativecommons.org/licenses/by/4.0/ (CC BY 4.0)\n"
        "We paired two tabletop targets, synchronized measurements, varied masking, order "
        "and image size, and calculated new results. No source pictures are included.\n"
        "CPU comparison using Intel Open Model Zoo, gaze-estimation-adas-0002.\n"
        "https://github.com/openvinotoolkit/open_model_zoo"
    )
    sections.append(
        "MERL Shopping Dataset © 2016 Mitsubishi Electric Research Laboratories. "
        "Only aggregate activity results are included. B. Singh, T. K. Marks, M. Jones, "
        "O. Tuzel and M. Shao, CVPR 2016. https://doi.org/10.1109/CVPR.2016.216\n"
        "https://www.merl.com/research/highlights/merl-shopping-dataset\n"
        "Argus Science (2026). ET3Space workcell: gaze during targets, head movement and pick and place. "
        "Hugging Face dataset argus-science/et3space-workcell. © 2026 Argus Science LLC. "
        "Sightline cropped, muted and transcoded the overhead transfer sequence and added timing "
        "annotations and aggregate checks from numeric measurements. "
        "Hand point estimates from Google MediaPipe Hand Landmarker.\n"
        "https://huggingface.co/datasets/argus-science/et3space-workcell\n"
        "https://creativecommons.org/licenses/by/4.0/ (CC BY 4.0)"
    )
    sections.append(
        "João Diogo Falcão, Carlos Ruiz, Rahul S Hoskeri, Adeola Bannis, Shijia Pan, "
        "Hae Young Noh & Pei Zhang (2020). Data Visualization of Weight Sensor and "
        "Event Detection of Aifi Store. Zenodo. https://doi.org/10.5281/zenodo.4300738\n"
        "CC BY 4.0 https://creativecommons.org/licenses/by/4.0/\n"
        "Sightline cropped and resized ten shelf pictures, sampled scale readings, "
        "calculated medians and added annotations. The source authors do not endorse these readings."
    )
    sections.append((ROOT / "tools" / "packs" / "ZXING_NOTICE.txt").read_text(encoding="utf-8"))
    sections.append(
        "ArteLab Medium Barcode 1D Collection, Università degli Studi dell’Insubria. "
        "Zamberletti, Gallo, Carullo & Binaghi (2011), Neural Image Restoration for "
        "Decoding 1-D Barcodes Using Common Camera Phones.\n"
        "https://artelab.dista.uninsubria.it/downloads/datasets/barcode/"
        "medium_barcode_1d/medium_barcode_1d.html\n"
        "https://creativecommons.org/licenses/by/3.0/ (CC BY 3.0)\n"
        "Sightline independently scored readings and replaced product identifiers "
        "with group numbers. No archive photos or references are bundled."
    )
    return "\n\n".join(sections)


def photo_handbook() -> dict:
    """Keep the offline prompt and all valid answers in sync with the API."""
    grids = {}
    for rows in range(1, 5):
        for cols in range(1, 5):
            layout = Layout(
                rows=rows,
                cols=cols,
                names={},
                corners=((0.4, 0), (1, 0), (1, 1), (0.4, 1)),
                head=(0.1, 0.1, 0.3, 0.3),
            )
            grids[f"{rows}x{cols}"] = {
                "choices": review._choices(layout),
                "prompt": review.prompt(layout, "CHECK_HERE"),
            }
    return {"version": review.VERSION, "grids": grids}


def _untimed(study: dict) -> dict:
    """Zero means no installation time in the static library. Keep study evidence intact."""
    study["created"] = 0
    if "media" in study:  # Catalog entries have only a media ID.
        study["media"]["created"] = 0
    for run in study["runs"]:
        run["created"] = 0
    return study


def snapshot(demo: Path, *, require_full: bool = True) -> dict:
    routes = {}
    assets = {}

    def add(url: str, mime: str, body: bytes):
        assets[url] = {"type": mime, "data": encoded(body)}

    routes[EXAMPLE_ROUTE] = public_visit(demo)
    study = load_study(demo / "encounters", verify_media=True)
    for case in study.films:
        for mode in MODES:
            routes[f"{EXAMPLE_ROUTE}/{case}/{mode}"] = replay(study, case, mode)
    for asset, (filename, mime) in SHOWCASE.items():
        add(f"{EXAMPLE_ROUTE}/{asset}", mime, (demo / "encounters" / filename).read_bytes())

    with TemporaryDirectory() as folder:
        store = Store(Path(folder), demo)
        install_demo(store)
        # The disposable library reads newest first. Use installation order even
        # when clock readings tie or go backwards, then clear these sort keys.
        with store.connection(write=True) as con:
            con.execute("UPDATE studies SET created = rowid")
            con.execute("UPDATE runs SET created = rowid")
        entries = [_untimed(entry) for entry in store.catalog()]
        if {r["id"] for r in entries} != set(SAMPLES.values()) or any(not r["demo"] for r in entries):
            raise ValueError("Showcase requires the complete set of synthetic studies.")
        routes["/api/catalog"] = {
            "photo_study": examples.available(demo),
            "gaze": False,
            "detector": False,
            "astra": False,
            "device": "cpu",
            "gaze_error": None,
            "studies": entries,
        }
        for sid in SAMPLES.values():
            study = _untimed(store.detail(sid))
            base = f"/api/studies/{sid}"
            media = f"/api/media/{study['media_id']}"
            routes[base] = study
            clip = store.clip(sid)
            if not study["runs"]:
                raise ValueError("No measured runs in this scene.")
            add(media + "/video.mp4", "video/mp4", clip.path.read_bytes())
            add(media + "/frame.webp", "image/webp", clip.path.with_suffix(".webp").read_bytes())
            add(base + "/guide.png", "image/png", guide_image(clip))
            for run in study["runs"]:
                if run["status"] != "done" or not run["bundled"]:
                    raise ValueError("Only finished and bundled results may be published.")
                routes[base + "/summary/" + run["id"]] = packet(store, sid, run["id"])
                item = export_run(study, run["id"])
                prefix = base + "/export/" + run["id"]
                routes[prefix + ".json"] = item
                add(prefix + ".csv", "text/csv", csv_run(item).encode("utf-8"))
        routes["/api/photo-handbook"] = photo_handbook()
        if examples.available(demo):
            cases = examples.photo_study(store)
            routes["/api/photo-study"] = cases
            for case in cases["photos"]:
                photo = examples.picture_path(demo, case["sid"], case["ms"])
                add(case["asset"], "image/jpeg", photo.read_bytes())
            routes["/api/visit-study"] = examples.visit_study(ROOT, demo)
            for t in examples.sample_times(20_000):
                add(
                    f"/api/visit-study/{t}.jpg",
                    "image/jpeg",
                    examples.rotated_picture(demo, t).read_bytes(),
                )
        comparison = sensitivity(store)
        for side in ("first", "second"):
            _untimed(comparison[side])
        routes["/api/sensitivity"] = comparison
        routes["/api/transfer"] = transfer(ROOT)
        routes["/api/batch-study"] = examples.batch_study(ROOT)
        for key, stem in (
            ("benchmark", "gaze-results"),
            ("paired", "paired-results"),
            ("full-comparison", "full-comparison"),
            ("diagnostics", "diagnostics"),
            ("survey-study", "survey-results"),
            ("rows-study", "rows-results"),
            ("camera-study", "camera-results"),
            ("comparison-control", "comparison-control"),
        ):
            file = ROOT / "docs" / (stem + ".json")
            if key == "full-comparison" and not require_full and not file.exists():
                continue
            routes["/api/" + key] = json.loads(file.read_bytes())
    add("/mark.svg", "image/svg+xml", (ROOT / "public" / "mark.svg").read_bytes())
    add("/api/pose.wasm", "application/wasm", (ROOT / "spatial" / "sightline_pose.wasm").read_bytes())
    for file, (path, mime) in REGISTRATION.items():
        if file != "credits.txt":
            add("/api/registration/" + file, mime, (ROOT / path).read_bytes())
    for file, (path, mime) in INTERACTIONS.items():
        add("/api/interactions/" + file, mime, (ROOT / path).read_bytes())
    add("/notices.txt", "text/plain", third_party().encode())
    return {"json": routes, "assets": assets}


def _standalone(data: dict) -> tuple[dict, str, str]:
    """Keep binary payloads outside JSON, with landing media before the app module."""
    assets, landing, remaining = {}, [], []
    for path, item in data["assets"].items():
        if path == "/mark.svg":  # Also used as a data URL in the head.
            assets[path] = item
            continue
        raw = base64.b64decode(item["data"], validate=True)
        key = f"sightline-media-{len(landing) + len(remaining)}"
        assets[path] = {"type": item["type"], "base85": key}
        if item["type"] in {"text/plain", "text/csv", "application/wasm"}:
            raw = gzip.compress(raw, mtime=0)
            assets[path]["encoding"] = "gzip"
        # RFC 1924's alphabet except ':' replaces '<' to prevent HTML script delimiters.
        packed = base64.b85encode(raw).decode("ascii").replace("<", ":")
        tags = landing if path in LANDING_MEDIA else remaining
        tags.append(f'<script type="application/octet-stream" id="{key}">{packed}</script>')
    return {**data, "assets": assets}, "".join(landing), "".join(remaining)


def inline_html(data: dict, *, dist: Path, landing: str = "", remaining: str = "") -> str:
    js = list((dist / "assets").glob("*.js"))
    css = list((dist / "assets").glob("*.css"))
    if len(js) != 1 or len(css) != 1:
        raise ValueError("The reviewer build must contain one script and one stylesheet.")
    script = js[0].read_text(encoding="utf-8")
    style = css[0].read_text(encoding="utf-8")
    for font in (dist / "assets").glob("*.woff2"):
        style = style.replace(
            "/assets/" + font.name, "data:font/woff2;base64," + encoded(font.read_bytes())
        )
    if "/assets/" in style or "</style" in style.lower() or "</script" in script.lower():
        raise ValueError("Unexpected build outputs. Check asset references before distributing.")
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    icon = "data:image/svg+xml;base64," + data["assets"]["/mark.svg"]["data"]
    media = "blob: 'self'" if data.get("files") else "blob:"
    connect = "'self'" if data.get("files") else "'none'"
    module = encoded(hashlib.sha256(script.encode("utf-8")).digest())
    # Inline modules normally defer until the entire document is parsed.
    async_attr = " async" if remaining else ""
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"/>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{module}' 'wasm-unsafe-eval'; worker-src blob:; style-src 'unsafe-inline'; img-src data: {media}; media-src {media}; font-src data:; connect-src {connect}; base-uri 'none'; form-action 'none'"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<meta name="referrer" content="no-referrer"/>
<link rel="icon" href="{icon}"/>
<title>Sightline · Shopper video report</title>
<style>{style}</style>
</head><body><div id="root"></div>
<script type="application/json" id="sightline-demo">{payload}</script>{landing}
<script type="module"{async_attr}>{script}</script>{remaining}
</body></html>"""


def build(demo: Path, output: Path, *, require_full=True):
    data, landing, remaining = _standalone(snapshot(demo, require_full=require_full))
    with TemporaryDirectory(prefix="sightline-review-") as directory:
        subprocess.run(
            ["node", "scripts/web-site.mjs", directory, "--standalone"],
            cwd=ROOT,
            check=True,
            timeout=120,
        )
        page = inline_html(data, dist=Path(directory), landing=landing, remaining=remaining)
    output.parent.mkdir(exist_ok=True, parents=True)
    output.write_text(page, encoding="utf-8", newline="\n")
    print(f"Standalone demo: {output} ({output.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    build(ROOT / "demo", parser.parse_args().output)
