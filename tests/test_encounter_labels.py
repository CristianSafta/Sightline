"""Only synthetic annotations and replies. No MERL videos or readers required."""

from types import SimpleNamespace

import pytest

from scripts.encounter_labels import (
    choose,
    classify,
    covered,
    save_or_match,
    source_frame,
    totals,
)


def test_no_clip_before_cutoff_or_without_context():
    groups = [[(1843, 1854)], [], [], [], []]
    assert choose(9, 1950, groups, True) == (1831, (1843, 1854))
    for span in [[(1842, 1854)], [(1843, 1853)], [(1843, 1854), (1959, 1990)]]:
        with pytest.raises(ValueError):
            choose(9, 1950, [span, *groups[1:]], True)
    with pytest.raises(ValueError):
        choose(9, 1949, groups, True)


def test_controls_require_nontrivial_action_and_no_nearby_reach():
    kinds = [[], [(1850, 1864)], [], [], []]
    assert choose(19, 1950, kinds, False) == (1831, None)
    with pytest.raises(ValueError):
        choose(19, 1950, [[(1800, 1822)], *kinds[1:]], False)
    with pytest.raises(ValueError):
        choose(19, 1950, [[], [], [], [], [(1831, 1950)]], False)
    with pytest.raises(ValueError):
        choose(19, 1950, [[], [], [(1850, 1863)], [], []], False)


def test_display_tick_is_mapped_to_start_of_visible_source_frame():
    assert [source_frame(1831, t) for t in [0, 83, 167, 250, 3917]] == [1831, 1833, 1836, 1838, 1948]
    with pytest.raises(ValueError):
        source_frame(1831, 82)
    with pytest.raises(ValueError):
        source_frame(1831, 4000)
    assert covered(1831, (1833, 1836), [0, 83, 167])
    assert not covered(1831, (1833, 1836), [83, 167, 250])
    assert not covered(1831, (1833, 1836), [0, 167, 250])


def test_explicit_reach_and_timing_do_not_overwrite_each_other():
    ref = dict(start=1831, reach=[1846, 1858])
    reach = SimpleNamespace(kind="reach", ms=500)
    hit = classify(ref, [reach], [])
    assert hit["inside"] and hit["correct"] and hit["tolerant"]
    late = classify(ref, [SimpleNamespace(kind="reach", ms=1000)], [])
    assert late["correct"] and late["tolerant"] and not late["inside"]
    very_late = classify(ref, [SimpleNamespace(kind="reach", ms=1500)], [])
    assert very_late["correct"] and not very_late["tolerant"]
    for kind in ("touch", "lift", "other", "attempt"):
        mark = classify(ref, [SimpleNamespace(kind=kind, ms=500)], [])
        assert not mark["correct"] and not mark["inside"]
        assert mark["including_attempt"] == (kind == "attempt")


def test_failed_read_is_a_miss_in_both_classes():
    ref = dict(start=1831, reach=[1846, 1858])
    ctrl = dict(start=1831, reach=None)
    assert not classify(ctrl, None, [])["correct"]
    assert classify(ctrl, [], [])["correct"]
    assert not classify(ref, None, [])["correct"]
    rows = [classify(ref, None, [])] * 6 + [classify(ctrl, [], [])] * 5 + [classify(ctrl, None, [])]
    summary = totals(rows)
    assert summary["reach"]["correct"] == 0
    assert summary["control"]["correct"] == summary["correct"] == 5
    with pytest.raises(ValueError):
        totals(rows[:-1])


def test_seal_detects_a_changed_answer(tmp_path):
    path = tmp_path / "seal.json"
    save_or_match(path, {"digest": "example"})
    save_or_match(path, {"digest": "example"})
    with pytest.raises(ValueError):
        save_or_match(path, {"digest": "edited"})


