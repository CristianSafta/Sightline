"""Run one Sightline model and sample schedule on synthetic shopper videos."""

import argparse
import hashlib
import json
import os
import re
import sys
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import av

from sightline.contracts import AnalysisError
from sightline.encounters.models import Reading, Sample, sample_times
from sightline.media import FPS, MAX_BYTES, Movie, normalize

ROOT = Path(__file__).resolve().parents[1]
VARIANTS = (
    "center",
    "gazelle",
    "gazelle-dense",
    "page",
    "page-dense",
    "astra-stills",
    "astra-video",
    "astra-video-dense",
)
SPLITS = ("dev", "test", "all")


def select_cases(cases, split="dev", case_ids=None, limit=None) -> list[dict]:
    """Keep runner and scorer on the same ordered subset, including missing predictions."""
    if split not in SPLITS or (limit is not None and limit < 1):
        raise ValueError("Choose a valid split and a positive limit.")
    requested = set(case_ids or [])
    if len(requested) != len(case_ids or []):
        raise ValueError("Duplicate case selection.")
    selected = []
    seen = set()
    for case in cases:
        name = case["id"]
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", name)
            or name.casefold() in seen
            or case["split"] not in ("dev", "test")
        ):
            raise ValueError("Invalid split, unsafe or duplicate case ID in the manifest.")
        seen.add(name.casefold())
        if split in ("all", case["split"]) and (not requested or name in requested):
            selected.append(case)
    if not selected or (requested and len(selected) != len(requested)):
        raise ValueError("Empty selection or unknown case in this split.")
    return selected[:limit]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_video(root: Path, case: dict) -> bytes:
    path = root / "videos" / f"{case['id']}.mp4"
    if case["video"] != f"videos/{path.name}" or path.resolve() != path:
        raise ValueError("Expected a local video inside the dataset.")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or _sha(raw) != case["sha256"]:
        raise ValueError("Source video size or SHA-256 mismatch.")
    return raw


def verify_clock(case: dict, duration_ms: int, pts: list) -> None:
    """Accept MP4 end rounding only with every presentation time and schedule intact."""
    expected = case["duration_ms"]
    if abs(expected - duration_ms) != 1 or expected != round(case["frames"] * 1000 / FPS):
        raise ValueError("Unexpected normalized movie duration.")
    for dense in (False, True):
        if sample_times(duration_ms, every_frame=dense) != sample_times(expected, every_frame=dense):
            raise ValueError("Changed sample times.")
    if len(pts) != case["frames"] or any(p is None or p * FPS != i for i, p in enumerate(pts)):
        raise ValueError("Changed decoded frames.")


def presentation_times(path: Path) -> list:
    with av.open(path) as stream:
        return [
            f.pts * f.time_base if f.pts is not None and f.time_base is not None else None
            for f in stream.decode(video=0)
        ]


def _predict(variant: str, path: Path, movie: Movie, key: str) -> Reading:
    # The only inputs are a generically named silent movie and its playback clock.
    # Keep case identifiers, scenario, split, shopper and answer files out of every call.
    dense = variant.endswith("-dense")
    every = dense and not variant.startswith("astra-")
    times = sample_times(movie.duration_ms, every_frame=every)

    def progress(*_):
        pass

    if variant == "center":
        reading = Reading(
            model="Image center",
            gaze=[Sample(ms=t, state="target", x=0.5, y=0.5) for t in times],
            frames=len(times),
        )
    elif variant.startswith("astra-"):
        from sightline.encounters import cloud, native

        if not key:
            raise ValueError("Missing API approval or key.")
        if variant == "astra-stills":
            reading = cloud.analyze(path, times, progress, lambda: key, movie.digest)
        else:
            # Keep the preregistered v3 study at 12 checks and a single paid request.
            reading = native.analyze(
                path, times, progress, lambda: key, movie.digest, every_frame=dense, study=True
            )
            if reading.video is None:
                raise ValueError("Missing native video evidence.")
        return reading.checked(movie.duration_ms, "astra")
    else:
        from sightline.encounters import local

        reading = local.analyze(path, times, progress, local_model=variant.removesuffix("-dense"))
    return reading.checked(movie.duration_ms, "local", every_frame=every)


