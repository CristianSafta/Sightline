import pytest

from scripts.can_study import replay_matches
from scripts.path_score import judge, totals
from scripts.path_study import EVEN, GAP, STORIES, check_answer, choose, decide, sequence, target


def test_template_replay_tolerates_only_one_decimal_step_in_the_diagnostic():
    point = {"x": 730.0, "y": 220.0, "correlation": 0.83888, "change": 1.5}
    recorded = {"track": [point], "answer": "return"}
    other_cpu = dict(point, correlation=0.83887)
    assert replay_matches(dict(recorded, track=[other_cpu]), recorded)
    for changed in (
        dict(other_cpu, correlation=0.83886),
        dict(other_cpu, x=730.00001),
        dict(other_cpu, y=None),
        dict(other_cpu, change=1.50001),
    ):
        assert not replay_matches(dict(recorded, track=[changed]), recorded)
    assert not replay_matches(dict(recorded, track=[]), recorded)
    assert not replay_matches(dict(recorded, answer="unknown"), recorded)
    assert not replay_matches({"correlation": 0.83887}, {"correlation": 0.83888})


@pytest.mark.parametrize("slot", ["A", "B"])
def test_timing(slot):
    source = [{"clear": 52 <= j <= 80} for j in range(133)]
    paths = [sequence(slot, name) for name in STORIES]
    quiet = paths[3]
    for j, p in enumerate(paths):
        assert len(p) == 397 and p[0] == p[-1] == quiet[0]
        ref = target(p, source)
        if j < 3:
            assert ref == dict(
                state="return", support=list(range(132 * j + 52, 132 * j + 81)), phases=145
            )
        elif j == 3:
            assert ref == dict(state="stayed", support=[], phases=0)
        else:
            assert p.count(GAP) == 61
            assert all(v == GAP or v == a == b for v, a, b in zip(p, quiet, paths[j - 3], strict=True))
            assert ref == dict(state="unknown", support=[], phases=0)
    assert len({tuple(row[i] for i in EVEN) for row in (paths[0], paths[2], paths[3])}) == 1
    assert paths[1][198] != quiet[198]


def test_picker_uses_only_the_scores():
    marks = [0] * 397
    marks[42] = marks[43] = marks[225] = 1
    marks[145] = None
    marks[376] = 2
    assert choose(marks) == [0, 42, 78, 225, 396]
    assert choose([None] * 397) == [0, 36, 72, 108, 396]
    assert decide("A", "A", [300, 226, 228, 300]) == dict(result="return", frame=1)
    assert decide("A", "A", [300, None, 300])["result"] == "unknown"
    assert decide("A", "A", [300, 286, 300])["result"] == "stayed"
    assert decide("A", "B", [300, 200, 300])["result"] == "unknown"


@pytest.mark.parametrize(
    "invalid",
    [
        '{"result":"return","frame":true}',
        '{"result":"return","frame":15}',
        '{"result":"unknown","frame":0}',
        '{"result":"stayed","frame":null,"frame":null}',
        '{"result":"return","frame":99,"other":"x"}',
    ],
)
def test_packet_enforces_a_real_frame(invalid):
    with pytest.raises(ValueError):
        check_answer(invalid, EVEN)


def test_no_credit_for_unsupported_claim():
    row = {"state": "return", "support": list(range(52, 81))}

    def result(answer, frames):
        return judge(dict(verified=True, text=answer), row, frames)

    ix = result('{"result":"return","frame":66}', EVEN)
    assert ix["result"] == "invalid" and not ix["correct"]
    gap = result('{"result":"unknown","frame":null}', EVEN)
    assert gap["correct"] and not gap["supported"]
    wrong = result('{"result":"return","frame":99}', None)
    assert not wrong["correct"]
    good = result('{"result":"return","frame":58}', None)
    rows = [dict(state="return", answers={"method": v}) for v in (ix, gap, wrong, good)]
    metrics = totals(rows, "method")
    assert metrics["witnessed"] == 1 and metrics["evidence_correct"] == 2
    assert metrics["unsupported"] == metrics["failed"] == 1