def test_photo_contents_and_order_are_part_of_the_frozen_task(tmp_path):
    from scripts.encounter_labels import check_inputs
    from scripts.encounter_review import packet
    from sightline.encounters.cloud import Packet

    task = Packet("detail", (0, 83), (b"one", b"two"))
    packet(tmp_path, task)
    check_inputs(tmp_path, task)
    path = tmp_path / "detail" / "01.jpg"
    path.write_bytes(b"two")
    with pytest.raises(ValueError, match="Picture"):
        check_inputs(tmp_path, task)
    path.write_bytes(b"one")
    (tmp_path / "detail" / "03.jpg").write_bytes(b"extra")
    with pytest.raises(ValueError, match="Unexpected"):
        check_inputs(tmp_path, task)


def test_reach_requires_evidence_before_the_extension():
    import json

    from sightline.encounters.cloud import Packet, parse_detail

    task = Packet("detail", (0, 500), (b"1", b"2"))
    event = {
        "kind": "reach",
        "product": None,
        "frame": 2,
        "evidence": [2],
        "detail": "A hand extends.",
        "x": None,
        "y": None,
    }
    report = {"visibility": "clear", "moving_camera": False, "events": [event]}
    record = {"start": 1831, "reach": [1846, 1858]}
    events, _ = parse_detail(task, json.dumps(report))
    assert not classify(record, events, task.times_ms)["correct"]
    event["evidence"] = [1, 2]
    events, _ = parse_detail(task, json.dumps(report))
    assert classify(record, events, task.times_ms)["correct"]


def test_actual_normalizer_tracks_expected_source_clock(tmp_path):
    import av
    import numpy as np

    from sightline.media import normalize

    source = tmp_path / "clock.mp4"
    result = tmp_path / "visit.mp4"
    with av.open(str(source), mode="w") as clip:
        track = clip.add_stream("libx264", rate=30)
        ctx = track.codec_context
        ctx.width = ctx.height = 96
        ctx.pix_fmt = "yuv420p"
        ctx.options = {"crf": "0", "preset": "ultrafast"}
        for i in range(120):
            # A binary clock with one wide band per bit resists codec rounding.
            row = np.repeat(np.unpackbits(np.array([i], dtype=np.uint8)) * 255, 12)
            video = av.VideoFrame.from_ndarray(np.tile(row, (96, 1)), format="gray")
            clip.mux(track.encode(video))
        clip.mux(track.encode())
    with source.open("rb") as fp:
        movie = normalize(fp, result)
    assert movie.duration_ms == 4000
    observed = []
    with av.open(str(result)) as output:
        for frame in output.decode(video=0):
            bits = frame.to_ndarray(format="gray")[48, 6::12] > 127
            observed.append(int(np.packbits(bits)[0]))
    assert observed == [source_frame(0, round(i * 1000 / 12)) for i in range(48)]


def test_public_counts_are_grouped_and_reconcile():
    import json

    from scripts.encounter_labels import ROOT

    data = json.loads((ROOT / "docs" / "encounter-labels.json").read_bytes())
    assert set(data) == {"reach", "control", "correct", "including_attempt"}
    base = {"n", "usable", "selected", "reported", "correct", "including_attempt"}
    timing = {"inside", "tolerant", "picked_coverage", "even_coverage"}
    pos, neg = data["reach"], data["control"]
    assert set(pos) == base | timing and set(neg) == base
    for row in (pos, neg):
        assert row["n"] == 6 and all(type(x) is int and 0 <= x <= 6 for x in row.values())
        assert row["reported"] <= row["usable"] <= row["selected"] <= row["n"]
        assert row["including_attempt"] <= row["usable"]
    assert pos["reported"] == pos["correct"]
    assert neg["reported"] + neg["correct"] == neg["usable"]
    assert pos["inside"] <= pos["tolerant"] <= pos["correct"]
    assert pos["picked_coverage"] <= pos["selected"]
    assert data["correct"] == pos["correct"] + neg["correct"]
    assert data["including_attempt"] == pos["including_attempt"] + neg["including_attempt"]
