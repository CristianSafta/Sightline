"""Adversarial checks on the shelf list, rankings and stored-reader replay."""

import io
import json
from collections import Counter
from copy import deepcopy
from itertools import combinations

import pytest
from PIL import Image

from tools.packs.cases import draw, dump, png_bytes, terms
from tools.packs.embed import ROOT, sha
from tools.packs.ocr import read_choice, verify_ocr
from tools.packs.score import (
    budget,
    local_value,
    outcome,
    parse,
    rebuild,
    verify,
)


def test_names_and_sampling():
    template, families, names = terms()
    assert template.count("FAMILY") == template.count("OPTIONS") == 1
    assert names[39] == "Lactose-free milk drink, 1.5%"
    labels = (list(range(28, 59)) * 26)[:781]
    trial = draw(labels)
    assert trial == draw(labels)
    assert len({x["index"] for x in trial}) == len(trial) == 96
    by_list = Counter()
    for c in trial:
        assert labels[c["index"]] == c["target"]
        assert c["omitted"] not in c["options"]
        assert len({families[i] for i in c["options"] + [c["target"], c["omitted"]]}) == 1
        by_list[tuple(c["options"]), c["target"] in c["options"]] += 1
    assert len(by_list) == 30
    assert all(
        n == by_list[options, not listed] == (4 if len(options) == 2 else 3)
        for (options, listed), n in by_list.items()
    )
    with pytest.raises(ValueError):
        draw(labels[:-1])


def test_png_no_metadata():
    jpeg = io.BytesIO()
    Image.new("RGB", (10, 20), "red").save(jpeg, "JPEG", comment=b"do not disclose")
    png, size, digest = png_bytes(jpeg.getvalue())
    assert b"disclose" not in png
    image = Image.open(io.BytesIO(png))
    assert not image.info and image.mode == "RGB"
    assert sha(image.tobytes()) == digest and size == [10, 20]


RAW = '{"guess":"A","decision":"match","support":90,"cue":"words"}'


@pytest.mark.parametrize(
    "reply",
    [
        None,
        RAW + "x",
        RAW.replace("90", "true"),
        RAW.replace("90", "3.0"),
        RAW.replace("90", "-1"),
        RAW.replace("90", "101"),
        RAW.replace("match", "Match"),
        RAW.replace("words", "all"),
        RAW.replace('"A"', '"C"'),
        RAW.replace('"A"', '""'),
        RAW.replace("90", '90,"support":90'),
        RAW.replace("90", '90,"extra":0'),
    ],
)
def test_invalid_reply_never_gets_credit(reply):
    answer = parse(reply, [41, 39])
    assert not answer["accept"] and answer["guess"] is None
    assert outcome({"target": 38, "omitted": 38}, answer) == "invalid"


def test_letter_differs_from_sorted_local_and_defer_is_separate():
    options = [41, 39]
    astra = parse(RAW, options)
    assert astra["guess"] == 41
    local = local_value([0.35, 0], options)
    assert local["accept"] and local["guess"] == 39
    assert not local_value([0.349999, 0], options)["accept"]
    assert local_value([0.5, 0.5], options)["guess"] == 39
    present = {"omitted": 38, "target": 39}
    assert outcome(present, local) == "hit"
    assert outcome(present, astra) == "wrong"
    assert outcome(dict(present, target=38), astra) == "false"
    deferred = parse(RAW.replace("match", "unclear"), options)
    assert deferred["guess"] == 41 and outcome(present, deferred) == "defer"
    with pytest.raises(ValueError):
        local_value([0, float("nan")], options)


@pytest.mark.parametrize("hits", range(6))
def test_boundary_handles_every_tie_order(hits):
    tied = [int(i < hits) for i in range(5)]
    population = [(100, 1), *((95, h) for h in tied), (90, 1)]
    rows = [
        dict(key=str(i), source=sha(str(i).encode()), target=1, answers={"test": dict(guess=g, rank=s)})
        for i, (s, g) in enumerate(population)
    ]
    for k in range(2, 7):
        picked = budget(rows, "test", k)
        possible = [1 + sum(t) for t in combinations(tied, k - 1)]
        assert picked == budget(list(reversed(rows)), "test", k)
        assert picked["correct"] in possible
        assert (picked["low"], picked["high"]) == (min(possible), max(possible))


def test_text_reader_binding():
    case = dict(options=[41, 39], png="p")
    pred = dict(guess="B", tie=False, rank=0.8, accept=True, png_sha256="p", prompt_sha256=sha(b"test"))
    assert read_choice(pred, case, b"test")["guess"] == 39
    for key, value in [("png_sha256", "q"), ("guess", "C"), ("tie", True), ("rank", 0.5)]:
        with pytest.raises(ValueError):
            read_choice(dict(pred, **{key: value}), case, b"test")
    with pytest.raises(ValueError):
        read_choice(pred, case, b"new prompt")


def test_public_archive_can_be_replayed():
    original = json.loads((ROOT / "docs/cartons-results.json").read_bytes())
    totals = verify()
    assert totals == original["totals"] and verify_ocr()["missing"]["total"] == 48
    assert dump(rebuild(original)) == dump(original)
    changed = deepcopy(original)
    changed["cases"][0]["answers"]["astra"]["grade"] = "fake"
    assert dump(rebuild(changed)) == dump(original)
    changed["cases"][0]["raw"] = None
    assert rebuild(changed)["cases"][0]["answers"]["astra"]["grade"] == "invalid"
    changed["cases"][0]["png"] = "0" * 64
    with pytest.raises(ValueError):
        rebuild(changed)
