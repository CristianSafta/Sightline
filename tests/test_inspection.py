"""Policy integrity, branch isolation, simultaneous operators and restart recovery."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from scripts import inspection_study
from scripts.inspection_study import parse, verify
from sightline.app import create_app
from sightline.inspection.examples import installed, validate
from sightline.inspection.policy import (
    FIXTURE,
    Plan,
    advance,
    begin,
    choices,
    graph,
    locate,
    plan_at,
)


def client(home):
    return TestClient(
        create_app(home, demo=None, ui=None),
        base_url="http://127.0.0.1",
        headers={"x-sightline": "1"},
    )


def apply(case, steps):
    state = begin(case)
    for command in steps.split():
        state = advance(case, state, command)
    return state


def test_check_views():
    assert verify() == 5
    assert locate(parse('{"A":"empty","B":"berry"}')) == "B"
    assert locate(parse('{"B":"empty","A":"berry"}')) == "A"
    for reply in (
        "null",
        None,
        '{"B":"empty","A":"berry","A":"berry"}',
        "{}",
        '{"A":"unknown","B":"berry"}',
        '{"A":"berry","B":"berry"}',
        '{"A":"empty","B":"empty"}',
        '{"A":"berry","B":"empty","note":"x"}',
    ):
        assert locate(parse(reply)) == "unknown"


def test_different_png_encoding_is_diagnosed_before_matching_replies(monkeypatch):
    entries = inspection_study.packets()
    entry = entries.pop(next(iter(entries)))
    entries["different-key"] = {**entry, "png": "0" * 64}
    monkeypatch.setattr(inspection_study, "packets", lambda root: entries)
    with pytest.raises(ValueError, match="Inspection PNG bytes differ"):
        verify()


def test_plan_times_and_ambiguity():
    early = Plan(7, -60, ("A",))
    later = Plan(8, 5, ("A", "B"), announced=3)
    assert plan_at((early, later), FIXTURE, 4) == early
    assert plan_at((early, later), FIXTURE, 5) == later
    assert plan_at((early, replace(later, published=False)), FIXTURE, 9) == early
    assert plan_at((early, replace(later, fixture="another cooler")), FIXTURE, 9) == early
    assert plan_at((early, replace(later, effective=None)), FIXTURE, 1) == early
    assert plan_at((early, replace(later, effective=None)), FIXTURE, 9) is None
    assert plan_at((early, later, replace(later, slots=("A",), revision=9)), FIXTURE, 9) is None
    assert plan_at((early, replace(later, revision=7)), FIXTURE, 9) is None
    assert plan_at((early, later), FIXTURE, -70) is None


@pytest.mark.parametrize(
    ("name", "steps", "status"),
    [
        ("recheck", "", "pending"),
        ("recheck", "inspect slot-b", "confirmed"),
        ("recheck", "inspect slot-b report", "reported"),
        ("recheck", "inspect slot-b report check", "verify-photo"),
        ("recheck", "inspect slot-b report check slot-a", "verified"),
        ("recheck", "inspect slot-b report check unclear", "need-view"),
        ("recheck", "inspect slot-b report check slot-b", "disagree"),
        ("revised", "withdraw", "withdrawn"),
        ("clear", "inspect slot-a", "already-clear"),
        ("sign", "inspect slot-a", "need-view"),
        ("sign", "inspect unclear retake slot-b report check slot-a", "verified"),
        ("remaining", "inspect slot-b report check slot-b", "not-fixed"),
        ("location", "inspect", "wrong-fixture"),
        ("late", "inspect slot-b report check", "superseded"),
        ("schedule", "", "plan-hold"),
    ],
)
def test_cases(name, steps, status):
    state = apply(installed()[1][name], steps)
    assert state.status == status
    assert state.fields()["verified"] == (status == "verified")


def test_observation_and_confirmation_constraints():
    _, cases = installed()
    base = cases["recheck"]
    for image, reason in [
        (replace(base.confirmation, at=15), "stale-photo"),
        (replace(base.confirmation, key=base.capture.key), "stale-photo"),
        (replace(base.confirmation, digest=base.capture.digest), "stale-photo"),
        (replace(base.confirmation, digest=base.start_digest), "stale-photo"),
        (replace(base.confirmation, digest=base.views[0].digest), "stale-photo"),
        (replace(base.confirmation, fixture="Cooler 07"), "wrong-fixture"),
    ]:
        state = apply(replace(base, confirmation=image), "inspect slot-b report check")
        assert state.reported and state.status == reason and not state.fields()["verified"]
    for slot in ("A", "unknown"):
        with pytest.raises(ValueError, match="mismatch"):
            begin(replace(base, capture=replace(base.capture, reading=slot)))
    earlier = replace(base, plans=(base.plans[0], replace(base.plans[1], effective=14)))
    assert apply(earlier, "inspect slot-b check-plan").status == "superseded"
    with pytest.raises(ValueError):
        apply(earlier, "inspect slot-b report")


def test_every_exportable_trace_has_the_same_policy():
    _, cases = validate()
    visited = set()
    for case in cases.values():
        flat = graph(case)

        def walk(node, state, history, case=case, flat=flat):
            visited.add((case.slug, node))
            current = flat["nodes"][node]
            assert {k: v for k, v in current.items() if k != "actions"} == state.fields()
            assert current["actions"].keys() == choices(case, state).keys()
            if state.fields()["verified"]:
                assert state.reported and state.visited
                assert history[-4:] == ("slot-b", "report", "check", "slot-a")
                assert not current["actions"]
            assert len(history) <= 7
            for action, target in current["actions"].items():
                walk(target, advance(case, state, action), (*history, action))

        walk(0, begin(case), ())
        assert all((case.slug, n) in visited for n in range(len(flat["nodes"])))


def post(c, revision, action, scenario="recheck", **extra):
    data = dict(binding=installed()[0], revision=revision, action=action)
    return c.post("/api/inspections/" + scenario, json={**data, **extra})


def test_append_once_and_reopen(tmp_path):
    with client(tmp_path) as c:
        assert len(c.get("/api/inspections").json()) == 8
        for i, action in enumerate(("inspect", "slot-b", "report", "check", "slot-a")):
            r = post(c, i, action)
            assert r.status_code == 200
            assert r.json() == post(c, i, action).json()
            assert r.json()["revision"] == i + 1
            assert r.json()["state"]["verified"] == (i == 4)
        done = r.json()
        assert post(c, 5, "report").status_code == 409
        assert post(c, 0, "withdraw", "revised").json()["state"]["status"] == "withdrawn"
        with c.app.state.store.connection() as conn:
            assert conn.execute("SELECT COUNT(*) FROM inspection_events").fetchone()[0] == 6
            assert conn.execute("SELECT COUNT(*) FROM shelf_reports").fetchone()[0] == 0
    with client(tmp_path) as c:
        assert c.get("/api/inspections").json()[0] == done
        clean = post(c, 5, "restart").json()
        assert clean["actions"] == [] and clean["revision"] == 6 and not clean["state"]["verified"]
        assert post(c, 0, "inspect").status_code == 409
        assert post(c, 6, "inspect").json()["actions"] == ["inspect"]
        assert c.get("/api/inspections").json()[1]["state"]["status"] == "withdrawn"


def test_conflicting_tabs_and_invalid_history(tmp_path):
    with client(tmp_path) as c:
        assert post(c, 0, "inspect").status_code == 200
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda action: post(c, 1, action), ["slot-b", "slot-a"]))
        assert sorted(r.status_code for r in results) == [200, 409]
        winner = next(r for r in results if r.status_code == 200)
        assert c.get("/api/inspections").json()[0] == winner.json()
        with c.app.state.store.connection(write=True) as db:
            db.execute("UPDATE inspection_events SET action='report' WHERE revision=1")
        assert c.get("/api/inspections").status_code == 409


def test_reject_arbitrary_content(tmp_path):
    with client(tmp_path) as c:
        assert post(c, 0, "inspect", "unknown").status_code == 404
        assert post(c, 0, "inspect", binding="0" * 64).status_code == 409
        assert post(c, 0, "inspect", note="private").status_code == 422
        assert post(c, 0, "verified").status_code == 422
        assert post(c, True, "inspect").status_code == 422
        assert post(c, "0", "inspect").status_code == 422
        assert post(c, 0, "check").status_code == 409
        assert post(c, 0, "restart").status_code == 409
        assert post(c, 0, "slot-a").status_code == 409
        assert post(c, 0, "report").status_code == 409
        assert c.get("/api/inspections").json()[0]["actions"] == []
        assert c.get("/api/interactions/front-a.webp").status_code == 200
        assert c.get("/api/interactions/manifest.json").status_code == 404
