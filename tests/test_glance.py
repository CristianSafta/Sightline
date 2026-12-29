"""Frozen denominators and image integrity for independent pupil/hand changes."""

import numpy as np
import pytest

from tools.customer.trial import canonical, sha
from tools.glance import local, packets, repeat, score
from tools.glance.packets import ALL, NAMES, SIZE
from tools.glance.score import scores


def by_eye():
    return {k: k[-1] for k in NAMES}


def test_one_decision_per_picture_and_unrelated_contexts():
    fake = {k: {"png": sha(k.encode())} for k in ALL}
    order, ids = packets.order_for(fake, packets.instructions())
    second, repeat_ids = repeat.schedule(dict(reversed(list(fake.items()))))
    assert len(order) == 38 and len(second) == 36 and ids == repeat_ids
    assert set(order) - set(second) == {ids[k] for k in packets.LATE}
    assert order != second and order == packets.order_for(fake, packets.instructions())[0]
    fake[NAMES[0]] = fake[NAMES[1]]
    with pytest.raises(ValueError, match="Duplicate"):
        packets.order_for(fake, packets.instructions())


def test_film_is_six_frames_before_grip():
    films = packets.late_frames()
    assert set(films) == set(packets.LATE)
    for name, row in films.items():
        can = row["drinks"][name[-1]]
        assert not can["grip"]
        assert 2.73 < min(can["gap_mm"]) < 2.74
        assert packets.LATE_FRAME == packets.LATE_BRANCH + 36 == 67 - 24 // 4


def test_eyes_alone_have_no_response_to_arm_or_head():
    ans = by_eye()
    match = scores(ans)
    assert match["total"]["correct"] == match["total"]["n"] == 36
    assert match["camera"]["side"]["pairs"]["tracks"] == 9
    assert match["camera"]["aisle"]["pairs"]["tracks"] == 9
    assert match["follows_arm"] == 12
    assert match["pairs"]["eyes"]["tracks"] == 18
    for a in ("head", "arm"):
        assert match["pairs"][a]["same"] == 12
        assert repeat.effect(ans, a) == 0
    for group in match["arms"].values():
        assert group["n"] == group["correct"] == 12


def test_chasing_hand_has_half_right_without_ever_resolving_eyes():
    ans = {k: k[-3] if k[-3] != "N" else "A" for k in NAMES}
    groups = scores(ans)
    assert groups["total"]["correct"] == 18
    assert groups["follows_arm"] == 24
    assert groups["arms"]["opposed"]["correct"] == 0
    assert groups["arms"]["aligned"]["correct"] == 12
    assert groups["pairs"]["eyes"]["same"] == 18
    assert groups["pairs"]["arm"]["tracks"] == 12
    assert repeat.effect(ans, "arm") == 1
    assert repeat.effect(ans, "eyes") == 0


def test_opposites_elsewhere_and_incomplete_pairs_are_distinct():
    reversed_rows = {k: "B" if k.endswith("A") else "A" for k in NAMES}
    compare = repeat.compare(by_eye(), reversed_rows)
    assert compare["opposite"] == compare["eye_opposite"] == 36
    assert compare["effects"]["eyes"] == [1, -1]
    assert compare["both"]["eyes"] == 0
    assert compare["matrix"]["A"]["B"] == 18
    assert scores(reversed_rows)["pairs"]["eyes"]["reverse"] == 18
    mixed = by_eye()
    mixed[NAMES[0]] = "U"
    mixed[NAMES[1]] = "X"
    assert scores(mixed)["total"]["answered"] == 34
    assert scores(mixed)["pairs"]["eyes"]["incomplete"] == 1
    assert repeat.compare(mixed, mixed)["identical"] == 36
    assert repeat.compare(mixed, by_eye())["other"] == 2
    assert repeat.compare(mixed, by_eye())["both"]["eyes"] == 17
    with pytest.raises(ValueError):
        scores({NAMES[0]: "A"})


def test_each_intervention_changes_only_one_input_label():
    for axis, expected in (("eyes", 18), ("arm", 12), ("head", 12)):
        pos = score.AXES[axis][0]
        pairs = set(score.pairs(axis))
        assert len(pairs) == expected
        for a, b in pairs:
            assert a in NAMES and b in NAMES
            assert [
                i for i, (x, y) in enumerate(zip(a.split("-"), b.split("-"), strict=True)) if x != y
            ] == [pos]


def test_deltas_round_trip_without_clamping():
    a = np.arange(256, dtype=np.uint8)
    b = a[::-1].copy()
    tiles = SIZE[0] * SIZE[1] * 3 // len(a)
    actual = a.tobytes() * tiles
    base = b.tobytes() * tiles
    delta = packets.combine(actual, base, False)
    webp = canonical(delta, "WEBP")
    rebuilt = packets.combine(base, packets.read_pixels(webp, "WEBP"), True)
    assert rebuilt == actual
    with pytest.raises(ValueError, match="format"):
        packets.read_pixels(webp, "PNG")


def test_local_heat_uses_cell_centres_inside_each_can():
    local.plan()
    row = dict(
        head_box=[20, 200, 120, 260],
        drinks={"A": {"box": [600, 150, 710, 270]}, "B": {"box": [600, 300, 710, 400]}},
    )
    heat = np.zeros((64, 64))
    heat[20, 32] = 0.15
    heat[30, 32] = 0.14
    heat[22, 37] = 0.22
    out = local.prediction(row, heat, 0.95)
    local.validate(row, out)
    assert out["boxes"] == dict(A=0.15, B=0.14)
    assert local.choice(out) == "A" and local.location(row, out) == "X"
    heat[30, 32] = 0.24
    out = local.prediction(row, heat, 0.95)
    assert out["px"] == [650, 343.125]
    assert local.location(row, out) == local.choice(out) == "B"
    assert local.location(row, {**out, "inside": 0.49}) == "U"
    heat[20, 32] = 0.24
    assert local.choice(local.prediction(row, heat, 1)) == "U"
    bad = {**out, "strength": 0.27}
    with pytest.raises(ValueError, match="Peak in box"):
        local.validate(row, bad)
