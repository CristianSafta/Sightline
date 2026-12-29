"""The mask, the target and the missing answers stay in the same pair."""

from __future__ import annotations

from itertools import product

import pytest

from tools.referent.sample import CAMERA, SITE
from tools.referent.stress_score import cases, comparison, stats, status, summarize, validate


def small():
    return {str(i): dict(head="AB"[i % 2], site="B", view="left", spacing=1) for i in range(4)}


def assign(values):
    return dict(zip(cases(small()), values, strict=True))


def test_pair_partition():
    settings = small()
    a = assign("ABBAAAUB")
    assert status(settings, a) == dict(
        zip(settings, ("tracks", "reverse", "same", "incomplete"), strict=True)
    )
    result = summarize(settings, a)
    assert result["answered"] == 7
    assert result["correct"] == 4
    assert result["aligned"] == 3
    assert result["opposed"] == 1
    assert result["unclear"] == 1


def test_same_head_rule():
    settings = small()
    r = summarize(settings, {k: k[-2] for k in cases(settings)})
    assert r["correct"] == r["same"] == 4
    assert r["opposed"] == r["tracks"] == 0
    assert r["follows_head"] == r["answered"] == 8


def test_order_and_unanswered():
    settings = small()
    x = assign("ABABAABB")
    y = assign("UBABABUA")
    r = comparison(settings, x, y)
    assert r["both"] == r["lost"] == r["gained"] == r["neither"] == 1
    assert r["net"] == 0
    assert r["pictures"]["hit"]["unclear"] == 1
    assert r["pictures"]["miss"]["unclear"] == 1
    assert r["differences"] == dict(zip(settings, (-1, 0, 1, 0), strict=True))
    modes = dict(native=x, half=x, quarter=y, lower=x, eyes=y)
    result = stats(settings, modes)
    assert result["comparisons"]["eyes_vs_lower"] == r
    assert result["comparisons"]["quarter_vs_native"] == r
    assert result["summary"]["native"]["view"]["left"]["correct"] == 6
    modes["eyes"] = {**y, "extra": "A"}
    with pytest.raises(ValueError, match="Unexpected trial"):
        stats(settings, modes)


def example():
    out = {}
    for i, (site, view, spacing) in enumerate(product(SITE, CAMERA, (1, 2, 3))):
        k = f"{i + 1:02}"
        h = "A" if i < 8 else "B"
        first = h if i % 2 else "BA"[int(h == "B")]
        out[k] = dict(
            site=site,
            view=view,
            spacing=spacing,
            head=h,
            first=first,
            ids={h + "A": 2 * i, h + "B": 2 * i + 1},
            protected=[(1, 2, 3, 4)] if k == "13" else [],
        )
    return out


def test_detect_old_query_or_reference():
    frame = example()
    validate(frame, {})
    with pytest.raises(ValueError, match="reuse"):
        validate(frame, {"old": dict(ids={}, refs={"B": 27})})
    frame["01"]["ids"]["AA"] = 3
    with pytest.raises(ValueError, match="reuse"):
        validate(frame, {})


def test_guard_is_predefined():
    frame = example()
    frame["13"]["protected"] = []
    with pytest.raises(ValueError, match="Protected area"):
        validate(frame, {})
