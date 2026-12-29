from itertools import combinations

import pytest

from scripts import stream_metrics as m


def stream(events=((5, 25), (44, 89), (174, 188)), alerts=(), excess=(), extra=()):
    return m.Stream(
        (tuple(events), tuple(extra), (), (), ()), tuple(m.Candidate(*a) for a in alerts), tuple(excess)
    )


def test_inclusive_edges_and_late_calls():
    assert m.match([(58, 102)], [57, 87, 88, 89]) == ({0: 29}, [57, 88, 89])
    assert m.match([(58, 102)], [88]) == ({}, [88])
    assert m.match([(58, 102)], [88], whole=True) == ({0: 30}, [])
    assert m.match([(1799, 1820)], [1800]) == ({0: 1}, [])
    with pytest.raises(ValueError):
        m.match([(1799, 1820)], [1801])


def test_earliest_deadline_and_duplicate():
    intervals = [(1, 30), (2, 10), (25, 26)]
    assert m.match(intervals, [26, 3, 26, 28]) == ({1: 1, 2: 1, 0: 25}, [28])
    assert m.match([(2, 48)], [2, 2]) == ({0: 0}, [2])
    assert m.match([], [4]) == ({}, [4])


def test_exhaustive_alignment_on_overlaps():
    # All orderings in a small adversarial case. Brute force match cardinality.
    windows = [(1, 5), (3, 7), (6, 6), (6, 8)]

    def hits(p, events):
        if not p:
            return 0
        return max(
            [hits(p[1:], events)]
            + [
                1 + hits(p[1:], events[:i] + events[i + 1 :])
                for i, (a, b) in enumerate(events)
                if a <= p[0] <= b
            ]
        )

    for n in range(6):
        for ts in combinations(range(1, 9), n):
            assert len(m.match(windows, ts)[0]) == hits(ts, windows)


def test_capacity_uniform_sampling_and_truncation():
    # The first action spans 45 frames. Thirty of ninety phases are eligible.
    r = stream(
        events=[(1, 45), (1799, 1801), (1801, 1888)],
        alerts=[(30, 38, "reach", "unknown"), (90, 37, "reach", "inside")],
        excess=[1800],
    )
    data = m.compare([r])
    assert data["total"] == 2 and data["truncated"] == 1
    assert sum(data["grid"]["hits"]) == 32
    assert data["methods"]["gate"]["tp"] == 1
    assert data["methods"]["uncapped"]["tp"] == 2
    assert data["methods"]["strict"]["alerts"] == 1
    assert data["methods"]["strict"]["fp"] == 0
    assert data["methods"]["five"]["precision"] is None
    assert data["outcome"] == "inconclusive"
    assert data["contrasts"]["strict_to_two"]["false_reduction_pct"]["undefined"] == m.SAMPLES


def test_ask_only_where_needed():
    r = stream(
        alerts=[
            (18, 38, "reach", "withdraw"),
            (51, 37, "unknown", "reach"),
            (81, 38, "withdraw", "reach"),
            (118, 35, "reach", "other"),
        ],
        extra=[(71, 120)],
    )
    assert m.choose(r.candidates, "confirm_two") == ([18], 2)
    assert m.choose(r.candidates, "rescue_two") == ([18, 81, 118], 2)
    assert m.choose(r.candidates, "confirm_five") == ([81], 2)
    assert m.choose(r.candidates, "rescue_five") == ([18, 51, 81], 2)
    assert m.choose(r.candidates, "two") == ([18, 118], 4)
    data = m.compare([r])
    assert data["methods"]["gate"]["errors"]["late"] == 1
    assert data["methods"]["gate"]["errors"]["multiple"] == 1
    assert data["methods"]["gate"]["errors"]["withdraw"] == 2
    assert data["methods"]["strict"]["fp"] == 1
    assert data["whole_event"]["strict"]["fp"] == 0
    assert data["methods"]["rescue_five"]["images"] == 10


@pytest.mark.parametrize(
    "fp,hit,low_r,low_f,expected",
    [
        (30, 75, -5, 25, "larger_test"),
        (31, 75, -5, 24, "miss"),
        (28, 74, -5, 25, "miss"),
        (30, 75, -5.1, 29, "inconclusive"),
        (25, 79, -2, 20, "inconclusive"),
    ],
)
def test_prespecified_joint_decision(fp, hit, low_r, low_f, expected):
    scores = {"gate": {"tp": 80}, "strict": {"fp": 40}, "two": {"tp": hit, "fn": 100 - hit, "fp": fp}}
    bands = {
        "gate_to_two": {"recall_pp": {"low": low_r, "undefined": 0}},
        "strict_to_two": {"false_reduction_pct": {"low": low_f, "undefined": 0}},
    }
    assert m.decision(scores, bands) == expected


def test_invalid_order_and_explicit_zero_events():
    s = stream(events=[], alerts=[])
    r = m.compare([s])
    assert r["methods"]["strict"]["precision"] is None
    assert r["methods"]["gate"]["recall"] is None
    assert r["outcome"] == "inconclusive"
    c = (24, 29, "other", "shelf")
    with pytest.raises(ValueError):
        m.compare([stream(alerts=[c, c])])
    with pytest.raises(ValueError):
        m.compare([stream(alerts=[(18, 33, "withdraw", "unsure")])])
