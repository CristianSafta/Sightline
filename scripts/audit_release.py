"""Recheck all included films and submitted decisions. No weights, network or user library."""

from __future__ import annotations

import hashlib
import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import av
from PIL import Image

from scripts.action_check import verify as verify_actions
from scripts.after_check import verify as verify_after
from scripts.archives import CHOICES, verify_record
from scripts.attention_order import verify as verify_order
from scripts.batch_score import verify as verify_batch
from scripts.can_films import verify as verify_films
from scripts.can_score import verify as verify_can
from scripts.chains_check import verify as verify_chains
from scripts.clip_study import verify as verify_clip
from scripts.comparison_control import verify as verify_control
from scripts.confirm_score import verify as verify_confirmation
from scripts.customer_check import verify as verify_shopper
from scripts.delayed_check import verify as verify_delayed
from scripts.elevation_check import recount as recount_elevation
from scripts.encounter_demo import public_visit
from scripts.encounter_density import score as score_density
from scripts.encounter_native_reach import audit as audit_native_reach
from scripts.encounter_video import score as score_video
from scripts.events_check import verify as verify_shelf_events
from scripts.field_policy import verify as verify_fallback
from scripts.field_score import verify as verify_field
from scripts.fixture_check import verify as verify_fixtures
from scripts.gaze_refresh import verify as verify_refresh
from scripts.glance_check import verify as verify_glance
from scripts.hand_check import verify as verify_hand_timing
from scripts.head_check import verify as verify_head_control
from scripts.inspection_study import verify as verify_inspections
from scripts.kit_lift_check import verify as verify_lift
from scripts.mogaze_check import verify as verify_mogaze
from scripts.path_control import verify as verify_path_control
from scripts.path_score import verify as verify_path
from scripts.photo_examples import verify as verify_photos
from scripts.photo_recount import verify as recount_photos
from scripts.placement_score import verify as verify_placement
from scripts.reach_check import verify as verify_reach
from scripts.recheck import verify as verify_counts
from scripts.referent_check import verify as verify_referent
from scripts.render_check import verify as verify_rig
from scripts.robustness import verify as verify_robustness
from scripts.rows_score import verify as verify_rows
from scripts.scale_check import verify as verify_scale
from scripts.shelf_scale_check import verify as verify_shelf_scale
from scripts.stream_check import verify as verify_stream
from scripts.survey_score import verify as verify_survey
from scripts.triage_check import verify as verify_triage
from scripts.turn_check import recount as recount_turns
from scripts.video_review import normalize_log
from scripts.virtual_check import verify as verify_virtual
from scripts.visit_replies import verify as verify_replies
from scripts.visit_score import verify as verify_visits
from scripts.visit_timing import verify as verify_timing
from scripts.windows_check import verify as verify_windows
from scripts.workcell_check import verify as verify_workcell
from sightline import astra
from sightline.app import ROOT
from sightline.contracts import Analysis, Clip
from sightline.demo import install_demo, read_demo
from sightline.encounters.examples import load_study
from sightline.examples import SOURCES, photo_study
from sightline.frames import handoff
from sightline.geometry import guide_image
from sightline.inspection.examples import validate as verify_cases
from sightline.metrics import report
from sightline.research import transfer
from sightline.sensitivity import sensitivity
from sightline.storage import SAMPLES, Store
from tools.aisle.encoder import verify as verify_aisle_encoder
from tools.aisle.gallery import verify as verify_aisle_gallery
from tools.aisle.score import verify as verify_aisle
from tools.angles.gallery import verify as verify_angle_gallery
from tools.angles.score import verify as verify_angles
from tools.barcodes.score import verify as verify_barcode
from tools.domain.anchors import verify as verify_anchors
from tools.domain.audit import verify as verify_domain
from tools.domain.portal import verify as verify_portal
from tools.domain.robot import verify as verify_robot
from tools.elevation.report import verify as verify_elevation_intervals
from tools.elevation.routing import verify as verify_elevation_routing
from tools.metric.challenge import verify as verify_metric
from tools.owl.replay import verify as verify_owl
from tools.packs.ocr import verify_ocr
from tools.packs.score import verify as verify_cartons
from tools.scene.revisit.run import verify as verify_cameras
from tools.soup.diagnostic import verify as verify_print
from tools.soup.gallery import verify as verify_gallery
from tools.soup.robustness import verify as verify_margins
from tools.soup.score import verify as verify_recovery
from tools.track.summary import verify as verify_tracking
from tools.turn_pairs.report import verify as verify_turn_intervals


