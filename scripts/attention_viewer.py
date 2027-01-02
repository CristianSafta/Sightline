"""Build the private, offline viewer alongside its local study inputs."""

import json
import os
from pathlib import Path

from scripts.attention_cues import (
    ARMS,
    HOME,
    REPORT,
    decisions,
    local_points,
    normalized_error,
    pilot,
    point,
    prior,
    read,
    score,
)


def sample(guess, target=None):
    xy = point(guess)
    return {
        "cue": guess[0] if xy else guess,
        "xy": xy,
        "distance": normalized_error(xy, target) if target else None,
    }


def build():
    stats = score()
    if read(REPORT) != stats:
        raise ValueError("Score the frozen trial before viewing results.")
    answers = decisions()
    rows, _ = pilot()
    photos = []
    for i, (row, local) in enumerate(zip(rows, local_points(rows), strict=True)):
        truth = row.example.target
        photos.append(
            {
                "image": f"p{i + 1:02}.jpg",
                "truth": truth,
                "local": {
                    "cue": "local" if local else "unknown",
                    "xy": local,
                    "distance": normalized_error(local, truth),
                },
                **{arm: sample(answers["photo"][arm][i], truth) for arm in ARMS},
            }
        )
    movies = []
    for i, code in enumerate(sorted(prior.load(prior.HOME))):
        file = prior.HOME / "survey" / code / "visit.mp4"
        movies.append(
            {
                "source": Path(os.path.relpath(file, HOME)).as_posix(),
                "views": [{arm: sample(answers["movie"][arm][i][j]) for arm in ARMS} for j in range(12)],
            }
        )
    payload = json.dumps({"photos": photos, "movies": movies, "stats": stats}, allow_nan=False)
    template = Path(__file__).with_name("attention-cues.html").read_text(encoding="utf-8")
    token = "__SIGHTLINE_ATTENTION_DATA__"
    if template.count(token) != 1:
        raise ValueError("Unexpected template.")
    output = HOME / "Review attention.html"
    output.write_text(template.replace(token, payload.replace("<", "\\u003c")), encoding="utf-8")
    print("Private viewer built in the research folder. Keep it with the source material.")


if __name__ == "__main__":
    build()
