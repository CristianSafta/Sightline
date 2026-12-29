"""Install the read-only synthetic scene and any reproducible reference runs."""

import hashlib
import json
from pathlib import Path

from sightline.contracts import Analysis, Clip, Layout
from sightline.media import Movie
from sightline.storage import SAMPLES, Missing, Store, now


def fixture_key(layout: Layout, movie: Movie) -> str:
    """Identify a packaged analysis by its movie bytes and complete grid."""
    return hashlib.sha256(layout.model_dump_json().encode() + movie.digest.encode()).hexdigest()


def read_demo(folder: Path) -> tuple[dict, Clip, Movie, list[str]]:
    scene = json.loads((folder / "scene.json").read_text(encoding="utf-8-sig"))
    manifest = json.loads((folder / "manifest.json").read_text())
    movie = Movie(**manifest["movie"])
    clip = Clip(folder / "scene.mp4", movie.duration_ms, Layout.model_validate(scene["layout"]))
    with clip.path.open("rb") as stream:
        if (
            clip.path.stat().st_size != movie.byte_size
            or hashlib.file_digest(stream, "sha256").hexdigest() != movie.digest
        ):
            raise ValueError("The packaged video does not match its manifest.")
    if "key" in manifest and manifest["key"] != fixture_key(clip.layout, movie):
        raise ValueError("The packaged layout and movie do not match their analysis key.")
    if scene["duration_ms"] != movie.duration_ms:
        raise ValueError("The packaged reference has a different duration.")
    intervals = scene["labels"]
    end = 0
    for span in intervals:
        if (
            span["start_ms"] != end
            or span["end_ms"] <= end
            or span["zone"] not in {*clip.layout.zones, "unknown", "off"}
        ):
            raise ValueError("The packaged reference has a gap, overlap or invalid target.")
        end = span["end_ms"]
    if end != movie.duration_ms:
        raise ValueError("The packaged reference does not cover the movie.")
    labels = [
        next(r["zone"] for r in intervals if r["start_ms"] <= t < r["end_ms"]) for t in clip.times_ms()
    ]
    return scene, clip, movie, labels


def install_demo(store: Store):
    if store.demo is None:
        return
    for mid, sid in reversed(SAMPLES.items()):
        folder = store.path(mid).parent
        if (folder / "manifest.json").is_file():
            _install(store, folder, mid, sid)


def _install(store: Store, folder: Path, mid: str, sid: str):
    scene, clip, movie, labels = read_demo(folder)
    try:
        existing = store.media(mid)
        if existing["digest"] != movie.digest:
            raise RuntimeError("The bundled clip changed. Use a new SIGHTLINE_HOME for this release.")
    except Missing:
        store.add_media(mid, movie, demo=True)
    try:
        current = store.detail(sid)
        if current["reference_kind"] != "scripted" or current["reference"] != labels:
            raise RuntimeError(
                "The scripted targets changed. Use a new SIGHTLINE_HOME for this release."
            )
        if store.clip(sid).layout != clip.layout:
            raise RuntimeError("The bundled layout changed. Use a new SIGHTLINE_HOME for this release.")
    except Missing:
        store.create_study(mid, scene["title"], clip.layout, scripted=labels)
    manifest = json.loads((folder / "manifest.json").read_text())
    for offset, item in enumerate(manifest.get("runs", [])):
        key = item.get("variant", item["method"])
        if key not in {"gaze", "manual", "astra", "video", "detector"}:
            raise ValueError("Unknown bundled analysis type.")
        data = Analysis.model_validate_json((folder / item["file"]).read_bytes()).check(clip)
        if data.metadata.get("fixture_key") != manifest.get("key"):
            raise RuntimeError("This packaged result belongs to a different clip or layout.")
        with store.connection(write=True) as con:
            con.execute(
                "INSERT INTO runs (id,study_id,created,method,status,progress,elapsed_ms,result,bundled) "
                "VALUES (?,?,?,?,'done',100,?,?,1) ON CONFLICT(id) DO UPDATE SET "
                "elapsed_ms=excluded.elapsed_ms,result=excluded.result WHERE runs.bundled=1",
                (
                    sid + "-" + key,
                    sid,
                    now() + offset,
                    item["method"],
                    item["elapsed_ms"],
                    data.model_dump_json(),
                ),
            )