def require(test, message):
    if not test:
        raise ValueError(message)


def audit_video_log(clip: Clip, record: dict):
    # Re-validate the condensed notes with the same bounds as the initial import.
    pages = []
    for page in record["pages"]:
        times = [ms / 1000 for ms in page["returned_ms"]]
        pages.append(
            {
                "requested": dict(
                    window_seconds=[page["start_s"], page["end_s"]],
                    fps=page.get("fps", record["fps"]),
                    modalities=["frames"],
                    resolution={"width": page["width"], "height": page["height"]},
                ),
                "returned": dict(
                    timestamp_basis=page.get("timestamp_basis", record["timestamp_basis"]),
                    reported_frame_count=len(times),
                    image_count=len(times),
                    frame_timestamps_seconds=times,
                ),
            }
        )
    log = normalize_log(
        {
            "metadata": dict(
                duration_seconds=clip.duration_ms / 1000,
                has_audio=False,
                width=1280,
                height=720,
                source_fps=24,
            ),
            "requested_midpoints_ms": clip.times_ms(),
            "pages": pages,
        },
        clip,
    )
    require(record == log, "The condensed video review log is inconsistent.")


def audit_movie(clip: Clip):
    with av.open(clip.path) as movie:
        require(
            len(movie.streams) == 1 and len(movie.streams.video) == 1, "Expected one silent video track."
        )
        stream = movie.streams.video[0]
        require(
            (
                stream.codec_context.width,
                stream.codec_context.height,
                stream.average_rate,
                stream.codec_context.name,
            )
            == (1280, 720, 24, "h264"),
            "Unexpected master format.",
        )
        count = 0
        for frame in movie.decode(video=0):
            require(
                frame.pts is not None and frame.pts * frame.time_base * 24 == count,
                f"Incorrect presentation time at frame {count}.",
            )
            count += 1
        require(count * 1000 == clip.duration_ms * 24, "Incomplete movie.")
    for path in (clip.path.with_suffix(".webp"), clip.path.parent / "empty.webp"):
        with Image.open(path) as image:
            require(image.size == (1280, 720) and image.format == "WEBP", "Incorrect shelf preview.")
            image.load()


def audit_reviews(clip: Clip, folder: Path, movie_digest: str, runs: dict[str, Analysis]):
    frames = json.loads((folder / "frame-review.json").read_bytes())
    video = json.loads((folder / "video-review.json").read_bytes())
    require(video["movie_sha256"] == movie_digest, "Wrong movie in video notes.")
    require(
        video["guide_sha256"] == hashlib.sha256(guide_image(clip)).hexdigest(),
        "The video guide changed.",
    )
    require(video["prompt"] == astra.manual_prompt(clip), "The video prompt changed.")
    audit_video_log(clip, video["reader_log"])
    with ZipFile(BytesIO(handoff(clip))) as archive:
        require(
            frames["inputs"] == json.loads(archive.read("frames.json")),
            "Sampled times, frame bytes, guide or prompt changed. Check the locked image libraries.",
        )
        require(frames["prompt"] == archive.read("prompt.txt").decode(), "The frame prompt changed.")
    for key, source, notes in (
        ("manual", "codex_frame_review", frames),
        ("video", "codex_video_review", video),
    ):
        result = runs[key]
        expected = astra.parse_manual(clip, json.dumps(notes["answer"]))
        meta = result.metadata
        require(
            expected.observations == result.observations and expected.version == result.version,
            f"The saved {key} choices differ from the original submission.",
        )
        require(
            meta["source"] == source
            and meta["verified_frames"] is False
            and meta["clip_check"] == expected.metadata["clip_check"]
            and meta["session_model"] == "gpt-6.3-astra"
            and meta["frame_interval_ms"] == 250,
            f"Inconsistent {key} provenance.",
        )
    log = video["reader_log"]
    actual = runs["video"].metadata
    require(
        actual["reported_frames"] == log["unique_frame_count"]
        and actual["reported_images"] == log["returned_image_count"]
        and actual["reported_pages"] == len(log["pages"])
        and runs["manual"].metadata["supplied_frames"] == len(frames["inputs"]["frames"]),
        "Incorrect image count in bundled review.",
    )


