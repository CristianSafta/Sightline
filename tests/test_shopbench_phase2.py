"""The pilot is part of a single budget. Never use a live session in these tests."""

import json
from decimal import Decimal

import httpx
import pytest

from scripts import shopbench_phase2 as run
from sightline.encounters.models import Reading, Sample, sample_times


def test_schedule():
    dev = {}
    scenarios = [s for family in run.FAMILIES for s in family] + ["browse", "look_away"]
    scenarios += [f"scenario{i}" for i in range(14)]
    for person in range(6):
        for i, s in enumerate(scenarios):
            dev[f"{person}-{i}"] = {"scenario": s, "shopper": person, "pair": f"{person}-{i // 2}"}
    pilot, native, stills = run.schedule(dev)
    jobs = pilot + native + stills
    assert len(jobs) == len(set(jobs)) == 312
    assert len(pilot) == 6
    lists = [[cid for mode, cid in jobs if mode == name] for name in run.VERSIONS]
    assert lists[1] == lists[0][:24]
    assert lists[0] == lists[2]
    assert {dev[i]["scenario"] for i in lists[0][:74]} == set(scenarios)
    assert len({dev[i]["pair"] for i in lists[0][:48]}) == 24


def test_budget_reserves_next_response_and_counts_pilot_and_partial():
    plan = {"pilot": [[run.ADAPT, "p"]], "native": [[run.DENSE, "d"]], "stills": [[run.STILLS, "s"]]}
    rows = {(run.ADAPT, "p"): {"cost_usd": 0.2}}
    assert run.upcoming(plan, rows, pilot=True) is None
    assert run.upcoming(plan, rows) == (run.DENSE, "d")
    rows[run.ADAPT, "q"] = {"cost_usd": 24.03, "state": "partial"}
    assert run.total(rows) == Decimal("24.23")
    assert run.upcoming(plan, rows) == (run.DENSE, "d")
    rows[run.ADAPT, "q"]["cost_usd"] = 24.03000001
    assert run.upcoming(plan, rows) == (run.STILLS, "s")
    rows[run.ADAPT, "q"]["cost_usd"] = 37.740001
    assert run.upcoming(plan, rows) is None


def test_protocol_and_cost():
    assert len(set(run.protocols().values())) == 3
    assert run.RESERVE[run.DENSE] >= Decimal(922000 * 16 + 10240 * 60) / 1000000
    assert run.RESERVE[run.STILLS] >= Decimal(150000 * 8 + 11264 * 40) / 1000000


@pytest.mark.parametrize("failure", ["", "missing_cost", "wrong_report", "old_prompt", "failed"])
def test_run(monkeypatch, tmp_path, failure):
    mode = run.STILLS
    clip = dict(id="hidden", sha256="source", duration_ms=4000, scenario="secret")
    report = tmp_path / mode
    (report / "_status").mkdir(parents=True)
    past = tmp_path / "phase1/page/_status"
    past.mkdir(parents=True)
    (past / "hidden.json").write_text(json.dumps(dict(sha256="source", normalized_sha256="abc")))
    monkeypatch.setattr(run, "OUT", tmp_path / "phase2")
    monkeypatch.setattr(run, "_read_video", lambda *a: b"movie")
    media = dict(id="a" * 32, digest="abc", duration_ms=4000, width=960, height=540)
    rid = "b" * 32
    observation = Reading(
        model="gpt-6.3-astra",
        version="encounter-stills-v1" if failure == "old_prompt" else run.VERSIONS[mode],
        frames=60,
        requests=3,
        cost_usd=None if failure == "missing_cost" else 0.24,
        gaze=[Sample(ms=t, state="target", basis="inferred", x=0.5, y=0.4) for t in sample_times(4000)],
        events=[],
    )
    jobs = []
    deleted = []

    def server(req):
        assert b"secret" not in req.content and b"hidden" not in req.content
        if req.url.path == "/api/uploads":
            return httpx.Response(201, json=media)
        if req.url.path == "/api/encounters":
            jobs.append(json.loads(req.content))
            return httpx.Response(202, json={"id": rid})
        assert req.url.path == "/api/encounters/" + rid
        if req.method == "DELETE":
            assert (report / "hidden.json").exists()
            deleted.append(rid)
            return httpx.Response(204)
        info = jobs[0] | {"id": rid}
        if failure == "wrong_report":
            info["media_id"] = "d" * 32
        lane = dict(
            status="failed" if failure == "failed" else "done",
            result=observation.model_dump(),
            elapsed_ms=123,
            error="connection",
        )
        return httpx.Response(200, json=info | {"lanes": {"astra": lane}})

    with httpx.Client(base_url="http://localhost", transport=httpx.MockTransport(server)) as client:
        if failure:
            with pytest.raises(ValueError):
                run.run_one(client, 2, mode, clip, tmp_path)
            with pytest.raises(ValueError):
                run.ledger({"hidden": clip}, tmp_path)
            assert not deleted
        else:
            run.run_one(client, 2, mode, clip, tmp_path)
            rows = run.ledger({"hidden": clip}, tmp_path)
            assert run.total(rows) == Decimal("0.24")
            assert deleted == [rid]
            (report / "hidden.json").write_bytes((report / "hidden.json").read_bytes() + b" ")
            with pytest.raises(ValueError, match="mismatch"):
                run.ledger({"hidden": clip}, tmp_path)
        with pytest.raises(ValueError, match="Already attempted"):
            run.run_one(client, 2, mode, clip, tmp_path)
        assert len(jobs) == 1