def _identity(variant: str, manifest: bytes) -> dict:
    """Refuse to pool predictions when the dataset, model, device or pipeline changes."""
    files = ["media.py", "encounters/models.py"]
    settings = {}
    if variant.startswith("astra-"):
        files += ["astra/protocol.py", "astra/evidence.py", "encounters/cloud_protocol.py"]
        files += ["encounters/cloud_frames.py", "encounters/cloud.py"]
        if variant.startswith("astra-video"):
            files += ["encounters/native.py", "encounters/native_protocol.py"]
    elif variant != "center":
        from sightline.__main__ import auto_device
        from sightline.gaze import page, page_intel

        auto_device()
        settings["detector_device"] = os.getenv("SIGHTLINE_DEVICE", "cpu").strip().lower()
        if variant.startswith("page"):
            settings["page_gpu"] = page_intel.enabled(page.directory())
        files += ["sampling.py", "encounters/local.py", "encounters/motion.py"]
        files += [f"gaze/{p.name}" for p in sorted((ROOT / "sightline/gaze").glob("*.py"))]
    return {
        "version": 1,
        "variant": variant,
        "manifest_sha256": _sha(manifest),
        "runner_sha256": _sha(Path(__file__).read_bytes()),
        "pipeline_sha256": _sha(b"".join((ROOT / "sightline" / f).read_bytes() for f in files)),
        "pyav": av.__version__,
        **settings,
    }


def _bind(output: Path, identity: dict):
    output.mkdir(parents=True, exist_ok=True)
    stamp = output / "_run.json"
    if stamp.exists():
        if json.loads(stamp.read_bytes()) != identity:
            raise ValueError("Run identity changed. Choose a fresh --output directory.")
    else:
        if any(output.iterdir()):
            raise ValueError("The output directory already contains unrelated files.")
        with stamp.open("x", encoding="utf-8") as stream:
            json.dump(identity, stream, indent=2)
    (output / "_status").mkdir(exist_ok=True)


def _receipt(path: Path, row: dict):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _case(root, output, variant, key, manifest, case) -> tuple[dict, bool]:
    name = case["id"]
    prediction = output / f"{name}.json"
    receipt = output / "_status" / prediction.name
    source = _read_video(root, case)
    if receipt.exists():
        previous = json.loads(receipt.read_bytes())
        if previous.get("sha256") != case["sha256"] or previous.get("id") != name:
            raise ValueError("Input receipt mismatch.")
        if previous["state"] in ("complete", "partial"):
            if _sha(prediction.read_bytes()) != previous["prediction_sha256"]:
                raise ValueError("Prediction SHA-256 mismatch.")
            return previous, True
        if key:
            raise ValueError("An earlier paid attempt is unresolved. Check usage and upload deletion.")
    if prediction.exists():
        raise ValueError("Refusing to overwrite a prediction without a completed receipt.")

    started = monotonic()
    row = {"id": name, "sha256": case["sha256"], "state": "started"}
    with TemporaryDirectory() as folder:
        path = Path(folder) / "silent.mp4"
        movie = normalize(BytesIO(source), path)
        if (movie.width, movie.height) != (manifest["width"], manifest["height"]) or len(
            sample_times(movie.duration_ms, every_frame=True)
        ) != case["frames"]:
            raise ValueError("Normalized dimensions or timeline disagree with the manifest.")
        if movie.duration_ms != case["duration_ms"]:
            verify_clock(case, movie.duration_ms, presentation_times(path))
            row["normalized_duration_ms"] = movie.duration_ms

        row["normalized_sha256"] = movie.digest
        # Claim a paid attempt exclusively before the first possible network call.
        with receipt.open("x" if key else "w", encoding="utf-8") as stream:
            json.dump(row, stream)
        try:
            reading = _predict(variant, path, movie, key)
        except Exception as exc:
            # Never log a provider body, key, local path or third-party exception message.
            row.update(
                state="failed",
                error=type(exc).__name__,
                elapsed_ms=round((monotonic() - started) * 1000),
            )
            _receipt(receipt, row)
            if key:
                raise ValueError("Paid attempt failed. Check API usage and upload deletion.") from None
            if isinstance(exc, AnalysisError):
                raise
            raise ValueError(f"Local inference failed ({type(exc).__name__}).") from None

    payload = (reading.model_dump_json() + "\n").encode()
    with prediction.open("xb") as stream:
        stream.write(payload)
    partial = bool(key) and (not reading.gaze or reading.events is None)
    row.update(
        state="partial" if partial else "complete",
        elapsed_ms=round((monotonic() - started) * 1000),
        prediction_sha256=_sha(payload),
    )
    if key:
        row.update(cost_usd=reading.cost_usd, requests=reading.requests)
        if reading.video:
            row["remote_deleted"] = reading.video.remote_deleted
    _receipt(receipt, row)
    return row, False


