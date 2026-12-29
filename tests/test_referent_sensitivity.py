"""Reproduce the direction counts and exercise geometry and pixels without any original photos."""

import pytest
from PIL import Image

from tools.customer.trial import ROOT, load
from tools.referent.sample import MODES
from tools.referent.sensitivity import directions, features, geometry, nearest


def test_public_choices_reproduce_side_transitions():
    main = load(ROOT / "docs/referent.json")
    rows = directions(main["sample"]["settings"], main["answers"])
    assert rows == load(ROOT / "docs/referent-sensitivity.json")["directions"]
    assert rows["close_to_examples_by_target"] == {"L": {"LL": 36}, "R": {"RR": 33, "UR": 3}}
    assert rows["close_unclear_by_letter"] == {"A": 2, "B": 1}
    for mode, counts in rows["pairs"].items():
        for axis, pairs in counts.items():
            assert sum(pairs.values()) == 36
            assert pairs["LR"] == main["summary"][mode][axis]["tracks"]


@pytest.mark.parametrize("right", ["A", "B"])
def test_order_both_axes_by_image_position(right):
    replies = {"s" + h + y: h for h in "AB" for y in "AB"}
    answers = {mode: replies.copy() for mode in MODES}
    answers["close"]["s" + right * 2] = "U"
    rows = directions({"s": {"first": right}}, answers)
    assert rows["pairs"]["photo"] == {"eyes": {"LL": 1, "RR": 1}, "head": {"LR": 2}}
    assert rows["pairs"]["close"] == {"eyes": {"LL": 1, "RU": 1}, "head": {"LR": 1, "LU": 1}}
    assert rows["close_unclear_by_letter"] == {right: 1}


def setting():
    ids = {h + y: h + y for h in "AB" for y in "AB"}
    return {"s": dict(ids=ids, refs={"A": "A", "B": "B"}, view="front", box=[0, 0, 32, 32])}


def test_geometry_threshold_is_inclusive_and_uses_both_axes_and_all_six_boxes():
    def row(dx=0, dy=0):
        return dict(
            face_x_min=(10 + dx) / 448,
            face_x_max=(20 + dx) / 448,
            face_y_min=(10 + dy) / 448,
            face_y_max=(20 + dy) / 448,
            option1_x=0.9,
            option2_x=0.1,
        )

    rows = dict(AA=row(), AB=row(2), BA=row(), BB=row(2, 1), A=row(), B=row(-2.5))
    answers = {m: {"s" + k: k[1] for k in setting()["s"]["ids"]} for m in MODES}
    answers["photo"]["sAB"] = "U"
    result = geometry(setting(), answers, rows)
    assert result["solved"]["at_most_2px"] == dict(n=1, photo=0, close=1, examples=1)
    assert result["solved"]["over_2px"] == dict(n=1, photo=1, close=1, examples=1)
    assert result["views"]["both_right"] == {"front": 2}
    assert result["crop_min_margin_px"] == 7.5
    assert result["crops_below_8px"] == 1
    rows["AB"]["option2_x"] = 0.0
    with pytest.raises(ValueError, match="layout changed"):
        geometry(setting(), answers, rows)


@pytest.mark.parametrize("variant", ["crop", "thumbnail", "border"])
def test_nearest_uses_signed_differences_and_preserves_ties(variant):
    values = dict(A=0, B=240, AA=1, AB=239, BA=2, BB=120)
    images = {k: Image.new("L", (32, 32), v) for k, v in values.items()}
    assert nearest(setting(), images, variant) == dict(
        answered=3, correct=3, follows_head=1, eye_pairs=1, head_pairs=0
    )


def test_border_omits_the_central_square():
    image = Image.new("L", (32, 32), 0)
    image.paste(255, (8, 8, 24, 24))
    box = (0, 0, 32, 32)
    border = features(image, box, "border")
    assert border.size == 32**2 - 16**2
    assert not border.any()
    assert features(image, box, "thumbnail").shape == (8, 8)
    assert features(image, box, "crop").max() == 255
