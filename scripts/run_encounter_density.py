"""Opt-in, metered paired run on the four bundled synthetic videos only."""

import argparse
import getpass
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import httpx

from scripts.encounter_pair import DEMO
from sightline.astra.client import _BASE_URL, _delete, _key, _upload_file
from sightline.astra.evidence import usage_estimate
from sightline.contracts import AnalysisError
from sightline.encounters.examples import SHOWCASE, duration, load_study
from sightline.encounters.models import sample_times
from sightline.encounters.native import _snapshot
from sightline.encounters.native_protocol import body, verify
from sightline.encounters.stream import submit
from sightline.media import normalize

MODES = ("adaptive", "dense")
ORDER = [
    (case, mode) for i, case in enumerate("ABCD") for mode in (MODES if i % 2 == 0 else MODES[::-1])
]


def request_for(file_id, case, mode):
    if mode not in MODES:
        raise ValueError("Unknown schedule.")
    return body(file_id, duration(case), every_frame=mode == "dense", eyes_only=True)


def fingerprint(case, mode):
    data = json.dumps(request_for("file-placeholder", case, mode), sort_keys=True)
    return hashlib.sha256(data.encode()).hexdigest()


def prepare(folder):
    study = load_study(verify_media=True)
    for case, film in study.films.items():
        source = SHOWCASE["video.mp4" if case == "A" else case.lower() + ".mp4"][0]
        with (DEMO / source).open("rb") as stream:
            clip = normalize(stream, folder / f"{case}.mp4")
        if clip.digest != film.normalized_sha256 or clip.duration_ms != duration(case):
            raise ValueError("Unexpected benchmark input.")
        for mode in MODES:
            fingerprint(case, mode)
    return study


def measure(path, digest, key, case, mode):
    started = monotonic()
    ms = duration(case)
    count = len(sample_times(ms, every_frame=True))
    with (
        _snapshot(path, count, digest) as movie,
        httpx.Client(
            base_url=_BASE_URL,
            headers={"Authorization": f"Bearer {key}"},
            follow_redirects=False,
            trust_env=False,
            timeout=httpx.Timeout(300, connect=10, write=90, pool=10),
        ) as client,
    ):
        file_id = _upload_file(client, movie)
        try:
            response = submit(client, request_for(file_id, case, mode), lambda *_: None)
        finally:
            deleted = _delete(client, file_id)
    result = verify(response, file_id, ms, deleted=deleted, key=key, eyes_only=True)
    return {
        "case": case,
        "mode": mode,
        "normalized_sha256": digest,
        "request_sha256": fingerprint(case, mode),
        "elapsed_ms": round(1000 * (monotonic() - started)),
        "usage": usage_estimate(response),
        "result": result.model_dump(mode="json"),
    }


def run(output, key, folder, study):
    output.mkdir(parents=True, exist_ok=False)
    spent = 0
    for case, mode in ORDER:
        if spent >= 4:
            raise SystemExit("Stopped before another call at $4 of estimated usage.")
        name = f"{case}-{mode}"
        print(name, flush=True)
        marker = output / f"{name}.started"
        marker.touch(exist_ok=False)
        try:
            row = measure(folder / f"{case}.mp4", study.films[case].normalized_sha256, key, case, mode)
        except AnalysisError as exc:
            raise SystemExit(f"{name} stopped. {exc} Check usage and upload deletion.") from None
        except Exception:
            raise SystemExit(f"{name} unconfirmed. Check usage and upload deletion.") from None
        with (output / f"{name}.json").open("x", encoding="utf-8") as stream:
            json.dump(row, stream, indent=2)
        if not row["result"]["video"]["remote_deleted"] or "cost_usd" not in row["usage"]:
            raise SystemExit("Check upload deletion and usage before continuing.")
        spent += row["usage"]["cost_usd"]
        print(f"{row['result']['frames']} verified frames. Batch estimate ${spent:.6f}", flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--paid", type=Path, help="New folder for eight metered responses")
    args = cli.parse_args()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        study = prepare(folder)
        print("Verified all four normalized movies and both prompt templates.")
        if args.paid is None:
            return
        key = _key()
        if not key and sys.stdin.isatty():
            key = getpass.getpass("OpenAI project key for eight paid requests (hidden): ").strip()
        if not key:
            raise SystemExit("No key supplied. No submission.")
        run(args.paid, key, folder, study)


if __name__ == "__main__":
    main()
