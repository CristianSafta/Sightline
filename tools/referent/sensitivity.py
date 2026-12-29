"""Recompute exploratory checks from the public referent answers and original stimuli."""

from __future__ import annotations

import argparse
from collections import Counter
from math import dist
from pathlib import Path

import numpy as np
from PIL import Image

from tools.customer.trial import ROOT, check, dump, load
from tools.referent.plates import selected_images
from tools.referent.sample import CHOICES, FACE, MODES, SOURCE, build, catalogue
from tools.referent.score import outcomes, report


def directions(settings, answers):
    """Order each pair by the instructed object's image position, left then right."""
    counts = {mode: {"eyes": Counter(), "head": Counter()} for mode in MODES}
    changes = {"L": Counter(), "R": Counter()}
    unclear = Counter()
    for k, setting in settings.items():
        right = setting["first"]
        left = next(c for c in CHOICES if c != right)
        side = {left: "L", right: "R", "U": "U"}
        for h in CHOICES:
            for mode, replies in answers.items():
                counts[mode]["eyes"]["".join(side[replies[k + h + y]] for y in (left, right))] += 1
                counts[mode]["head"]["".join(side[replies[k + y + h]] for y in (left, right))] += 1
            for y in CHOICES:
                case = k + h + y
                before, after = (side[answers[m][case]] for m in ("close", "examples"))
                changes[side[y]][before + after] += 1
                if before == "U":
                    unclear[y] += 1
    return dict(pairs=counts, close_to_examples_by_target=changes, close_unclear_by_letter=unclear)


def center(row):
    x, y, x2, y2 = (448 * row[field] for field in FACE)
    return (x + x2) / 2, (y + y2) / 2


def layout(row):
    x = center(row)[0]
    left, right = row["option2_x"] * 448, row["option1_x"] * 448
    if right < x:
        return "both_left"
    if left > x:
        return "both_right"
    check(left < x < right, "Object exactly at face center")
    return "straddling"


def geometry(settings, answers, rows):
    """Use original 448-pixel coordinates for box displacement and margins."""
    groups = {g: Counter() for g in ("same_side", "straddling", "at_most_2px", "over_2px")}
    views = {g: Counter() for g in ("both_left", "both_right", "straddling")}
    margins, shifts = [], []
    for k, setting in settings.items():
        ids = setting["ids"]
        margins.append(
            min(
                sign * (448 * rows[i][field] - edge)
                for i in (*ids.values(), *setting["refs"].values())
                for field, edge, sign in zip(FACE, setting["box"], (1, 1, -1, -1), strict=True)
            )
        )
        for h in CHOICES:
            first, second = (rows[ids[h + y]] for y in CHOICES)
            position = layout(first)
            check(position == layout(second), "Object layout changed within an eye pair")
            views[position][setting["view"]] += 1
            shift = dist(center(first), center(second))
            shifts.append(shift)
            for group in (
                "straddling" if position == "straddling" else "same_side",
                "at_most_2px" if shift <= 2 else "over_2px",
            ):
                groups[group]["n"] += 1
                for mode, replies in answers.items():
                    groups[group][mode] += int(all(replies[k + h + y] == y for y in CHOICES))
    return dict(
        solved=groups,
        views=views,
        max_center_shift_px=round(max(shifts), 3),
        crop_min_margin_px=round(min(margins), 3),
        crops_below_8px=sum(m < 8 for m in margins),
    )


def features(image, box, variant):
    gray = image.crop(box).convert("L")
    if variant == "thumbnail":
        gray = gray.resize((8, 8), Image.Resampling.BICUBIC)
    # Signed subtraction avoids wraparound between dark and bright pixels.
    pixels = np.asarray(gray, dtype=np.int16)
    if variant == "border":
        width = gray.width // 4
        mask = np.ones_like(pixels, dtype=bool)
        mask[width:-width, width:-width] = False
        return pixels[mask]
    return pixels


def nearest(settings, images, variant):
    guesses = {}
    for k, setting in settings.items():
        box = setting["box"]
        refs = [features(images[setting["refs"][c]], box, variant) for c in CHOICES]
        for case, i in setting["ids"].items():
            query = features(images[i], box, variant)
            a, b = (np.abs(query - ref).mean() for ref in refs)
            guesses[k + case] = "U" if a == b else ("A" if a < b else "B")
    result = outcomes(settings, guesses)
    return dict(
        answered=result["answered"],
        correct=result["correct"],
        follows_head=result["follows_head"],
        eye_pairs=result["eyes"]["tracks"],
        head_pairs=result["head"]["tracks"],
    )


def audit(source=SOURCE):
    saved = load(ROOT / "docs/referent.json")
    rows = catalogue(source)
    sample, _ = build(rows)
    check(report(sample, saved["readings"], saved["authors"]) == saved, "Main result changed")
    settings, answers = sample["settings"], saved["answers"]
    images = selected_images(source, settings)
    return dict(
        schema="sightline-referent-sensitivity/1",
        directions=directions(settings, answers),
        geometry=geometry(settings, answers, rows),
        nearest={v: nearest(settings, images, v) for v in ("crop", "thumbnail", "border")},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    args = parser.parse_args()
    target = ROOT / "docs/referent-sensitivity.json"
    result = audit(args.source)
    dump(target, result)
    print("Verified", target.name)
