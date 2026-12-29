"""Score Zhang et al.'s published Gaze-LLE and GPT-5.2 answers on matched photographs.

The shuffled letters in the publication are local to a presentation. Resolve the
object name first. Every output is an aggregate count averaged over one pass.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from io import TextIOWrapper
from pathlib import Path
from typing import NamedTuple

DEFAULT = Path(__file__).resolve().parents[2] / ".local/referent14"
RESULTS = "result_1771518084_20251124F_20260220F_20251123_20251124.csv"
DIGEST = "6fc8e0c36dd7edd7ab89ca41229781e532fe108bea6c7fa006436a61f1844299"

# Exact published labels exclude fine-tuned, larger and no-head-box variants.
SYSTEMS = {
    ("gaze_model", "gazelle_dinov2_vitb14"): ("gaze_lle", 1),
    ("VLMs", "gpt-5.2-gaze2"): ("gpt_5_2", 16),
}

type Pair = tuple[int, int]


class Trial(NamedTuple):
    prompt: str
    hit: bool | None


def _hit(row: dict[str, str], objects: tuple[str, ...]) -> bool | None:
    """Use the published name, cross-checking its presentation-specific mapping."""
    answer = row["Response"]
    if answer not in ("A", "B") or row["Choice"] not in objects:
        return None
    if {row["ChoiceA"], row["ChoiceB"]} != set(objects) or row["Choice" + answer] != row["Choice"]:
        return None
    matched = row["Choice"] == row["label"]
    if row["Accuracy"] != str(matched):
        raise ValueError("Decoded object disagrees with the published accuracy flag")
    return matched


def _read(path: Path):
    trials = {name: defaultdict(list) for name, _ in SYSTEMS.values()}
    references = {}
    with path.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != DIGEST:
            raise ValueError("Published results checksum differs")
        src.seek(0)
        for row in csv.DictReader(TextIOWrapper(src, encoding="utf-8-sig", newline="")):
            system = SYSTEMS.get((row["GroupKind"], row["Group"]))
            if system is None:
                continue
            photo = int(row["Stimulus_ID"])
            if (
                row["Site"] not in ("SiteB", "SiteH")
                or row["list_id"] == "-1"
                or not 1000 <= photo <= 2367
                or row["n_candidates"] != "2"
                or row["HeadTarget"] == "-1"
            ):
                continue
            objects = tuple(row["Candidates"].split("+"))
            head, gaze = row["HeadTarget"], row["label"]
            if len(objects) != 2 or len(set(objects)) != 2 or head not in objects or gaze not in objects:
                raise ValueError("Invalid two-object reference")
            setting = (row["Site"], row["Angle"], row["Proximity"], objects, head)
            reference = (setting, head == gaze)
            if references.setdefault(photo, reference) != reference:
                raise ValueError("Inconsistent photo metadata")
            trials[system[0]][photo].append(Trial(row["Prompt_ID"], _hit(row, objects)))

    # Reconstruct the matched eye pairs from the results independently. The five
    # unmatched named-head photographs have no opposite condition.
    by_pose = defaultdict(dict)
    for photo, (setting, aligned) in references.items():
        if aligned in by_pose[setting]:
            raise ValueError("Repeated target for a fixed head condition")
        by_pose[setting][aligned] = photo
    pairs = {(x[True], x[False]) for x in by_pose.values() if len(x) == 2}
    return trials, pairs


def _aggregate(trials: dict[int, list[Trial]], pairs: list[Pair], repeats: int) -> dict:
    """Match by prompt within the same two pictures, irrespective of file order."""
    photos = [photo for pair in pairs for photo in pair]
    if any(len(trials.get(photo, ())) != repeats for photo in photos):
        raise ValueError("Unexpected number of presentations per photo")
    counts = {photo: sum(t.hit is True for t in trials[photo]) for photo in photos}
    missing = sum(t.hit is None for photo in photos for t in trials[photo])
    hits = [sum(counts[pair[i]] for pair in pairs) for i in (0, 1)]
    by_prompt = {photo: {t.prompt: t.hit for t in trials[photo]} for photo in photos}
    if repeats == 1:
        pairing = "single"
        complete = sum(counts[a] * counts[b] for a, b in pairs)
    elif all(
        len(by_prompt[a]) == repeats
        and "" not in by_prompt[a]
        and by_prompt[a].keys() == by_prompt[b].keys()
        for a, b in pairs
    ):
        pairing = "same_prompt"
        complete = (
            sum(
                ok is True and by_prompt[b][key] is True
                for a, b in pairs
                for key, ok in by_prompt[a].items()
            )
            / repeats
        )
    else:
        # The registered fallback is the expectation of independent selections.
        pairing = "independent"
        complete = sum(counts[a] * counts[b] for a, b in pairs) / (repeats * repeats)

    def per_pass(value: int):
        return value if repeats == 1 else value / repeats

    return dict(
        n=len(photos),
        pairs=len(pairs),
        presentations_per_photo=repeats,
        pairing=pairing,
        correct=per_pass(sum(hits)),
        aligned=per_pass(hits[0]),
        conflicting=per_pass(hits[1]),
        complete=complete,
        unresolved=per_pass(missing),
    )


def _pairs(pairs: list[Pair], expected: int) -> set[Pair]:
    if len(pairs) != expected or any(
        len(pair) != 2 or any(type(i) is not int for i in pair) for pair in pairs
    ):
        raise ValueError("Invalid pair list")
    if len({i for pair in pairs for i in pair}) != 2 * expected:
        raise ValueError("Repeated photo in pair list")
    return {(a, b) for a, b in pairs}


def compare(data_dir: Path, selected: list[Pair], all_pairs: list[Pair]) -> dict:
    """Compare the 36 selected and 103 eligible pairs, aligned member first."""
    selected_set = _pairs(selected, 36)
    eligible_set = _pairs(all_pairs, 103)
    if not selected_set <= eligible_set:
        raise ValueError("Selection contains a non-eligible or reversed pair")
    trials, expected = _read(data_dir / RESULTS)
    if eligible_set != expected:
        raise ValueError("Eligible pairs disagree with the published photo conditions")
    return {
        key: {name: _aggregate(trials[name], pairs, n) for name, n in SYSTEMS.values()}
        for key, pairs in (("selected", selected), ("all_pairs", all_pairs))
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT)
    parser.add_argument("--pairs", type=Path, default=DEFAULT.parent / "table/pairs.json")
    args = parser.parse_args()
    inputs = json.loads(args.pairs.read_bytes())
    print(json.dumps(compare(args.data_dir, inputs["selected"], inputs["all_pairs"]), indent=2))