@pytest.mark.parametrize(
    ("label", "want"),
    [
        ("Pink Pulp drink", "berry"),
        ("pink-red can", "berry"),
        ("pink bottle with berry graphic", "berry"),
        ("Magenta.", "berry"),
        ("green apple", "apple"),
        ("red and green can", None),
        ("pink with orange cap", None),
        ("orange", None),
        ("pinkish bottle", "berry"),
        ("unidentified Pulp", None),
        ("lower can", None),
        ("hundred", None),
        (None, None),
    ],
)
def test_palette_does_not_guess_from_answer_or_slot(label, want):
    from scripts.shopbench_phase2_results import canonical

    assert canonical(label, [{"id": "berry"}, {"id": "apple"}]) == want


def test_alias_keeps_package_errors_and_timing_errors():
    from scripts.shopbench_phase2_results import normalize_labels, sc
    from sightline.encounters.models import Event

    products = [{"id": "berry", "aliases": ["red"], "package": "can"}]
    ref = dict(
        events=[dict(kind="lift", product="berry", start_ms=1000, end_ms=1500)], products=products
    )
    raw = [Event(kind="lift", product="pink bottle", detail="Clear.", ms=1500, evidence_ms=[1000, 1500])]
    tagged, audit = normalize_labels(raw, products)
    assert sc.actions(ref, raw).outcomes is False
    assert sc.actions(ref, tagged).outcomes is True
    assert sc.actions(ref, tagged).matched.total() == 0
    assert audit[0]["package_mismatch"]
    assert raw[0].product == "pink bottle"


def test_strict_grip_requires_explicit_contact_after_attempts():
    from scripts.shopbench_phase2_results import ending, sc
    from sightline.encounters.models import Event

    products = [{"id": "berry", "aliases": ["red"], "package": "can"}]
    steps = ("attempt", "attempt", "reach", "touch")
    ref = dict(
        events=[
            dict(kind=k, product="berry", start_ms=1000 * i, end_ms=1000 * i + 500)
            for i, k in enumerate(steps)
        ],
        products=products,
    )
    claims = [
        Event(kind=k, product="red", detail="Recorded.", ms=1000 * i, evidence_ms=[1000 * i])
        for i, k in enumerate(steps)
    ]

    def check(events):
        return ending("two_misses_grip", ref, events, sc.actions(ref, events))

    assert not check(None)["strict"]
    assert not check(claims[:-1])["confirmed"]
    assert check(claims)["strict"]
    assert not check(claims[1:])["strict"]
    assert not check([claims[-1].model_copy(update={"ms": 250}), *claims])["strict"]


def test_contact_offset_is_diagnostic_only():
    from scripts.shopbench_phase2_results import touch_offsets
    from sightline.encounters.models import Event

    ref = dict(
        events=[
            dict(kind="reach", product="berry", start_ms=1000, end_ms=3083),
            dict(kind="touch", product="berry", start_ms=3000, end_ms=3500),
        ]
    )

    def claim(ms, product="berry"):
        return Event(kind="touch", ms=ms, product=product, detail="Seen.", evidence_ms=[ms])

    assert touch_offsets(ref, [claim(2000), claim(2750)]) == [-250]
    assert touch_offsets(ref, [claim(2900), claim(3417)]) == [417]
    assert touch_offsets(ref, [claim(999), claim(2750, "orange"), claim(3500)]) == [None]


