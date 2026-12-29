"""Synthetic checks. No downloaded package or trial photo is needed."""

from __future__ import annotations

import itertools
from hashlib import sha256

import numpy as np
import pytest

from tools.carton_ocr.match import GOD, MILK, TROP, YOGHURT, Choice, choose, cues, options
from tools.carton_ocr.reader import Line, decode, detection_input, recognition_input
from tools.carton_ocr.run import digest, inputs, pack, predict
from tools.packs.cases import cue, terms


@pytest.fixture(scope="module")
def spec():
    return terms()


def line(text, score=0.96, x=30, y=30, w=40, h=10):
    return Line(text, score, [[x, y], [x + w, y], [x + w, y + h], [x, y + h]])


def test_real_prompt_shape_with_every_possible_option_order(spec):
    _, families, _ = spec
    for omitted, family in families.items():
        remaining = [i for i in families if i != omitted and families[i] == family]
        for order in itertools.permutations(remaining):
            prompt = cue(spec, omitted, order)
            parsed, keys = options(prompt)
            assert parsed == family and len(keys) == len(order)
            assert choose(prompt, 100, 100, []) == Choice("A", False, 0.0, True)


@pytest.mark.parametrize(
    ("family", "text", "expected"),
    [
        (GOD, "ENBART ÄPPLE", {"only", "apple"}),
        (GOD, "RO\u0308D GRAPEFRUKT", {"red", "grapefruit"}),
        (GOD, "100% juice", set()),
        (GOD, "100% orange", {"only", "orange"}),
        (TROP, "Grape", set()),
        (TROP, "GRAPEFRUIT", {"grapefruit"}),
        (MILK, "laktos fri 1,5 % fett", {"laktosfri", "1.5%"}),
        (MILK, "standard mjölk 3,0%", {"standardmjölk", "3%"}),
        (MILK, "laktos 15%", {"15%"}),
        (YOGHURT, "MILD LÄTTYOGHURT NATURELL 0.5%FETT", {"mild", "plain", "0.5%"}),
    ],
)
def test_translation(family, text, expected):
    assert cues(family, text) == expected


def test_missing_blend_cannot_turn_into_single_fruit(spec):
    lines = [line("orange & red"), line("grapefruit", y=41)]
    present = choose(cue(spec, 30, [31, 32, 33]), 100, 100, lines)
    assert present == Choice("B", True, (4 + 0.48) / 5, False)
    missing = choose(cue(spec, 32, [33, 31, 30]), 100, 100, lines)
    assert missing == Choice("A", False, 0.0, True)
    assert not choose(cue(spec, 32, [33, 31, 30]), 100, 100, [line("orange")]).accept


def test_two_packs_are_never_combined_horizontally(spec):
    prompt = cue(spec, 36, [34, 35, 37])
    left = line("GOLDEN", x=20, w=20)
    right = line("GRAPEFRUIT", x=60, w=20)
    result = choose(prompt, 100, 100, [left, right])
    assert result.guess == "B" and not result.accept and result.rank < 0.4
    assert choose(prompt, 100, 100, [left, line("grapefruit", x=25, y=43, w=20)]).accept
    assert not choose(prompt, 100, 100, [line("golden grapefruit", x=1, w=12)]).accept


def test_shared_and_conflicting_milk_cues(spec):
    prompt = cue(spec, 41, [40, 38, 39])
    assert choose(prompt, 100, 100, [line("Mellanmjölk 1,5 %")]) == Choice("A", False, 0.4, True)
    assert choose(prompt, 100, 100, [line("laktosfri 1,5%")]).guess == "C"
    for phrase in ("eko laktosfri 1,5%", "inte laktosfri 1.5%", "eko 15%", "laktosfri"):
        assert not choose(prompt, 100, 100, [line(phrase)]).accept
    assert not choose(cue(spec, 39, [40, 38, 41]), 100, 100, [line("laktosfri 1.5%")]).accept


def test_unrounded_cutoffs_and_separate_percentage(spec):
    prompt = cue(spec, 55, [54, 53])
    example = [line("mild vanilj", 0.8), line("2%FETT", y=81)]
    assert choose(prompt, 100, 100, example).accept
    example[0] = line("mild vanilj", 0.79999)
    assert not choose(prompt, 100, 100, example).accept
    assert choose(prompt, 100, 100, [line("vanilj", 0.6)]).guess == "B"
    assert choose(prompt, 100, 100, [line("vanilj", 0.59999)]).tie
    assert not choose(
        prompt, 100, 100, [line("mild vanilj", x=20, w=15), line("2%", x=60, w=15, y=80)]
    ).accept


def test_decode_repeated_letters_and_blank():
    prob = np.eye(4, dtype=np.float32)[[0, 1, 1, 0, 1, 2, 2, 3]]
    assert decode(prob, ["", "å", "ö", " "]) == ("ååö ", 1.0)
    assert decode(prob[:1], ["", "å", "ö", " "]) == ("", 0.0)
    with pytest.raises(ValueError):
        decode(prob, ["", "ö"])


def test_geometry():
    frame = np.full((348, 348, 3), 255, np.uint8)
    assert detection_input(frame).shape == (1, 3, 736, 736)
    small = recognition_input(frame[:24, :80])
    assert small.shape == (1, 3, 48, 320)
    assert np.all(small[:, :, :, :160] == 1)
    assert np.all(small[:, :, :, 160:] == 0)


def test_private_output_and_prompt_binding(spec, tmp_path):
    prompt = cue(spec, 55, [53, 54])
    png = b"synthetic"
    key = digest(prompt + sha256(png).digest())[:12]
    folder = tmp_path / key
    folder.mkdir()
    (folder / "read.txt").write_bytes(prompt)
    (folder / "1.png").write_bytes(png)
    record, private = predict(lambda _: (100, 100, [line("SECRET mild vanilj 2%")]), *inputs(folder))
    assert record["accept"] and record["png_sha256"] == digest(png)
    assert b"SECRET" not in pack(record) and b"SECRET" in pack(private)
    (folder / "1.png").write_bytes(b"unbound")
    with pytest.raises(ValueError, match="mismatch"):
        inputs(folder)
