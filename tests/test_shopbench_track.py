"""Checks for the seeded product experiment, independent of optional videos and model weights."""

import json

from scripts import shopbench_track as tracker


def unit(y, pixels=80):
    return {"xyz": [0, y, 1], "pixels": pixels, "xy": [0.5, 0.5]}


def test_clearance_requires_visible_unit_strictly_beyond_the_rail():
    assert not tracker.clear(unit(0.0675))
    assert not tracker.clear(unit(0.06751, 79))
    assert tracker.clear(unit(0.06751))


def test_evidence_is_bound_to_the_right_product_and_the_right_excursion():
    truth = {
        "products": [
            dict(id="a", initial="upper", final="upper"),
            dict(id="b", initial="lower", final="lower"),
        ],
        "events": [
            dict(kind=k, product="a", start_ms=t)
            for k, t in [("lift", 100), ("return", 400), ("lift", 500), ("return", 800)]
        ],
        "tracks": [
            dict(ms=t * 100, units={"a": unit(0.1 if t in (1, 5) else 0.0), "b": unit(0.0)})
            for t in range(9)
        ],
    }
    result = dict(
        winner=1,
        tracks=[
            dict(points=[[160, 90]] * 9, selected=tracker.even5(9)),
            dict(points=[[160, 90]] + [[180, 90]] + [[160, 90]] * 7, selected=[0, 1, 3, 5, 8]),
        ],
    )
    assert tracker.excursions(truth) == [("a", {1}), ("a", {5})]
    row = tracker.score_visit(truth, result)
    assert row["selected_hits"] == 2 and row["even_hits"] == 0
    # The picture shows a clear unit even though the rule followed the wrong print.
    assert row["rule"] == "return" and row["peak"] == 1 and not row["supported"]
    assert tracker.even5(11) == [0, 3, 5, 8, 10]


def test_gaps_do_not_establish_stasis_or_return():
    home = [100, 40]
    t = dict(points=[home] * 5)
    visit = dict(winner=0, tracks=[t])
    assert tracker.decide(visit) == ("stayed", None)
    t["points"][1] = "missing"
    assert tracker.decide(visit) == ("unknown", None)
    t["points"][2] = [116, 40]
    t["points"][4] = [104, 40]
    assert tracker.decide(visit) == ("return", 2)
    t["points"][4] = "missing"
    assert tracker.decide(visit) == ("unknown", None)


def test_selector_uses_earlier_middle_of_first_longest_interior_gap():
    point = [1, 1]
    assert tracker.gap_frame(["missing", point, point, point, "ambiguous"]) is None
    assert tracker.gap_frame([point, "missing", "ambiguous", point, "missing", "missing", point]) == 1


def test_excludes_seeds_and_hidden_points_and_counts_visible_gaps():
    truth = dict(
        products=[dict(id="a")],
        tracks=[dict(units={"a": unit(0.1, n)}) for n in (100, 100, 100, 80, 79)],
    )
    result = dict(tracks=[dict(points=[[160, 90], [164, 90], [165, 90], "ambiguous", [160, 90]])])
    counts = tracker.localization(truth, result)
    assert counts["visible"] == 3 and counts["observed"] == 2 and counts["within_12px"] == 1
    assert counts["clear_within_12px"] == 1


def test_published_development_comparison_includes_every_visit():
    data = json.loads(tracker.REPORT.read_bytes())
    assert data["split"] == "dev"
    assert data["tracker_sha256"] == tracker.digest(tracker.TRACKER.read_bytes())
    assert data["bridge_sha256"] == tracker.digest(tracker.BRIDGE.read_bytes())
    rows = list(data["cases"].values())
    summary = data["summary"]
    assert len(rows) == summary["visits"] == 144
    assert (summary["restored"], summary["controls"], summary["changed"]) == (48, 42, 54)
    assert summary["return_events"] == sum(r["returns"] for r in rows) == 72
    assert all(len(set(r["selected5"])) == 5 for r in rows)
    for method, key in (("selected5", "selected_hits"), ("even5", "even_hits")):
        assert summary[method]["event_hits"] == sum(r[key] for r in rows)
        assert summary[method]["restored_hits"] == sum(
            r[key] > 0 for r in rows if r["group"] == "restored"
        )
    assert all(r["gap"] in r["selected5"] for r in rows if r["gap_hit"])
    if (tracker.DATA / "manifest.json").is_file():
        manifest, cases = tracker.load_dev()
        assert data["manifest_sha256"] == manifest
        assert [r["id"] for r in cases] == list(data["cases"])
