"""Boundary cases in the real can replay. No models, private frames or external files."""

import numpy as np
import pytest

from tools.soup.cases import CAN, SCENES, cases, sequence
from tools.soup.score import METHODS, decide, grade, parse, read_mask, stored_mask, summary


def test_all_other_recordings():
    held = cases("held")
    assert len(set(held)) == 96
    assert set(scene for scene, _ in held) == set(SCENES) - {CAN}
    assert all(
        (i * SCENES[s] // k) <= n < ((i + 1) * SCENES[s] // k)
        for s in sorted(set(SCENES) - {CAN})
        for k in [12 if CAN in s else 8]
        for i, n in enumerate(n for name, n in held if name == s)
    )
    assert sequence("held") != held and set(sequence("held")) == set(held)
    assert set(held).isdisjoint(cases("solo"))


def test_points_and_masks():
    a = np.zeros((480, 640), bool)
    a[479, 639] = a[0, 0] = a[301, 177] = True
    mask = read_mask(stored_mask(a))
    assert np.array_equal(mask, a)
    assert parse('{"x":null,"y":null}') is None
    assert grade(parse('{"y":479,"x":639}'), "target", mask) == "hit"
    assert grade([177, 301], "target", mask) == "hit"
    assert grade([176, 301], "target", mask) == "off"
    assert grade([177, 301], "distractor", None) == "false"
    assert grade([177, 301], "excluded", mask) == "hit"
    assert grade(None, "distractor", None) == "withheld"
    assert grade("invalid", "target", mask) == "invalid"


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        "{}",
        '{"x":true,"y":2}',
        '{"x":42,"y":null}',
        '{"x":640,"y":0}',
        '{"x":200.0,"y":34}',
        '{"x":1,"y":2,"y":3}',
        '{"x":1,"y":2,"extra":3}',
    ],
)
def test_bad_points(invalid):
    assert parse(invalid) == "invalid"


def test_routers():
    a = [10, 0]
    b = [42, 0]
    c = [150, 1]
    assert decide(None, a, b)["agreement"] == a
    assert decide(None, a, [42, 1])["agreement"] is None
    assert decide(c, None, b)["fallback"] == b
    assert decide(c, None, b)["color_dino"] == c
    assert decide(c, None, b)["color_astra"] == c
    assert decide(None, None, b)["color_astra"] == b
    assert decide(None, a, "invalid")["agreement"] == "invalid"
    assert decide(None, a, "invalid")["fallback"] == a
    assert decide(a, None, "invalid")["agreement"] is None
    with pytest.raises(ValueError):
        decide([False, 1], a, b)

    def case(color, dino, astra, kind):
        return {
            "kind": kind,
            "answers": {
                m: {"point": p, "grade": grade(p, kind, np.ones((480, 640), bool))}
                for m, p in decide(color, dino, astra).items()
            },
        }

    rows = [case(a, b, c, "target"), case(None, None, b, "target"), case(a, None, None, "distractor")]
    stats = summary(rows)
    assert set(stats["metrics"]) == set(METHODS)
    assert stats["metrics"]["fallback"]["second_calls"] == 2
    assert stats["metrics"]["agreement"]["second_calls"] == 1
    assert stats["metrics"]["color_astra"]["second_calls"] == 1
    assert stats["metrics"]["color_dino"]["false"] == 1
    assert stats["pairs"]["target"]["dino"]["astra_only"] == 1
    assert stats["pairs"]["distractor"]["dino"]["both"] == 1
