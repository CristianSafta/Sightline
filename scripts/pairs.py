"""Build the small, fully offline side-by-side Sightline demonstration."""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import re
from pathlib import Path

from scripts.customer_check import MOVIES
from scripts.pairs_media import (
    COUNT,
    HEIGHT,
    INPUT,
    QUADS,
    RATE,
    ROOT,
    WIDTH,
    check,
    digest,
    encode,
    validate,
)

OUTPUT = ROOT / "release/Sightline-pairs.html"
FONT_ROOT = ROOT / "node_modules/@fontsource-variable/inter"
FILES = ROOT / "scripts"


def b64(value):
    return base64.b64encode(value).decode("ascii")


def csp(value):
    return "sha256-" + b64(hashlib.sha256(value.encode()).digest())


def facts():
    check(digest((INPUT / "films.json").read_bytes().replace(b"\r\n", b"\n")) == MOVIES, "Changed films")
    triage = json.loads((ROOT / "docs/triage.json").read_bytes())
    methods = triage["methods"]
    check(triage["totals"]["eligible"] == 268, "Changed movement denominator")
    for key, hits in (("gate", 50), ("matched", 37)):
        check(methods[key]["hits"] == hits and methods[key]["offers"] == 73, "Changed movement result")
    study = json.loads((ROOT / "docs/customer.json").read_bytes())
    records = {case["id"]: case for case in study["episodes"]}
    answers = {r["id"]: r for r in study["readings"]}
    cues = study["frames"]
    check(cues == [12, 55, 68, 100, 162], "Changed cues")
    examples = []
    for item in QUADS:
        e = records[item]
        opening, ending = e["start"], e["ending"]
        keys = study["inputs"][opening] + study["inputs"][ending]
        check(keys == study["inputs"][item] and len(keys) == len(cues), "Different frames")
        for name in (opening, ending):
            r = answers[name]
            check(r["audited"] and r["viewed"] == list(range(1, r["n"] + 1)), "Unexpected reading")
        code = answers[opening]["raw"] + answers[ending]["raw"]
        check(code == e["reference"] == e["split"] == opening + ending[-1] + "R", "Unexpected reading")
        shots = []
        for i, key in enumerate(keys):
            row = study["views"][key]
            shots.append(
                {
                    "target": row["boxes"][code[int(i > 0)]],
                    "eye": row["eye"] if i == 0 else None,
                    "point": row["point"] if i == 0 else None,
                }
            )
        examples.append({"id": item, "choice": code, "shots": shots})
    return dict(width=WIDTH, height=HEIGHT, count=COUNT, fps=RATE, moments=cues, examples=examples)


def text(path):
    return path.read_text(encoding="utf-8-sig").strip()


def render(movie):
    values = facts()
    js = (
        "const study = "
        + json.dumps(values, separators=(",", ":"), allow_nan=False)
        + "\n"
        + text(FILES / "pairs.js")
    )
    css = text(FILES / "pairs.css").replace(
        "@@FONT@@", b64((FONT_ROOT / "files/inter-latin-wght-normal.woff2").read_bytes())
    )
    check("</script" not in js.lower() and "</style" not in css.lower(), "Inline content")
    blocks = {
        "SCRIPT": js,
        "STYLE": css,
        "MEDIA": b64(movie),
        "ICON": b64((ROOT / "public/mark.svg").read_bytes()),
        "SCRIPT_HASH": csp(js),
        "STYLE_HASH": csp(css),
        "CREDITS": html.escape(
            "Character adapted from Microsoft Rocketbox\n"
            + text(ROOT / "tools/scene/ROCKETBOX_LICENSE.txt")
            + "\n\nInter\n"
            + text(FONT_ROOT / "LICENSE")
        ),
    }
    source = text(FILES / "pairs.html")
    check(set(re.findall(r"@@([A-Z_]+)@@", source)) == set(blocks), "Missing component")
    final = re.sub(r"@@([A-Z_]+)@@", lambda m: blocks[m[1]], source)
    return (final + "\n").encode()


def verify(data):
    check(len(data) < 4_000_000, "Preview exceeds the four megabyte limit")
    match = re.findall(rb'src="data:video/mp4;base64,([a-zA-Z0-9+/=]+)"', data)
    check(len(match) == 1, "Single clock required")
    movie = base64.b64decode(match[0], validate=True)
    check(render(movie) == data, "Changed template or data")
    result = validate(movie)
    return {**result, "html_bytes": len(data)}


def build(path):
    # The exact compressed size can vary with the installed video encoder.
    for crf in (22, 23, 24):
        data = render(encode(crf))
        if len(data) < 4_000_000:
            break
    result = verify(data)
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = path.with_suffix(".partial.html")
    temp.write_bytes(data)
    temp.replace(path)
    print(path, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        print(verify(args.output.read_bytes()))
    else:
        build(args.output)


if __name__ == "__main__":
    main()
