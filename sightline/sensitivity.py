"""Paired shelf sensitivity on two renders of the same animation, never unrelated shoppers."""

import json

from .storage import Conflict, Store

_PROFILE_FIELDS = (
    "source",
    "resolved_model",
    "settings",
    "session_model",
    "protocol",
    "frame_interval_ms",
    "sample_ms",
    "minimum_score",
    "backbone_sha256",
    "decoder_sha256",
    "device",
    "backend",
    "tracking",
    "detector_sha256",
    "detector_backend",
    "detector_device",
    "minimum_detection",
)


def _profile(run: dict) -> str | None:
    """Only pair controlled inputs with a compatible estimator and runtime."""
    method = run["method"]
    if run["status"] != "done" or (method != "astra" and not run["bundled"]):
        return None
    result = run["result"]
    meta = result.get("metadata", {})
    if method == "manual" and meta.get("source") not in ("codex_frame_review", "codex_video_review"):
        return None
    if method == "astra" and not meta.get("resolved_model"):
        return None
    return json.dumps(
        [method, result["model"], result["version"], *[meta.get(k) for k in _PROFILE_FIELDS]],
        sort_keys=True,
    )


def _variant(run):
    meta = run.get("result", {}).get("metadata", {}) if run.get("result") else {}
    if run["method"] == "gaze":
        return "detector" if meta.get("tracking") == "detector" else "flow"
    if run["method"] == "manual":
        return "video" if meta.get("source") == "codex_video_review" else "frames"
    return "astra"


def _latest_match(
    first: dict, second: dict, method: str, variant: str | None = None
) -> tuple[dict, dict] | None:
    """Runs are newest first. Keep the latest available match in each study."""
    peers = {}
    for run in second["runs"]:
        if (
            run["method"] == method
            and (variant is None or _variant(run) == variant)
            and (profile := _profile(run)) is not None
        ):
            peers.setdefault(profile, run)
    for run in first["runs"]:
        if (
            run["method"] == method
            and (variant is None or _variant(run) == variant)
            and (profile := _profile(run)) in peers
        ):
            return run, peers[profile]
    return None


def paired_counts(first: list[str], second: list[str], reference: list[str]) -> dict:
    eligible = both = unchanged = both_right = 0
    states = []
    for a, b, ref in zip(first, second, reference, strict=True):
        if ref == "unknown":
            states.append("transition")
            continue
        eligible += 1
        if "unknown" in {a, b}:
            states.append("withheld")
            continue
        both += 1
        unchanged += a == b
        both_right += a == b == ref
        states.append("same" if a == b else "changed")
    return {
        "eligible": eligible,
        "both": both,
        "unchanged": unchanged,
        "changed": both - unchanged,
        "both_right": both_right,
        "states": states,
    }


def sensitivity(db: Store) -> dict:
    a, b = db.detail("demo"), db.detail("rotation")
    if (
        a["windows"] != b["windows"]
        or a["reference"] != b["reference"]
        or a["polygons"] != b["polygons"]
    ):
        raise Conflict("The two renders are not aligned.")
    pairs = []
    for method, variant in (
        ("manual", "video"),
        ("manual", "frames"),
        ("gaze", "flow"),
        ("gaze", "detector"),
        ("astra", "astra"),
    ):
        match = _latest_match(a, b, method, variant)
        if match is None:
            continue
        left, right = match

        def labels(row):
            return [obs["zone"] for obs in row["result"]["observations"]]

        pairs.append(
            {
                "first": left["id"],
                "second": right["id"],
                "method": method,
                "variant": variant,
                **paired_counts(labels(left), labels(right), a["reference"]),
            }
        )
    return {"first": a, "second": b, "pairs": pairs}
