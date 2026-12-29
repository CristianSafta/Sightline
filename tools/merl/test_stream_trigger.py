"""Synthetic-only checks. No recordings, labels or development caches required."""

from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from tools.merl import stream_train as train
from tools.merl import stream_trigger as st


def test_cold_start_exact_gate_and_strict_vote_boundaries():
    gate = st.Trigger()
    for vote in (48, 48, 48, 12, 18):
        assert gate.push(vote) is None
    event = gate.push(20)
    assert event == st.Alert(18, True, (12, 18, 20))
    assert event.score == 38

    gate = st.Trigger()
    for vote in (0, 0, 0, 11, 12, 18):
        assert gate.push(vote) is None
    assert gate.push(19) == st.Alert(21, False, (12, 18, 19))


def test_cooldown_and_rolling_cap_include_vetoed_candidates():
    gate = st.Trigger(cap=1)
    alerts = [a for _ in range(606) if (a := gate.push(12))]
    assert [(a.frame, a.strict) for a in alerts] == [(18, False), (1818, False)]
    assert gate.dropped == 59
    gate = st.Trigger(cap=None)
    assert [a.frame for _ in range(26) if (a := gate.push(12))] == [18, 48, 78]
    assert gate.dropped == 0


def test_dropped_trigger_still_consumes_cooldown():
    gate = st.Trigger(cap=1)
    schedule = [0] * 616
    for i in (6, 605, 606, 615):
        schedule[i - 3 : i] = [20] * 3
    assert [a.frame for c in schedule if (a := gate.push(c))] == [18, 1845]
    assert gate.dropped == 1


def test_summary_matches_trailing_windows_and_lags():
    x = np.random.default_rng(0).integers(-4, 5, size=(13, 6, 10, 4)).astype(np.float32)
    state = st.Summary()
    past = [np.zeros(30)] * 5
    for i, tile in enumerate(x):
        window = x[max(0, i - 3) : i + 1].sum(axis=0) / 4
        now = np.concatenate(
            [
                window[:, :, 0].max(1),
                window[:, :, 0].min(1),
                window[:, :, 1].max(1),
                window[:, :, 2].max(1),
                window[:, :, 3].max(1),
            ]
        )
        expected = np.concatenate(
            [
                now,
                now[:6] - past[-4][:6],
                now[12:18] - past[-5][12:18],
                now[24:] - past[-5][24:],
            ]
        )
        np.testing.assert_array_equal(state.push(tile), expected)
        past.append(now)


def test_descriptor_excludes_future_frames_and_restarts_cold():
    first = np.zeros((680, 920, 3), np.uint8)
    frame = first.copy()
    frame[340:400, 220:310] = 255
    stream = st.Descriptor()
    initial = stream.push(first)
    before = stream.push(frame)
    stream.push(255 - frame)
    other = st.Descriptor()
    np.testing.assert_array_equal(other.push(first), initial)
    np.testing.assert_array_equal(other.push(frame), before)
    assert before.shape == (48,) and before.dtype == np.float32 and np.any(before)
    with pytest.raises(ValueError):
        other.push(frame[:, :400])


def test_stream_clock_and_candidate_interface():
    class FakeForest:
        def getVotes(self, x, flags):
            assert x.shape == (1, 48) and flags == 0
            return np.array([[0, 1], [29, 19]], dtype=np.int32)

    detector = st.Detector(FakeForest(), cap=1)
    native = np.zeros((680, 920, 3), np.uint8)
    with pytest.raises(ValueError):
        detector.push(6, native)
    alerts = [a for t in range(3, 49, 3) if (a := detector.push(t, native))]
    assert alerts == [st.Alert(18, True, (19, 19, 19))]
    assert detector.trigger.dropped == 1


def test_targets_include_short_intervals_and_only_first_second():
    events = [(40, 40), (3, 90), (41, 45)]
    t = [2, 3, 32, 33, 39, 40, 45, 46]
    np.testing.assert_array_equal(st.targets(t, events), [0, 1, 1, 0, 0, 1, 1, 0])


def test_small_deterministic_forest():
    rng = np.random.default_rng(243)
    x = rng.standard_normal((400, 48)).astype(np.float32)
    y = (x[:, 0] > 0).astype(np.int32)
    left = st.votes(st.fit(x, y), x)
    right = st.votes(st.fit(x, y), x)
    np.testing.assert_array_equal(left, right)
    assert np.all((left >= 0) & (left <= st.TREES))
    with pytest.raises(ValueError):
        st.fit(x, np.zeros_like(y))
    with pytest.raises(ValueError):
        st.fit(x[:, :47], y)