def audit_scene(folder: Path, *, decode=True):
    _, clip, movie, ref = read_demo(folder)
    manifest = json.loads((folder / "manifest.json").read_bytes())
    kinds = {"gaze": "gaze", "detector": "gaze", "manual": "manual", "video": "manual"}
    runs = {}
    scores = {}
    for item in manifest["runs"]:
        key = item.get("variant", item["method"])
        require(
            key not in runs
            and key in kinds
            and item["method"] == kinds[key]
            and item["file"] == key + ".json",
            "Duplicate or mismatched demo variant.",
        )
        analysis = Analysis.model_validate_json((folder / item["file"]).read_bytes()).check(clip)
        require(analysis.metadata["fixture_key"] == manifest["key"], "Stale demo result.")
        if kinds[key] == "gaze":
            require(
                analysis.metadata["tracking"] == ("flow" if key == "gaze" else "detector")
                and item["elapsed_ms"] > 0,
                "Wrong tracker or runtime.",
            )
        else:
            require(item["elapsed_ms"] is None, "Review with an unmeasured runtime.")
        runs[key] = analysis
        m = report(clip, analysis, ref)
        require(
            sum(m["durations"].values()) == movie.duration_ms, "Duration totals do not conserve time."
        )
        scores[key] = {
            k: m[k] for k in ("correct", "answered", "scored", "on_shelf_ms", "dwell_delta_ms")
        }
    require(runs.keys() == kinds.keys(), "Missing measured demo variant.")
    if decode:
        audit_movie(clip)
        audit_reviews(clip, folder, movie.digest, runs)
    return scores


def audit_module(folder: Path, name: str):
    module = (folder / name).read_bytes()
    version = json.loads((folder / "version.json").read_bytes())
    require(
        module.startswith(b"\0asm") and hashlib.sha256(module).hexdigest() == version["sha256"],
        "WebAssembly module and version record disagree.",
    )
    require(
        all(
            str(p).encode() not in module and p.as_posix().encode() not in module
            for p in (ROOT, Path.home())
        ),
        "Local path inside browser module.",
    )
    return version


