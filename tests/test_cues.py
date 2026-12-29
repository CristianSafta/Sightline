"""Check the pilot schedule independently of simulated or collected outcomes."""

import json
import random
import sys
from collections import Counter
from itertools import batched, pairwise, permutations

import pytest

from scripts.cues import main, render, schedule

ZONES = {"A1", "A2", "A3", "B1", "B2", "B3"}
CONDITIONS = {"turn", "steady", "occlusion"}


@pytest.mark.parametrize(("cohort", "prefix", "size"), [("development", "d", 6), ("held-out", "p", 30)])
@pytest.mark.parametrize("seed", [0, 1, 261225, 2**31 - 1])
def test_counterbalance(cohort, prefix, size, seed):
    plan = schedule(cohort, seed)
    assert list(plan) == [f"{prefix}{n:02d}" for n in range(1, size + 1)]
    sequences = set()
    for block in batched(plan.values(), 6):
        orders = [tuple(c["condition"] for c in person) for person in block]
        assert set(orders) == set(permutations(CONDITIONS))
        for condition in CONDITIONS:
            cues = [c["targets"] for person in block for c in person if c["condition"] == condition]
            totals = Counter(target for clip in cues for target in clip)
            assert totals == {**dict.fromkeys(ZONES, 6), "off": 12}
            # Different distributions across clips, no ties for the shelf leader.
            assert {len(set(clip)) for clip in cues} == {5, 6}
        for person in block:
            leaders = set()
            visited = set()
            for clip in person:
                targets = clip["targets"]
                assert len(targets) == 8
                assert targets[0] != "off"
                assert targets[:4].count("off") == targets[4:].count("off") == 1
                if clip["condition"] == "occlusion":
                    assert targets[3] != "off"
                assert all(a != b for a, b in pairwise(targets))
                sequences.add(tuple(targets))
                visits = Counter(t for t in targets if t != "off")
                assert sorted(visits.values()) in ([1, 1, 1, 3], [1, 1, 1, 1, 2])
                visited.update(visits)
                leaders.add(visits.most_common()[0][0])
            assert visited == ZONES
            assert len(leaders) == 3
    assert len(sequences) == 3 * size


def test_reproducible_and_separate():
    state = random.getstate()
    assert schedule("practice") == schedule("practice", 261225)
    assert list(schedule("practice")) == ["practice"]
    assert schedule("practice")["practice"][0] == {
        "condition": "turn",
        "targets": ["A2", "A3", "off", "A2", "off", "A2", "B1", "A1"],
    }
    first = schedule("held-out")
    assert first == schedule("held-out")
    assert first != schedule("held-out", 73)
    assert first["p01"] != schedule("development")["d01"]
    assert random.getstate() == state


@pytest.mark.parametrize(
    ("cohort", "seed"), [("live", 1), ("practice", -1), ("held-out", 2**31), ("development", True)]
)
def test_invalid_schedule(cohort, seed):
    with pytest.raises(ValueError):
        schedule(cohort, seed)


def test_cli_generates_only_a_plan_and_never_overwrites(tmp_path, monkeypatch):
    out = tmp_path / "new" / "practice.html"
    monkeypatch.setattr(sys, "argv", ["scripts.cues", "--output", str(out)])
    main()
    html = out.read_text(encoding="utf-8")
    assert html == render("practice")
    payload = html.split('<script id="plan" type="application/json">')[1].split("</script>")[0]
    assert json.loads(payload) == {
        "schema": "sightline-cues/1",
        "cohort": "practice",
        "seed": 261225,
        "schedule": schedule("practice"),
    }
    assert "default-src 'none'" in html
    assert "<style>" in html and "<script>" in html
    assert all(token not in html for token in ("<script src=", "getUserMedia", "fetch(", "localStorage"))
    monkeypatch.setattr(sys, "argv", ["scripts.cues", "--cohort", "development", "--output", str(out)])
    with pytest.raises(SystemExit, match="2"):
        main()
    assert out.read_text(encoding="utf-8") == html