@pytest.mark.parametrize("actual", [17, 18, 19])
def test_native_decode_reads_only_tenth_second_ticks_and_validates_length(monkeypatch, actual):
    class SyntheticCapture:
        index = 0
        closed = False

        def __init__(self):
            self.reads = []

        def isOpened(self):
            return True

        def get(self, prop):
            return {3: 920, 4: 680, 5: 30, 7: 18}[prop]

        def grab(self):
            self.index += 1
            return self.index <= actual

        def retrieve(self):
            self.reads.append(self.index)
            return True, np.full((680, 920, 3), self.index, np.uint8)

        def release(self):
            self.closed = True

    cap = SyntheticCapture()
    monkeypatch.setattr(train.cv2, "VideoCapture", lambda *_args: cap)
    if actual == 18:
        sample = train.extract(Path("synthetic"), [(16, 18), (3, 4)])
        assert cap.reads == [3, 6, 9, 12, 15, 18]
        assert sample.events == ((3, 4), (16, 18))
        assert sample.features.shape == (6, 48)
        np.testing.assert_array_equal(sample.targets, [1, 0, 0, 0, 0, 1])
    else:
        with pytest.raises(ValueError):
            train.extract(Path("synthetic"), [])
    assert cap.closed


def test_training_partition_is_explicit_and_uses_first_sessions(monkeypatch):
    calls = []

    def labels(source, subjects):
        assert tuple(subjects) == tuple(range(1, 9))
        for s in subjects:
            yield s, [[(2, 3)], [(5, 6)]]

    def read(path, events):
        assert events == [(2, 3)]
        calls.append(path.name)

    monkeypatch.setattr(train, "open_data", labels)
    monkeypatch.setattr(train, "extract", read)
    train.training_set(Path("synthetic"))
    assert calls == [f"{s}_1_crop.mp4" for s in range(1, 9)]


def test_out_of_fold_predictions_never_use_excluded_session(monkeypatch):
    sessions = [train.Session(3, (), np.full((1, 48), k), np.zeros(1)) for k in range(8)]
    folds = []

    def mock_fit(group):
        selected = {int(s.features[0, 0]) for s in group}
        folds.append(selected)
        return selected

    def mock_votes(fold, x):
        assert set(range(8)) - fold == {int(x[0, 0])}
        return np.array([0])

    monkeypatch.setattr(train, "train", mock_fit)
    monkeypatch.setattr(st, "votes", mock_votes)
    assert len(list(train.held_out_votes(sessions))) == 8
    assert len(folds) == 8 and all(len(f) == 7 for f in folds)


def test_alert_matching_reassigns_after_veto_and_counts_duplicates():
    events = [(10, 24), (12, 20), (29, 31)]
    alerts = [
        st.Alert(t, v >= 19, (12, v, v))
        for t, v in [(9, 21), (14, 15), (18, 20), (21, 22), (24, 22), (32, 20)]
    ]
    assert train.match(events, alerts, 0) == ({1: 2, 0: 8}, 4)
    assert train.match(events, alerts, 38) == ({1: 6, 0: 11}, 3)


def test_frontier_keeps_short_reaches_and_caps_windows():
    sess = train.Session(90, ((1, 70), (78, 78)), np.zeros((30, 48)), np.zeros(30))
    counts = np.full(30, 19)
    report = train.development([sess], [counts])
    full = report["full"]
    assert len(full["frontier"]) == 97 and full["dropped"] == 0
    assert report["strict_votes"] == 38
    best = full["frontier"][38]
    assert (best["tp"], best["fp"], best["fn"], best["short_tp"]) == (2, 1, 0, 1)
    assert full["frontier"][39]["precision"] is None
    assert full["frontier"][39]["fn"] == 2
    short = train.sweep([sess], [counts], horizon=60)
    assert short["frontier"][0]["tp"] == 1 and short["frontier"][0]["fp"] == 1
    with pytest.raises(ValueError):
        train.sweep([sess], [counts[:-1]])
    with pytest.raises(ValueError):
        train.development([sess], [np.full(30, 17)])


def test_exact_pooled_ranking_then_recall_then_larger_cutoff():
    a = dict(tp=1, fp=0, fn=1, threshold=60)
    b = dict(tp=2, fp=2, fn=0, threshold=34)
    c = {**b, "threshold": 35}
    assert train.rank(a)[0] == train.rank(b)[0] == Fraction(2, 3)
    assert train.rank(a) < train.rank(b) < train.rank(c)


def test_save_preserves_identical_repeats_and_refuses_conflicts(tmp_path):
    model = tmp_path / "model.xml"
    report = tmp_path / "development.json"
    train.save(tmp_path, b"example", {"n": 3})
    train.save(tmp_path, b"example", {"n": 3})
    assert model.read_bytes() == b"example"
    with pytest.raises(FileExistsError):
        train.save(tmp_path, b"replacement", {"n": 3})
    assert model.read_bytes() == b"example"
    model.unlink()
    previous = report.read_bytes()
    with pytest.raises(FileExistsError):
        train.save(tmp_path, b"example", {"n": 4})
    assert not model.exists() and report.read_bytes() == previous