def audit_spatial(root: Path = ROOT):
    version = audit_module(root / "spatial", "sightline_pose.wasm")
    geometry = json.loads((root / "docs" / "pose-results.json").read_bytes())
    require(
        all(geometry.get(k) == v for k, v in version.items()),
        "Browser and measured camera solvers differ.",
    )
    require(
        geometry["ideal"]["position_error_mm"] < 0.1 and geometry["ideal"]["rms_px"] < 0.005,
        "Ideal camera placement did not pass.",
    )
    marks = audit_module(root / "spatial" / "markers", "sightline_marks_bg.wasm")
    folder = root / "demo" / "registration"
    image = folder / "setup.png"
    with Image.open(image) as photo:
        require(photo.format == "PNG" and photo.size == (1280, 720), "Unexpected registration image.")
        photo.load()
    require((folder / "Sightline-cards.pdf").read_bytes().startswith(b"%PDF-"), "Missing card template.")
    identity = {
        **marks,
        "setup_sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
        "pose_sha256": version["sha256"],
        "schema": "sightline-markers/1",
        "master_size": [1280, 720],
    }
    required = {
        f"{width}-{setting}"
        for width in (1280, 960, 640, 480)
        for setting in ("lossless", "jpeg90", "jpeg60")
    }
    controls = {
        "no-tags": "missing",
        "repeat-TL": "duplicate",
        **{"omit-" + tag: "missing" for tag in ("TL", "TR", "BR", "BL")},
    }
    results = {}
    first = {}
    for study, widths in (("marker-results", {1280}), ("marker-retry", {1280, 960, 640})):
        data = json.loads((root / "docs" / (study + ".json")).read_bytes())
        require(
            all(data.get(k) == v for k, v in identity.items()),
            "Scanner, setup or pose differs from marker study.",
        )
        cases = {r["name"]: r for r in data["records"]}
        require(
            len(cases) == len(data["records"]) and cases.keys() == required | controls.keys(),
            "Unexpected marker trial set.",
        )
        for name, reason in controls.items():
            row = cases[name]
            require(
                row["reason"] == row["expectation"] == reason and "centres_px" not in row,
                "Accepted invalid markers.",
            )
        successes = 0
        for name in required:
            row = cases[name]
            require(
                row["expectation"] == "complete" and name.startswith(str(row["width"]) + "-"),
                "Wrong marker controls.",
            )
            if row["width"] in widths:
                require(
                    row["reason"] is None
                    and row["found"] == ["TL", "TR", "BR", "BL"]
                    and not row["duplicates"]
                    and row["max_error_px"] < 1
                    and row["camera_error_mm"] < 5,
                    "Unexpected marker localization.",
                )
                successes += 1
                if row["width"] == 1280:
                    if first:
                        require(
                            row == dict(first[name], attempts=1),
                            "Retry changed a successful first scan.",
                        )
                else:
                    require(row["attempts"] == 2, "Missing second scan.")
            else:
                require(
                    row["reason"] == "missing" and "centres_px" not in row,
                    "Unexpected low-resolution marker result.",
                )
        results[study] = {
            "accepted": successes,
            "trials": len(required),
            "rejected_controls": len(controls),
        }
        first = cases
    return {"pose": geometry["ideal"], "markers": results}


def audit_acceptance(root: Path):
    source = hashlib.sha256((root / "demo" / "scene.mp4").read_bytes()).hexdigest()
    normalized = set()
    for name, device, backend in (
        ("intel", "Intel GPU", "OpenVINO FP16"),
        ("cpu", "CPU", "PyTorch FP32"),
    ):
        r = json.loads((root / "docs" / f"local-acceptance-{name}.json").read_bytes())
        require(r["source_sha256"] == source, "The round trip used an earlier master.")
        normalized.add(r["normalized_sha256"])
        for key, hits in (("detector", 12), ("flow", 11)):
            arm = r[key]
            require((arm["device"], arm["backend"]) == (device, backend), "Unexpected local device.")
            require(
                (arm["tracked"], arm["scored"], arm["answered"], arm["correct"]) == (40, 31, 13, hits),
                "Local acceptance totals changed.",
            )
    require(
        len(normalized) == 1 and source not in normalized,
        "The two devices must use one normalized recording.",
    )
    return normalized.pop()