def test_paired_f1_pools_counts_and_keeps_the_shopper_together():
    from collections import Counter

    from scripts.shopbench_phase2_results import paired_f1, sc

    def make(n, hits):
        a = sc.Actions(Counter(lift=n), Counter(lift=n), Counter(lift=hits), False, [], [], [])
        return sc.Result(dict(id=str(n), shopper=str(n)), "complete", Counter(), None, a, "unresolved")

    base = [make(1, 1), make(3, 0)]
    new = [make(1, 0), make(3, 3)]
    assert paired_f1(base, new) == dict(cases=2, shoppers=2, delta=0.5, ci95=[-1.0, 1.0])
    assert paired_f1(base, base)["ci95"] == [0.0, 0.0]
    with pytest.raises(ValueError):
        paired_f1(base, new[::-1])


def test_published_receipts_and_budget():
    from collections import Counter

    from scripts.shopbench_phase2_results import PALETTE

    published = run.ROOT / "docs/shopbench-phase2.json"
    data = json.loads(published.read_bytes())
    payload = (published.parent / "shopbench-phase2-readings.json").read_bytes()
    assert run._sha(payload) == data["recordings_sha256"]
    entries = json.loads(payload)["entries"]
    assert len(entries) == data["readings"] == len({(e["id"], e["mode"]) for e in entries})
    assert len({e["id"] for e in entries}) == data["clips"] == len(data["review"])
    assert data["aliases"] == PALETTE
    assert data["split"] == "dev" and data["manifest_sha256"] == run.SOURCE
    assert data["protocols"] == run.VERSIONS
    assert data["shoppers"] == 6 and data["scenarios"] == 24
    assert len(data["comparisons"]["pairs"]["cases"]) == 48
    assert len(data["comparisons"]["dense"]["cases"]) == 24
    assert len(data["comparisons"]["three"]["cases"]) == 24
    sums = Counter()
    for e in entries:
        mode = e["mode"]
        r = e["reading"]
        assert set(e) == {"mode", "id", "sha256", "elapsed_ms", "state", "reading"}
        assert r["version"] == run.VERSIONS[mode]
        sums[mode] += Decimal(str(r["cost_usd"]))
        assert Decimal(str(r["cost_usd"])) <= run.RESERVE[mode]
        assert r["video"] is None if mode == run.STILLS else r["video"]["remote_deleted"]
        assert all(s["basis"] in ("eyes", "inferred") for s in r["gaze"] if s["state"] == "target")
    assert sum(sums.values()) == Decimal(str(data["cost"])) <= run.CAP
    for mode, r in data["methods"].items():
        a = r["actions"]
        assert sums[mode] == Decimal(str(r["cost"]))
        assert r["basis"]["inferred_hits"] + r["basis"]["eyes_hits"] == r["gaze"]["target_hits"]
        assert a["assessed"] <= r["clips"]
        assert a["by_kind"]["touch"]["matched"] + r["touch"]["early"] == r["touch"]["same_approach"]
        assert r["pairs"]["all"]["strict"] <= r["pairs"]["all"]["outcomes"]
    assert data["deleted"] == len([e for e in entries if e["mode"] != run.STILLS])


def test_offline_replay_matches_published_summary_without_network(monkeypatch):
    from scripts.shopbench_phase2_results import main

    if not (run.DATA / "manifest.json").exists():
        pytest.skip("Install the separate ShopBench dataset to replay all scores")
    monkeypatch.setattr(httpx.Client, "send", lambda *a, **k: pytest.fail("Unexpected network access"))
    monkeypatch.setattr("sys.argv", ["script", "--check"])
    main()


def test_one_frame_sensitivity_respects_clock_and_final_hold():
    from scripts.shopbench_phase2_results import nearby_actions, sc
    from sightline.encounters.models import Event

    def claim(ms, kind):
        return Event(kind=kind, ms=ms, product="berry", detail="Seen.", evidence_ms=[ms])

    ref = dict(
        events=[
            dict(kind="attempt", product="berry", start_ms=1917, end_ms=3417),
            dict(kind="held", product="berry", start_ms=3917, end_ms=4000),
        ],
        products=[{"id": "berry", "aliases": []}],
    )
    claims = [claim(3417, "attempt"), claim(3833, "held")]
    assert sc.actions(ref, claims).matched.total() == 0
    assert nearby_actions(ref, claims).matched == {"attempt": 1}
    # The final in-window frame is 3333. At 3500 it is already two frames late.
    assert nearby_actions(ref, [claim(3500, "attempt")]).matched.total() == 0
    assert nearby_actions(ref, [claim(1833, "attempt")]).matched.total() == 1
