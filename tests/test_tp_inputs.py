"""Cross-pose assignment, geometry and effects on synthetic pixels."""

from collections import Counter
from itertools import combinations

import numpy as np
import pytest

from tools.turn_pairs import check_inputs, design, match, packets


def test_cycle_and_chronology():
    assert design.balance() == 984
    assignments = list(design.plan())
    assert len(assignments) == len({(g, p) for g, p, *_ in assignments}) == 150
    assert sum(extra for g, p, forward, extra in assignments) == 24
    for g in design.GROUPS:
        earlier = {p[0] if left else p[1] for h, p, left, _ in assignments if g == h}
        assert earlier == {"m", "l", "r"}
        assert sum(extra for h, p, left, extra in assignments if g == h) <= 1
    by_side = Counter()
    for _g, _p, left, extra in assignments:
        for target in design.CHANGED:
            truth = "A" if target == "52" else "B"
            screen = design.side(truth, left)
            assert design.side(screen, left) == truth
            by_side[extra, target, screen] += 1
        assert design.side("U", left) == "U" and design.side("X", left) == "X"
    assert sorted(by_side.values()) == [12] * 4 + [63] * 4
    with pytest.raises(ValueError):
        design.side("?", True)
    with pytest.raises(ValueError):
        design.side("B", "False")
    with pytest.raises(ValueError):
        design.sequence(["value"] * 984)


def test_prompt_and_permutation():
    assert "steeply downward" in packets.question()
    q = [str(i) for i in range(984)]
    assert design.sequence(q) == design.sequence(q[::-1])
    assert sorted(design.sequence(q)) == sorted(q)


def test_mask_anchors_and_padding():
    heads = {(p, m): (50 + j, 80, 186 + j, 268) for j, p in enumerate("mlr") for m in "25"}
    area = packets.region(heads.values())
    assert area[2] - area[0] == 208
    masks = {p: (42 + i, 37 + i, 118 + i, 72 + i) for i, p in enumerate("mlr")}
    full = packets.bands(area, heads, masks)
    a, b, c, d = full["eyes"]
    assert full["lower"] == (a, d + 8, c, 2 * d + 8 - b)
    assert c - a == 80 and d - b == 37
    for boxes in [[(0, 1, 23, 20)], [(1531, 940, 1920, 1080)], [(28, 28, 46, 38), (53, 44, 88, 131)]]:
        x, y, w = check_inputs.square(boxes, 8)
        assert packets.region(boxes) == (x, y, x + w, y + w)
    with pytest.raises(ValueError):
        packets.region([(1, 1, 1920, 1080)])


@pytest.mark.parametrize("mode", design.MODES)
def test_panel_pixels_and_order(mode, tmp_path):
    rgb = np.zeros((1080, 1920, 3), dtype=np.uint8)
    rng = np.random.default_rng(42)
    rgb[20:100, 10:90] = rng.integers(0, 256, (80, 80, 3), dtype=np.uint8)
    before = rgb.copy()
    area = (10, 20, 90, 100)
    masks = {"eyes": (12, 36, 89, 43), "lower": (12, 51, 89, 58)}
    src = rgb[20:100, 10:90]
    out = packets.condition(rgb, area, masks, mode)
    assert np.array_equal(rgb, before)
    if mode == "visible":
        np.testing.assert_array_equal(src, out)
    else:
        check_inputs.compare_mode(mode, out, src, (10, 20, 80), masks)
        corrupted = out.copy()
        corrupted[-1, -1, 1] ^= 1
        with pytest.raises(ValueError):
            check_inputs.compare_mode(mode, corrupted, src, (10, 20, 80), masks)
    data = packets.png(out, np.zeros_like(out), False)
    path = tmp_path / "pic.png"
    path.write_bytes(data)
    a, b = check_inputs.panels(path, packets.sha(data))
    assert not a.any() and np.array_equal(b, out)
    with pytest.raises(ValueError):
        check_inputs.panels(path, "0" * 64)


def test_match_before_cost_and_order():
    edges = {
        ("a", "b"): (0, ("lr", "b", "a")),
        ("a", "c"): (4, ("ml", "c", "a")),
        ("b", "d"): (1, ("mr", "b", "d")),
    }
    assert match.optimal(edges) == (("ml", "c", "a"), ("mr", "b", "d"))
    edges["c", "d"] = (5, ("lr", "d", "c"))
    assert match.optimal(edges) == (("lr", "b", "a"), ("lr", "d", "c"))
    edges["c", "d"] = (6, ("lr", "d", "c"))
    assert match.optimal(edges) == (("ml", "c", "a"), ("mr", "b", "d"))


def test_matching_agrees_with_complete_enumeration():
    rng = np.random.default_rng(741)
    for _ in range(60):
        pairs = list(combinations("abcdex", 2))
        edges = {
            pairs[i]: (int(rng.integers(0, 7)), ("ml", *pairs[i]))
            for i in rng.choice(len(pairs), 8, replace=False)
        }
        legal = [
            subset
            for n in range(4)
            for subset in combinations(edges, n)
            if len({v for e in subset for v in e}) == 2 * n
        ]
        expected = min(
            (-len(s), sum(edges[e][0] for e in s), tuple(sorted(edges[e][1] for e in s))) for s in legal
        )
        assert match.optimal(edges) == expected[2]
