"""Check the registered baseline logic without shipping research photos or responses."""

import csv
from hashlib import sha256

import pytest

from tools.referent import published as p


def test_letter_order_is_local_to_each_question():
    row = dict(
        Accuracy="True",
        label="bottle",
        ChoiceA="flower",
        ChoiceB="bottle",
        Choice="bottle",
        Response="B",
    )
    objects = ("bottle", "flower")
    assert p._hit(row, objects) is True
    assert p._hit({**row, "ChoiceA": "bottle", "ChoiceB": "flower", "Response": "A"}, objects) is True
    assert p._hit({**row, "Response": "A", "Choice": "flower", "Accuracy": "False"}, objects) is False
    with pytest.raises(ValueError, match="accuracy flag"):
        p._hit({**row, "Accuracy": "False"}, objects)
    for mismatch in (
        {"Choice": ""},
        {"Choice": "shelf"},
        {"Response": "A"},
        {"ChoiceA": "other"},
        {"Response": "?"},
    ):
        assert p._hit({**row, **mismatch}, objects) is None


def test_same_prompt_not_row_order_or_independent_guesses():
    # Hits occur at different prompts even though both first records are hits.
    trials = {1: [p.Trial("0", True), p.Trial("1", False)], 2: [p.Trial("1", True), p.Trial("0", None)]}
    result = p._aggregate(trials, [(1, 2)], 2)
    assert result == dict(
        n=2,
        pairs=1,
        presentations_per_photo=2,
        pairing="same_prompt",
        correct=1,
        aligned=0.5,
        conflicting=0.5,
        complete=0,
        unresolved=0.5,
    )
    trials[2].reverse()
    assert p._aggregate(trials, [(1, 2)], 2) == result
    trials[2][0] = p.Trial("0", True)
    assert p._aggregate(trials, [(1, 2)], 2)["complete"] == 0.5


@pytest.mark.parametrize("keys", [("0", "0"), ("0", "2"), ("", "1")])
def test_unpaired_prompts_trigger_registered_fallback(keys):
    trials = {
        1: [p.Trial("0", True), p.Trial("1", False)],
        2: [p.Trial(keys[0], True), p.Trial(keys[1], False)],
    }
    r = p._aggregate(trials, [(1, 2)], 2)
    assert r["pairing"] == "independent" and r["complete"] == 0.25
    assert r["correct"] == 1 and r["unresolved"] == 0


def test_missing_presentations_cannot_shrink_the_denominator():
    with pytest.raises(ValueError, match="presentations"):
        p._aggregate({1: [p.Trial("0", True)]}, [(1, 2)], 1)


def test_validate_bytes_before_parsing(tmp_path):
    path = tmp_path / p.RESULTS
    path.write_bytes(b"\xffinvalid")
    with pytest.raises(ValueError, match="checksum"):
        p._read(path)


def test_compare_filters_versions_and_keeps_pairs_intact(tmp_path, monkeypatch):
    # A complete small CSV with the same study counts. The local reader follows
    # the head and GPT is right on both images for half of its prompt indices.
    pairs = [(1000 + 2 * i, 1001 + 2 * i) for i in range(103)]
    rows = []
    for i, pair in enumerate(pairs):
        left, right = "left" + str(i), "right" + str(i)
        for photo, target in zip(pair, (left, right), strict=True):
            row = dict(
                Stimulus_ID=photo,
                Site="SiteB",
                list_id=1,
                n_candidates=2,
                HeadTarget=left,
                label=target,
                Angle="front",
                Proximity=1,
                Candidates=left + "+" + right,
                ChoiceA=left,
                ChoiceB=right,
            )
            rows.append(
                dict(
                    **row,
                    GroupKind="gaze_model",
                    Group="gazelle_dinov2_vitb14",
                    Choice=left,
                    Response="A",
                    Accuracy=left == target,
                    Prompt_ID=-1,
                )
            )
            for prompt in range(16):
                choice = target if prompt < 8 else right if target == left else left
                rows.append(
                    dict(
                        **row,
                        GroupKind="VLMs",
                        Group="gpt-5.2-gaze2",
                        Response="A" if choice == left else "B",
                        Choice=choice,
                        Accuracy=choice == target,
                        Prompt_ID=prompt,
                    )
                )
    for override in (
        {"Group": "gazelle_dinov2_vitb14_no_bbox"},
        {"Group": "gazelle_dinov2_vitb14_finetuned"},
        {"GroupKind": "human"},
        {"Stimulus_ID": 11000},
        {"Site": "Site0"},
        {"list_id": -1},
        {"n_candidates": 3},
        {"HeadTarget": -1},
    ):
        rows.append({**rows[0], **override})
    path = tmp_path / p.RESULTS
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    monkeypatch.setattr(p, "DIGEST", sha256(path.read_bytes()).hexdigest())
    actual = p.compare(tmp_path, pairs[:36], pairs)
    assert set(actual) == {"selected", "all_pairs"}
    for key, n in (("selected", 36), ("all_pairs", 103)):
        assert actual[key] == {
            "gaze_lle": dict(
                n=n * 2,
                pairs=n,
                presentations_per_photo=1,
                pairing="single",
                correct=n,
                aligned=n,
                conflicting=0,
                complete=0,
                unresolved=0,
            ),
            "gpt_5_2": dict(
                n=n * 2,
                pairs=n,
                presentations_per_photo=16,
                pairing="same_prompt",
                correct=n,
                aligned=n / 2,
                conflicting=n / 2,
                complete=n / 2,
                unresolved=0,
            ),
        }
    with pytest.raises(ValueError, match="non-eligible"):
        p.compare(tmp_path, [pairs[0][::-1], *pairs[1:36]], pairs)
    with pytest.raises(ValueError, match="Repeated"):
        p.compare(tmp_path, [pairs[1], *pairs[1:36]], pairs)
    with pytest.raises(ValueError, match="disagree"):
        p.compare(tmp_path, pairs[:36], [*pairs[:-1], pairs[-1][::-1]])
