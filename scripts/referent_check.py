"""Check the published photo study without needing any photographic inputs."""

from __future__ import annotations

import json
from collections import Counter
from itertools import product

from tools.customer.trial import ROOT, check, sha
from tools.referent.sample import CAMERA, CHOICES, MODES, SITE
from tools.referent.score import report
from tools.referent.sensitivity import directions
from tools.referent.stress_score import report as stress_report

PUBLISHED = "cf2768dcbd2d87e23918355ba6cb414bf4f6426b32be0e025f9c7691dcbaf63d"


def verify_settings(settings):
    cells = Counter((s["site"], s["view"], s["spacing"]) for s in settings.values())
    check(cells == Counter(product(SITE, CAMERA, (1, 2, 3))), "Unbalanced table")
    photos = set()
    for s in settings.values():
        parity = SITE.index(s["site"]) + CAMERA.index(s["view"]) + s["spacing"] - 1
        check(s["first"] == CHOICES[parity % 2], "Changed object assignment")
        check(
            set(s["ids"]) == {"AA", "AB", "BA", "BB"} and set(s["refs"]) == set(CHOICES),
            "Changed instructions",
        )
        photos.update(s["ids"].values())
        photos.update(s["refs"].values())
    check(len(photos) == 108, "Missing or reused picture")


def verify_detail(root):
    content = (root / "docs/referent-stress.json").read_bytes().replace(b"\r\n", b"\n")
    check(
        sha(content) == "f99fdd6553f589344f59ddaca503efaa38ddb702acd2fd4642b41aef45795419",
        "Published face detail responses changed",
    )
    saved = json.loads(content)
    readings = saved["readings"]
    fresh = stress_report(saved["sample"], readings, root)
    check(fresh == saved, "Face detail counts changed")
    return dict(
        presentations=len(readings),
        audited=sum(r["audited"] for r in readings),
        pairs={m: r["tracks"] for m, r in fresh["summary"].items()},
    )


def verify(root=ROOT):
    content = (root / "docs/referent.json").read_bytes().replace(b"\r\n", b"\n")
    check(sha(content) == PUBLISHED, "Published responses changed")
    saved = json.loads(content)
    verify_settings(saved["sample"]["settings"])
    extra = (root / "docs/referent-sensitivity.json").read_bytes().replace(b"\r\n", b"\n")
    check(
        sha(extra) == "f24c2b884497eb8508038887fe42933aee46495968e580af32614e7c93ae3b6e",
        "Changed photo supplement",
    )
    check(
        directions(saved["sample"]["settings"], saved["answers"]) == json.loads(extra)["directions"],
        "Image directions disagree",
    )
    authors = saved["authors"]
    for kind, n in (("selected", 36), ("all_pairs", 103)):
        for model, times in (("gaze_lle", 1), ("gpt_5_2", 16)):
            row = authors[kind][model]
            check(
                row["n"] == 2 * n and row["pairs"] == n and row["presentations_per_photo"] == times,
                "Bad published denominator",
            )
            check(row["correct"] == row["aligned"] + row["conflicting"], "Published hit count changed")
            check(
                row["complete"] <= min(row["aligned"], row["conflicting"]),
                "Published pair count changed",
            )
    readings = saved["readings"]
    check(len({row["png"] for row in readings}) == 216, "Duplicate images")
    fresh = report(saved["sample"], readings, authors, root)
    check(fresh == saved, "Comparison changed")
    return dict(
        face_detail=verify_detail(root),
        presentations=len(readings),
        audited=sum(r["audited"] for r in readings),
        pairs={m: fresh["summary"][m]["eyes"]["tracks"] for m in MODES},
    )


if __name__ == "__main__":
    print(verify())