def run(args) -> int:
    variant = args.variant
    root = args.root.resolve()
    output = args.output or ROOT / "output" / "shopbench" / variant
    medium = variant.split("-")[1] if variant.startswith("astra-") else None
    if medium != args.approve_paid:
        if medium:
            raise ValueError(f"Paid OpenAI API use requires --approve-paid {medium}. No submission.")
        raise ValueError("Choose an Astra variant to use --approve-paid.")
    raw = (root / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    if manifest["version"] != 1 or manifest["fps"] != FPS:
        raise ValueError("Expected the 12 fps ShopBench v1 manifest.")
    cases = select_cases(manifest["cases"], args.split, args.case, args.limit)
    key = ""
    if medium:
        from sightline.astra.client import _key

        key = _key()
        if not key:
            raise ValueError("Set OPENAI_API_KEY in the environment for an approved run. No submission.")
    _bind(output, _identity(variant, raw))
    print(f"{variant} | {len(cases)} selected | {output}", flush=True)
    cached = complete = partial = failed = 0
    spent = 0.0
    for i, case in enumerate(cases, 1):
        prefix = f"[{i}/{len(cases)}] {case['id']}"
        try:
            row, resumed = _case(root, output, variant, key, manifest, case)
        except (ValueError, OSError, AnalysisError) as error:
            failed += 1
            print(f"{prefix} failed | {error}", file=sys.stderr, flush=True)
            if medium:
                break
            continue
        cached += resumed
        complete += row["state"] == "complete"
        partial += row["state"] == "partial"
        info = "cached" if resumed else f"{row['elapsed_ms'] / 1000:.2f} s"
        print(f"{prefix} {row['state']} | {info}", flush=True)
        if medium:
            if row["cost_usd"] is None or row.get("remote_deleted") is False:
                print("Stopped. Check API usage and upload deletion before continuing.", file=sys.stderr)
                return 1
            if not resumed:
                spent += row["cost_usd"]
                print(f"New estimated usage ${spent:.6f}", flush=True)
    print(f"{complete} complete, {partial} partial, {failed} failed, {cached} reused of {len(cases)}.")
    return int(complete != len(cases))


def main(argv=None) -> int:
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("variant", choices=VARIANTS)
    cli.add_argument("--root", type=Path, default=ROOT / "demo" / "shopbench")
    cli.add_argument("--output", type=Path, help="One directory per variant (output/shopbench/VARIANT)")
    cli.add_argument("--split", choices=SPLITS, default="dev")
    cli.add_argument(
        "--case", action="append", help="Restrict to this case ID. Repeat to select several."
    )
    cli.add_argument(
        "--limit", type=int, help="Take the first N selected cases, including cached results."
    )
    cli.add_argument(
        "--approve-paid",
        choices=("stills", "video"),
        help="Approve sending selected pictures or entire silent videos to the paid OpenAI API.",
    )
    args = cli.parse_args(argv)
    try:
        return run(args)
    except (KeyError, TypeError, ValueError, OSError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