def audit(root: Path = ROOT):
    report = audit_spatial(root)
    study = load_study(root / "demo/encounters", verify_media=True)
    scored = score_video(study.model_dump(by_alias=True))
    require(
        scored == json.loads((root / "docs/encounter-video.json").read_bytes()),
        "The video results do not match the eight recorded reports.",
    )
    report["video_comparison"] = scored["totals"]
    density = score_density(
        json.loads((root / "demo/encounters/density-study.json").read_bytes()), study=study
    )
    require(
        density == json.loads((root / "docs/encounter-density.json").read_bytes()),
        "The frame comparison does not match its paired reports.",
    )
    report["frame_comparison"] = density["totals"]
    report["native_reach"] = audit_native_reach(root)
    visit = public_visit(root / "demo")
    report["encounter"] = {
        "source": visit["source"],
        "mapped": {k: row["mapped"] for k, row in visit["lanes"].items()},
        "observations": visit["lanes"]["astra"]["event_count"],
    }
    report["shopper"] = verify_shopper(root)
    report["glance"] = verify_glance(root)
    report["referent"] = verify_referent(root)
    report["photo_recount"] = recount_photos(root)
    elevation = recount_elevation(root)
    report["elevation"] = {
        "results": elevation["counts"]["all"],
        "same_marker": elevation["turns"]["turnSame"]["1/2"],
        "interval": verify_elevation_intervals(root)["intervals"]["visible.right"],
        "second_reader": verify_elevation_routing(root)["fill"]["all"],
    }
    report["shopper_timing"] = verify_timing(root)["all"]
    report["ordered_pairs"] = verify_order(root)["summary"]["row"]["on"]
    report["after_withdrawal"] = verify_after(root)["all"]["full_pairs"]
    report["action_chains"] = verify_chains(root)
    report["head_control"] = verify_head_control(root)
    report["workcell"] = verify_workcell(root)
    report["shelf_scale"] = verify_shelf_scale(root)
    report["shelf_events"] = verify_shelf_events(root)
    report["triage"] = verify_triage(root)
    report["turn_pairs"] = {
        "both": recount_turns(root)["groups"]["all"]["visible"]["states"]["both"],
        "strict": verify_turn_intervals(root)["all"]["visible"]["strict"],
    }
    report["paired_gaze"] = verify_mogaze(root)
    report["delayed_check"] = verify_delayed(root)
    report["virtual_shelf"] = verify_virtual(root)
    report["gaze_refresh"] = verify_refresh(root)
    report["lift_control"] = verify_lift(root)
    report["reach_windows"] = verify_windows(root)["pooled"]
    report["hand_timing"] = verify_hand_timing(root)["pooled"]
    report["automatic_poses"] = verify_replies(root)
    report["reach"] = verify_reach(root)
    report["movement"] = verify_actions(root)
    report["transfer_films"] = verify_films(root)
    report["location_study"] = verify_fixtures(root)
    report["stream"] = verify_stream(root)
    report["can_path"] = verify_path(root)
    report["can_path_control"] = verify_path_control(root)
    report["browser_clips"] = verify_clip(root)
    report["product_tracker"] = verify_tracking(root)
    report["recovery"] = verify_recovery(root)
    report["recovery_motion"] = verify_print(root)
    report["recovery_margins"] = verify_margins(root / "docs/recovery-results.json")
    report["recovery_media"] = verify_gallery(root)
    report["recovery_detectors"] = verify_owl(root)
    report["cartons"] = verify_cartons(root)
    report["carton_ocr"] = verify_ocr(root)
    report["aisle"] = verify_aisle(root)
    report["aisle_crops"] = verify_aisle_gallery(root)
    report["aisle_encoder"] = verify_aisle_encoder(root)
    report["barcode"] = verify_barcode(root)
    report["domain_qr_max_mm"] = verify_domain(root)["runs"]["qr"]["max_domain_error_mm"]
    report["domain_scan_mm"] = verify_portal(root)["nominal"]["max_domain_error_mm"]
    report["domain_trials"] = verify_anchors(root)["trials"]
    report["robot_views"] = verify_robot(root)["photos"]
    report["metric_pairs"] = sum(
        panel["overall"]["attempts"] for panel in verify_metric(root)["panels"].values()
    )
    report["inspection_views"] = len(verify_cameras(root / "demo/revisit")["views"])
    report["inspection_readings"] = verify_inspections(root)
    report["inspection_binding"] = verify_cases(root)[0]
    report["paired_windows"] = len(verify_angles(root)["rows"])
    report["paired_shelf_crops"] = len(verify_angle_gallery(root)["frames"])
    report["shelf_returns"] = verify_can(root)
    scale = verify_scale(root)
    report["qr_scale"] = {key: scale[key] for key in ("earlier", "new")}
    renders = json.loads((root / "docs" / "card-scale.json").read_bytes())["records"]
    for row in (r for r in renders if "render" in r):
        folder = root / "tools" / "scene" / "scale"
        name = row["name"]
        source = (folder / f"{name}.png").read_bytes()
        require(hashlib.sha256(source).hexdigest() == row["render_sha256"], "Changed QR fixture.")
        require(
            json.loads((folder / f"{name}.json").read_bytes()) == row["render"],
            "Changed QR fixture geometry.",
        )
        with Image.open(BytesIO(source)) as photo:
            require(photo.format == "PNG" and photo.size == (1280, 720), "Unexpected QR fixture.")
            photo.load()
    verify_robustness(root)
    report["pair_control"] = [view["pairs"] for view in verify_control(root)["cameras"]]
    report["survey"] = verify_survey(root)["difference_vs_original"]
    report["rows"] = verify_rows(root)["change"]
    report["batch"] = verify_batch(root)
    visits = verify_visits(root)
    report["visits"] = {k: visits[k] for k in ("reports", "queries", "head_changes")}
    report["camera_check"] = verify_field(root)
    report["camera_fallback"] = verify_fallback(root)
    confirmation = verify_confirmation(root)
    report["shelf_confirmation"] = {
        "pooled": confirmation["follow_up"]["all"]["cell"],
        "intervals": confirmation["intervals"],
    }
    placement = verify_placement(root)["pilot"]
    report["placement"] = {k: placement[k] for k in ("n", "suggestible", "suggestible_hits")}
    report["acceptance"] = audit_acceptance(root)
    report["head_tracks"] = verify_rig(root)
    with TemporaryDirectory() as folder:
        store = Store(Path(folder), root / "demo")
        install_demo(store)
        require(
            [s["id"] for s in store.catalog()] == list(SAMPLES.values()),
            "Incorrect demo order or missing study.",
        )
        for mid, sid in SAMPLES.items():
            report[sid] = audit_scene(store.path(mid).parent)
        pairs = sensitivity(store)["pairs"]
        require(
            [p["variant"] for p in pairs] == ["video", "frames", "flow", "detector"],
            "Missing or incompatible pairs.",
        )
        report["swap"] = {p["variant"]: [p["both_right"], p["unchanged"], p["both"]] for p in pairs}
        report["photos"] = {sid: verify_photos(root / "demo", sid) for sid in SOURCES}
        cases = photo_study(store)["photos"]
        require(len(cases) == sum(report["photos"].values()) == 12, "Expected twelve photo cases.")
        require(len({item["jpeg_sha256"] for item in cases}) == 12, "Repeated picture.")
    for key in CHOICES:
        path = root / "docs" / key
        verify_record(path, json.loads(path.read_bytes()))
    checks, errors = verify_counts(root / "docs")
    report["paired_checks"] = len(checks)
    report["session_errors"] = list(errors)
    data = transfer(root)
    intel = json.loads((root / "docs" / "detector-intel.json").read_bytes())
    agreement = intel["decision_agreement"]
    require(
        agreement["scored"] == data["updated"]["images"] == agreement["equal_on_scored"]
        and intel["gaze"] == data["updated"]["gaze"]
        and agreement["total"] == data["updated"]["sampled"],
        "The published detector comparison disagrees with the saved study.",
    )
    report["device_agreement"] = agreement
    return report


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
