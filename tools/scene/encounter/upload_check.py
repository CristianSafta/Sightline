"""Exercise the real local import and frame selection, without a remote request."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import av
import encode
import staging as s
from verify import require

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from sightline.encounters.cloud_frames import GAZE_EDGE, pictures, previews  # noqa: E402
from sightline.encounters.models import sample_times  # noqa: E402
from sightline.encounters.motion import CameraCheck  # noqa: E402
from sightline.media import FPS, normalize  # noqa: E402


def check(film, folder, temp, detector):
    name, script = s.FILMS[film]
    source, dest = folder / name, temp / name
    with source.open("rb") as f:
        movie = normalize(f, dest)
    require(movie.duration_ms == s.DURATION_MS, "Changed import duration")
    times = tuple(sample_times(movie.duration_ms))
    count = round(movie.duration_ms * FPS / 1000)
    readings = pictures(dest, count, times, GAZE_EDGE)
    survey, _ = previews(dest, count)

    # Consult the scripted answer only after the normal sampler has finished.
    meta = json.loads((folder / script).read_bytes())
    require(meta["sha256"] == encode.digest(source), "Different source video")
    require(tuple(point["ms"] for point in meta["gaze"]) == times, "Sample times changed")
    camera = CameraCheck()
    found = 0
    with av.open(dest) as clip:
        for frame in clip.decode(video=0):
            ms = round(frame.time * 1000)
            if ms not in times:
                continue
            index = times.index(ms)
            encode.check_stock(frame, film, s.PICKS[index], meta["gaze"][index])
            rgb = frame.to_ndarray(format="rgb24")
            camera.observe(rgb)
            if detector is not None:
                require(len(detector.predict(rgb)) == 1, f"Expected one head at {ms} ms in {name}")
            found += 1
    require(found == len(times) and not camera.moved, "Incomplete sampling or apparent camera motion")
    return readings, survey


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--heads", action="store_true", help="Also run the installed CPU head detector")
    parser.add_argument("--source", type=Path, default=ROOT / "demo/encounters")
    args = parser.parse_args()
    detector = None
    if args.heads:
        from sightline.gaze.detector import get_detector

        detector = get_detector("cpu")
    with TemporaryDirectory() as folder:
        a, b = [check(f, args.source, Path(folder), detector) for f in s.FILMS]
    equal = [x == y for x, y in zip(a[0], b[0], strict=True)]
    require(not equal[-1], "Both endings produced the same final image")
    print(
        json.dumps(
            dict(
                gaze_samples_per_clip=len(equal),
                matching_prefix_jpegs=equal.index(False),
                survey_frames=[len(a[1]), len(b[1])],
                same_survey_times=a[1] == b[1],
                single_head_checks=len(equal) * 2 if args.heads else None,
            )
        )
    )


if __name__ == "__main__":
    main()
