"""Build a standalone operator screen for a 20-second Sightline pilot clip."""

import argparse
import json
from pathlib import Path

from sightline.cues import COHORTS, SCHEMA, SEED
from sightline.cues import schedule as schedule


def render(cohort: str, seed: int = SEED) -> str:
    data = {"schema": SCHEMA, "cohort": cohort, "seed": seed, "schedule": schedule(cohort, seed)}
    base = Path(__file__).parent

    def read(path):
        return (base / path).read_text(encoding="utf-8")

    payload = json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")
    return (
        read("cues.html")
        .replace("<!-- mark -->", read("../public/mark.svg"))
        .replace("<!-- style -->", f"<style>{read('cues.css')}</style>")
        .replace("<!-- plan -->", f'<script id="plan" type="application/json">{payload}</script>')
        .replace("<!-- runner -->", f"<script>{read('cues.js')}</script>")
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort", choices=COHORTS, default="practice")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    path = args.output
    if path.suffix.lower() != ".html":
        parser.error("Choose a new .html file.")
    try:
        page = render(args.cohort, args.seed)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8", newline="\n") as out:
            out.write(page)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"{args.cohort} | {COHORTS[args.cohort] * 3} planned clips | seed {args.seed} | {path}")


if __name__ == "__main__":
    main()
