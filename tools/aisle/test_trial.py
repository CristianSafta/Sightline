"""Check frozen inputs, five-picture ordering, decision rules, triage and review media."""

import copy
import json
from itertools import combinations

import pytest
from PIL import Image

from tools.aisle import cases, encoder, gallery, local, replay, score
from tools.packs.cases import sha


@pytest.fixture(scope="module")
def study():
    return json.loads((cases.ROOT / "docs" / "aisle-results.json").read_bytes())


def test_archive_and_gallery():
    totals = score.verify()
    assert gallery.verify() == 120
    assert [totals[m]["shift"]["budget"]["hit"] for m in score.READERS] == [11, 4, 4]
    assert [totals[m]["shift"]["listed"]["forced"] for m in score.READERS] == [24, 20, 20]
    assert [totals[m]["shift"]["missing"]["false"] for m in score.READERS] == [6, 3, 3]
    capped = totals["astra"]["shift"]["budget"]
    assert (capped["low"], capped["high"]) == (10, 12)
    for name, count in capped["leave_one_out"].items():
        assert count - 1 > totals["colour"]["shift"]["budget"]["leave_one_out"][name]


def test_restore(tmp_path, study):
    deck, size = replay.restore(tmp_path)
    assert size == 8_164_325 and deck == study["order"]["requests"]
    for r in deck:
        folder = tmp_path / "images" / r["key"]
        assert (folder / "read.txt").read_bytes() == cases.cue()
        assert [sha((folder / f"{i}.png").read_bytes()) for i in range(1, 6)] == r["pictures"]


def test_follow_up_encoder():
    totals = encoder.verify()
    assert totals["shift"]["budget"]["hit"] == 6
    assert totals["shift"]["budget"]["false"] == 4
    assert totals["centre"]["listed"]["forced"] == 18
    batch = encoder.pixels(Image.new("RGB", (11, 7), (0, 255, 0)))
    assert batch.shape == (1, 3, 384, 384)
    assert batch.flags.c_contiguous and batch.dtype.name == "float32"
    assert batch[0, :, -1, 0].tolist() == [-1.0, 1, -1]


def test_gallery_checks_both_offsets(study, tmp_path):
    order = copy.deepcopy(study["order"])
    manifest = json.loads((cases.ROOT / "docs/aisle-media.json").read_bytes())
    order["photos"][0]["shift"] = order["photos"][0]["centre"]
    with pytest.raises(ValueError, match="pixels differ"):
        gallery.validate(order, manifest, cases.ROOT / gallery.DIR)
    (tmp_path / gallery.filename(1)).write_bytes(b"changed")
    with pytest.raises(ValueError, match="display file"):
        gallery.validate(study["order"], manifest, tmp_path)


def test_each_pair_shares_the_same_references(study):
    order = study["order"]
    deck = cases.schedule(order["plan"], order["photos"], cases.cue())
    assert deck == order["requests"]
    assert len(study["raw"]) == len({d["key"] for d in deck}) == 96
    for i in range(48):
        items = [d["pictures"] for d in deck if d["index"] == i]
        assert len(items) == 2
        a, b = items
        assert a[0] != b[0] and a[1:] == b[1:]
        assert cases.binding(a, cases.cue()) != cases.binding(a[::-1], cases.cue())


@pytest.mark.parametrize("field", ["jpeg", "pixels", "centre", "shift"])
def test_repeated_images_rejected(study, field):
    order = copy.deepcopy(study["order"])
    pictures = order["photos"]
    pictures[1][field] = pictures[0][field]
    with pytest.raises(ValueError, match="Duplicate"):
        cases.schedule(order["plan"], pictures, cases.cue())


def test_binding_and_bounds():
    with pytest.raises(ValueError, match="different"):
        cases.binding([sha(b"a")] * 5, b"text")
    im = Image.new("RGB", (11, 7))
    for dx in (-3, 3):
        with pytest.raises(ValueError, match="outside"):
            cases.exact(im, [2, 0, 7, 7], dx)
    assert cases.exact(im, [2, 0, 7, 7], -2) == cases.exact(im, [2, 0, 7, 7], 2)


def test_strict_pair_support():
    best, accept, gap = local.decision([[0.8, 0.7, 0.6], [0.2, 0.3, 0.4]])
    assert (best, accept, gap) == (0, True, 0.5)
    assert local.decision([[0.5, 0.5, 0.3], [0.5, 0.5, 0.3]]) == (0, False, 0)
    # Tie against the reference similarity and a split decision must both abstain.
    assert local.decision([[0.1] * 3, [0.9, 0.6, 0.75]])[:2] == (1, False)
    assert local.decision([[0.9, 0.2, 0.1], [0.8, 0.6, 0.1]])[:2] == (1, False)
    for invalid in (False, 1.1, float("nan")):
        with pytest.raises(ValueError, match="Cosine"):
            local.decision([[0.1, invalid, 0.5], [0.2] * 3])


def test_boundary_ties_against_enumeration(study):
    for family in score.FAMILIES:
        rows = [r for r in study["rows"] if r["family"] == family]
        for arm in cases.ARMS:
            for method in score.READERS:
                value = score.budget(rows, arm, method)
                assert score.budget(rows[::-1], arm, method) == value
                answers = [row["decisions"][arm][method] for row in rows]
                choices = [
                    (sorted((a["rank"] for a in c), reverse=True), sum(a["best"] == "hit" for a in c))
                    for c in combinations(answers, 3)
                ]
                top = max(ranks for ranks, _ in choices)
                hits = [n for ranks, n in choices if ranks == top]
                assert (value["low"], value["high"]) == (min(hits), max(hits))
                assert value["hit"] in hits


def test_bad_answer_is_retained(study):
    req = study["order"]["requests"][0]
    raw = dict(study["raw"])
    raw[req["key"]] = '{"guess":"A"}'
    result = score.score(study["order"], raw, study["local"])
    totals = result["metrics"]["astra"]["totals"][req["arm"]]
    assert totals["listed"]["invalid"] + totals["missing"]["invalid"] == 1
    answer = result["rows"][req["index"]]["decisions"][req["arm"]]["astra"]
    assert answer["best"] == "invalid" and answer["rank"] == -1
    raw.pop(req["key"])
    with pytest.raises(ValueError, match="keys"):
        score.score(study["order"], raw, study["local"])


def test_wrong_case_or_score_rejected(study):
    order = copy.deepcopy(study["order"])
    order["plan"]["cases"][0]["dx"] += 1
    altered = {**study["local"], "order": "different"}
    with pytest.raises(ValueError, match="inputs"):
        score.score(order, study["raw"], study["local"])
    with pytest.raises(ValueError, match="inputs"):
        score.score(study["order"], study["raw"], altered)
