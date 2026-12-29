"""Check isolated first replies and publish categorical observations with a fixed layout."""

import argparse
from collections import Counter
from pathlib import Path

from tools.customer.score import MODEL
from tools.customer.trial import check, dump, load, sha
from tools.elevation.packets import SOURCE_LOCK
from tools.referent.score import audited
from tools.turn_pairs.check_inputs import verify as verify_pictures
from tools.turn_pairs.design import EDGES, MODES, TRIALS, plan, sequence
from tools.turn_pairs.match import flags, summary, timing
from tools.turn_pairs.packets import LOCK, ORIGINAL, WORK, question

OUTPUT = Path(__file__).resolve().parents[2] / "docs/turn-pairs.json"
FILES = {
    "records": "5a84dca70a347e271be33bfeb5795a10c8cc546c28456c0ce999272a84a6009f",
    "crops": "18e9e8a7f25d7368655d690891869481f61c4c8077306070497356a587a5787c",
    "order": "cfce6aa44fde99e7ed23976637cd422be35f7830b9fce7cd79264c42377929a5",
}


def originals(work, original):
    question()
    for key, digest in FILES.items():
        check(sha((work / (key + ".json")).read_bytes()) == digest, "Changed " + key)
    check(verify_pictures(work, original) == TRIALS, "Presentation count")
    return timing(load(original / "scales.json"))


def parse(records):
    answers = {}
    issues = []
    for r in records:
        k = (r["name"], r["mode"])
        check(k not in answers, "Repeated combination")
        text = r["raw"].strip()
        issue = None if r["audited"] is True else "presentation"
        if issue is None and text not in ("A", "B", "U"):
            issue = "format"
        if issue is not None:
            issues.append([*k, issue])
            text = "X"
        answers[k] = text
    check(len(answers) == TRIALS, "Incomplete trial")
    return answers, issues


def screen_rows(blocks, answers):
    values = answers.copy()
    result = []
    for g, p, left, audit in plan():
        labels = {}
        for mode in MODES if audit else ("visible",):
            labels[mode] = "".join(values.pop(("-".join((g, p, m)), mode)) for m in EDGES)
        result.append(
            dict(group=g, poses=p, earlierLeft=left, geometry=flags(blocks[g, p]), answers=labels)
        )
    check(not values, "Unknown conditions")
    return result


def study(work=WORK, original=ORIGINAL):
    blocks = originals(work, original)
    answers, issues = parse(audited(work, ordering=sequence, expected=TRIALS))
    rows = screen_rows(blocks, answers)
    letters = dict(sorted(Counter(answers.values()).items()))
    return dict(
        schema="sightline-turn-pairs/1",
        model=MODEL,
        source="Gaze4HRI by Sezer et al. https://gazeforhri.github.io/ · CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ · Pairs, covers and lower detail by Sightline",
        sha256=dict(protocol=LOCK, source=SOURCE_LOCK, **FILES),
        audit=dict(presentations=TRIALS, letters=letters, failed=issues),
        legend=dict(
            group="Repeated observations can be linked to the source using the public assignment.",
            poses="Earlier then later. m middle, l left, r right head instruction.",
            edges="Every four-character code and four-entry list follows 22, 25, 52, 55. Earlier marker first. Only 25 and 52 have a known change. H5 is the steeper instructed ray.",
            answers="Screen side A left, B right, U no clear difference, X failed presentation or format.",
            head="Measured head pitch. A earlier, B later, U tie. This convention is independent of the assigned screen side.",
            cameraHead="Measured head pitch in camera coordinates. Same earlier/later convention as head.",
            close="Marker elevation difference at most one degree in world and camera coordinates.",
            steady="Camera moved at most 1 mm and rotated at most one degree.",
            longer="The 25 time gap is longer than the 52 gap.",
            earlierBothOverOne="On 52 measured head pitch points to H2 by more than a degree in both world and camera coordinates.",
            headRelativeFlip="On 52 heading toward H2 is steeper in head coordinates only.",
            timing="Triples give minimum, median, maximum. Delay in seconds. Angles in degrees. Matched residuals compare H5-later with H5-earlier on different participants.",
        ),
        timing=summary(blocks),
        rows=rows,
    )


def recheck_source(work=WORK, original=ORIGINAL):
    """No receipt lookup. Use the published Astra letters but regenerate every numeric flag."""
    public = load(OUTPUT)
    blocks = originals(work, original)
    answers = {}
    for row in public["rows"]:
        for mode, letters in row["answers"].items():
            for marker, x in zip(EDGES, letters, strict=True):
                answers[("-".join((row["group"], row["poses"], marker)), mode)] = x
    check(screen_rows(blocks, answers) == public["rows"], "Different geometry")
    check(summary(blocks) == public["timing"], "Different timing")
    print("Rechecked source frames, display side and timing with deposited Astra letters.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    op = p.add_mutually_exclusive_group()
    op.add_argument("--publish", action="store_true")
    op.add_argument("--source-only", action="store_true")
    args = p.parse_args()
    if args.source_only:
        recheck_source()
    else:
        result = study()
        if args.publish:
            dump(OUTPUT, result)
        check(load(OUTPUT) == result, "Published evidence differs")
        print("Validated", TRIALS, "first replies.", len(result["audit"]["failed"]), "failures.")
