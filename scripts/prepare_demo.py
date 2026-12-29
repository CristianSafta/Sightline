"""Package validated synthetic media. Never makes external inference requests."""

import argparse
import json
import time
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from sightline import astra, gaze
from sightline.contracts import Analysis, Clip, Layout
from sightline.demo import fixture_key
from sightline.frames import handoff
from sightline.geometry import guide_image
from sightline.media import inspect_movie
from sightline.metrics import report


def write_json(path: Path, payload):
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def codex_review(clip: Clip, reply: Path, folder: Path) -> Analysis:
    """Attach a blind Codex reading to its exact image inputs. No claim of API verification."""
    result = astra.parse_manual(clip, reply.read_text(encoding="utf-8-sig"))
    with ZipFile(BytesIO(handoff(clip))) as archive:
        for member in archive.namelist():
            if (reply.parent / member).read_bytes() != archive.read(member):
                raise SystemExit(f"The supplied input differs from the prepared frame set: {member}")
        profile = json.loads(archive.read("frames.json"))
        prompt = archive.read("prompt.txt").decode()
    result.model = "GPT-6.3 Astra · Codex frames"
    result.metadata.update(
        source="codex_frame_review",
        session_model="gpt-6.3-astra",
        protocol="sightline-frames-v1",
        supplied_frames=len(profile["frames"]),
        frame_interval_ms=profile["interval_ms"],
        notes="Blinded Codex reading. Session model inherited by an isolated reader. No API receipt or independent frame-use log.",
    )
    answer = json.loads(reply.read_text(encoding="utf-8-sig"))
    write_json(folder / "frame-review.json", {"inputs": profile, "prompt": prompt, "answer": answer})
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path, default=Path("demo"))
    cli.add_argument("--local", action="store_true", help="Compute a fresh Gaze-LLE run.")
    cli.add_argument(
        "--detector", action="store_true", help="Also measure Gaze-LLE with detector-based tracking."
    )
    imported = cli.add_mutually_exclusive_group()
    imported.add_argument("--manual", type=Path, help="Optional unverified JSON answer to package.")
    imported.add_argument(
        "--codex", type=Path, help="Measured blind reply stored beside the exact supplied inputs."
    )
    cli.add_argument(
        "--codex-video", type=Path, help="Bind an isolated Codex video review and its timestamp notes."
    )
    cli.add_argument(
        "--frames", type=Path, help="Write the same frame inputs as the app's manual review ZIP."
    )
    cli.add_argument("--handoff", type=Path, help="Write PNG guide and manual prompt to this folder.")
    args = cli.parse_args()
    folder = args.folder
    path = folder / "scene.mp4"
    movie = inspect_movie(path)
    scene = json.loads((folder / "scene.json").read_text(encoding="utf-8-sig"))
    if scene["duration_ms"] != movie.duration_ms:
        raise SystemExit("The clip and reference disagree on duration.")
    clip = Clip(path, movie.duration_ms, Layout.model_validate(scene["layout"]))
    if args.frames:
        # Only extract archives we generated in this process.
        with ZipFile(BytesIO(handoff(clip))) as archive:
            archive.extractall(args.frames)
    if args.handoff:
        args.handoff.mkdir(parents=True, exist_ok=True)
        (args.handoff / "guide.png").write_bytes(guide_image(clip))
        (args.handoff / "prompt.txt").write_text(astra.manual_prompt(clip), encoding="utf-8")
    ref = []
    for t in clip.times_ms():
        active = [r["zone"] for r in scene["labels"] if r["start_ms"] <= t < r["end_ms"]]
        if len(active) != 1:
            raise SystemExit(f"Bad reference at {t} ms")
        ref.append(active[0])
    key = fixture_key(clip.layout, movie)
    manifest = folder / "manifest.json"
    previous = json.loads(manifest.read_bytes()) if manifest.exists() else {}
    runs = (
        {r.get("variant", r["method"]): r for r in previous.get("runs", [])}
        if previous.get("key") == key
        else {}
    )

    def add(method: str, result: Analysis, elapsed: int | None, variant: str | None = None):
        result.check(clip)
        result.metadata["fixture_key"] = key
        variant = variant or method
        filename = variant + ".json"
        write_json(folder / filename, result.model_dump())
        runs[variant] = {"variant": variant, "method": method, "file": filename, "elapsed_ms": elapsed}

    if args.local:
        start = time.monotonic()
        analysis = gaze.analyze(clip, lambda p: print(f"Local {p}%", flush=True))
        add("gaze", analysis, round((time.monotonic() - start) * 1000))
    if args.detector:
        start = time.monotonic()
        analysis = gaze.analyze_detection(clip, lambda p: print(f"Detector {p}%", flush=True))
        add("gaze", analysis, round((time.monotonic() - start) * 1000), "detector")
    if args.manual:
        result = astra.parse_manual(clip, args.manual.read_text(encoding="utf-8-sig"))
        result.metadata["notes"] = "Manual JSON import. Provider and frame coverage are unverified."
        add("manual", result, None)
    if args.codex:
        add("manual", codex_review(clip, args.codex, folder), None)
    if args.codex_video:
        from scripts.video_review import codex_video

        add("manual", codex_video(clip, args.codex_video, folder), None, "video")
    ordered = [runs[k] for k in ("gaze", "detector", "manual", "video") if k in runs]
    for entry in ordered:
        result = Analysis.model_validate_json((folder / entry["file"]).read_bytes())
        if result.metadata.get("fixture_key") != key:
            raise SystemExit("Rebuild the stale example before packaging.")
        print(entry.get("variant", entry["method"]), report(clip, result, ref))
    write_json(manifest, {"movie": asdict(movie), "key": key, "runs": ordered})
    if not ordered:
        print("No observations packaged. Add --local or --manual before distribution.")


if __name__ == "__main__":
    main()
