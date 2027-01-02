"""Score deliberately wrong, missing, ambiguous and complete synthetic readings."""

import hashlib
import json
from collections import Counter

import pytest

from scripts import shopbench_score as scorer
from sightline.encounters.models import Event, Reading, Sample, VideoAudit, sample_times

PRODUCTS = [
    dict(id="berry", aliases=["red", "can"], xy=[0.25, 0.5]),
    dict(id="apple", aliases=["green", "can"], xy=[0.75, 0.5]),
]
TICKS = sample_times(2000)
FRAMES = sample_times(2000, every_frame=True)


def claim(ms, kind="reach", product="green"):
    return Event(kind=kind, ms=ms, product=product, evidence_ms=[ms], detail="Example")


def window(start, end, kind="reach", product="apple"):
    return dict(kind=kind, product=product, start_ms=start, end_ms=end)


def reference(key="one", control=False):
    events = (
        [] if control else [window(250, 750), window(1000, 1250, "lift"), window(1917, 2000, "held")]
    )
    points = [dict(ms=t, state="target", x=0.25, y=0.5) for t in FRAMES]
    points[-1] = dict(ms=TICKS[-1], state="away")
    points[FRAMES.index(TICKS[1])] = dict(ms=TICKS[1], state="ignore")
    return dict(
        id=key,
        events=events,
        gaze=points,
        products=PRODUCTS,
        first_look="berry",
        first_reach=None if control else "apple",
    )


def reading(*, dense=False, confused=False, control=False):
    times = FRAMES if dense else TICKS
    points = [Sample(ms=t, state="target", x=0.75 if confused else 0.25, y=0.5) for t in times]
    if not confused:
        points[-1] = Sample(ms=times[-1], state="away")
    events = [] if control else [claim(250), claim(1000, "lift"), claim(1917, "held")]
    if confused:
        events = [claim(1167, "lift", "red")]
    return Reading(model="simulated", frames=len(times), gaze=points, events=None if dense else events)


@pytest.fixture
def dataset(tmp_path):
    (tmp_path / "truth").mkdir()
    for name in ["base", "candidate", "local"]:
        (tmp_path / name).mkdir()
    cases = []
    for name, shopper in [("one", "a"), ("two", "a"), ("three", "b"), ("holdout", "c")]:
        control = name == "three"
        path = f"truth/{name}.json"
        raw = json.dumps(reference(name, control)).encode()
        (tmp_path / path).write_bytes(raw)
        cases.append(
            dict(
                id=name,
                shopper=shopper,
                scenario="control" if control else "take",
                tags=["all", shopper],
                truth=path,
                truth_sha256=hashlib.sha256(raw).hexdigest(),
                sha256="a" * 64,
                frames=24,
                duration_ms=2000,
                split="test" if name == "holdout" else "dev",
            )
        )
        for variant in ["base", "candidate", "local"]:
            if name == "one" and variant == "base":
                continue
            r = reading(dense=variant == "local", confused=variant == "base", control=control)
            (tmp_path / variant / f"{name}.json").write_text(r.model_dump_json())
    manifest = dict(version=1, fps=12, width=960, height=540, cases=cases)
    (tmp_path / "manifest.json").write_bytes(json.dumps(manifest).encode())
    return tmp_path


def test_product_names_use_only_whole_unambiguous_aliases():
    assert scorer.identify("apple", PRODUCTS) == "apple"
    assert scorer.identify("A BRIGHT-RED drink", PRODUCTS) == "berry"
    for name in ("green/red drink", "can", "credit card", "greenish drink", "unknown", None):
        assert scorer.identify(name, PRODUCTS) is None


def test_repeated_attempts_consume_one_window_only_and_exclude_wrong_products():
    refs = [window(0, 500), window(0, 250), window(500, 750)]
    action = scorer.actions(
        dict(events=refs, products=PRODUCTS),
        [
            claim(0),
            claim(250),
            claim(250),
            claim(500, product="red"),
            claim(583, product=None),
            claim(750),
            claim(250, "other"),
        ],
    )
    assert action.matched == {"reach": 2}
    assert action.missed == [2]
    assert action.extra == [2, 3, 4, 5]
    assert action.unresolved == [4]
    assert not action.exact_path
    late = scorer.actions(reference(), [claim(750), claim(1250, "lift"), claim(1833, "held")])
    assert late.exact_path and late.missed == [0, 1, 2] and late.extra == [0, 1, 2]


def test_first_look_and_first_attempt_must_both_link():
    ref, r = reference(), reading()

    def evaluate():
        return scorer.link(ref, r, (960, 540), 300)

    assert evaluate() == "hit"
    r.events.append(claim(167, "attempt", "red"))
    assert evaluate() == "wrong"
    r.gaze[0].x = 0.75  # Both endpoints wrong, still a crossed pair.
    assert evaluate() == "wrong"
    r.gaze[0].x = 0.5
    assert evaluate() == "unresolved"
    r.events = []
    assert evaluate() == "unresolved"
    r.events = None
    assert evaluate() == "unassessed"
    ref["first_reach"] = None
    assert evaluate() == "ineligible"


def test_shared_clock_coverage_dense_and_partial_runs(dataset, capsys):
    path = dataset / "scores.json"
    scorer.main(
        [
            "--root",
            str(dataset),
            "--output",
            str(path),
            f"base={dataset / 'base'}",
            f"new={dataset / 'candidate'}",
            f"local={dataset / 'local'}",
        ]
    )
    assert json.loads(capsys.readouterr().out)["cases"] == 3
    result = json.loads(path.read_bytes())
    base, new, local = [method["overall"] for method in result["methods"].values()]
    assert base["status"] == {"missing": 1, "provided": 2}
    assert base["gaze"]["coverage"] == 0.66667
    assert base["gaze"]["mean_error_px"] == 480
    assert base["gaze"]["false_maps"] == 2
    assert base["actions"]["false_lift_cases"] == 1
    assert base["actions"]["expected"] == 3 and base["actions"]["expected_all"] == 6
    assert new["actions"]["exact_timed_paths"] == 3
    assert new["actions"]["by_kind"]["held"]["matched"] == 2
    assert new["link"]["hit_rate"] == 1 and new["link"]["eligible"] == 2
    assert local["gaze"] == new["gaze"]
    assert local["gaze"]["eligible"] == 33 and local["gaze"]["away_hits"] == 3
    assert local["dense_gaze"]["eligible"] == 69
    assert local["actions"]["assessed"] == 0 and local["actions"]["recall_all"] is None
    assert local["link"]["hit_rate"] is None
    assert result["methods"]["new"]["tags"]["a"]["cases"] == 2
    assert result["methods"]["new"]["scenarios"]["control"]["actions"]["exact_paths"] == 1
    paired = result["paired"]["new"]
    assert paired["gaze"]["cases"] == 2 and paired["gaze"]["eligible"] == 22
    assert paired["gaze"]["delta"] == 1 and paired["gaze"]["ci95"] == [1, 1]
    assert paired["path"]["delta"] == 1 and paired["path"]["shoppers"] == 2
    assert paired["link"]["delta"] == 1 and paired["link"]["ci95"] is None
    assert result["paired"]["local"]["path"]["delta"] is None


def test_reference_ticks_control_native_shifts_and_abstentions():
    ref = {g["ms"]: g for g in reference()["gaze"]}
    r = reading()
    r.gaze[1] = Sample(ms=TICKS[1], state="away")  # Ignored transition.
    r.gaze[2] = Sample(ms=TICKS[2], state="away")
    r.gaze[3] = Sample(ms=TICKS[3], state="unclear")
    r.video = VideoAudit(reads=1, full_ms=FRAMES, gaze_ms=[83, *TICKS[1:]], remote_deleted=True)
    counts = scorer.gaze(ref, r, TICKS, (960, 540), 30)
    assert counts["ignored"] == counts["shifted"] == counts["unclear"] == counts["false_away"] == 1
    assert counts["hits"] == 9 and counts["answered"] == 10


def test_immutable_run_receipts_and_reference_hash(dataset):
    path = dataset / "candidate"
    variants = {"saved": path}

    def check():
        return scorer.score(variants, root=dataset, case_ids=["holdout"], split="test")

    key = "holdout"
    prediction = path / f"{key}.json"
    stamp = path / "_run.json"
    stamp.write_text(json.dumps(dict(manifest_sha256="bad")))
    with pytest.raises(ValueError, match="different manifest"):
        check()
    digest = hashlib.sha256((dataset / "manifest.json").read_bytes()).hexdigest()
    stamp.write_text(json.dumps(dict(manifest_sha256=digest)))
    with pytest.raises(ValueError, match="receipt"):
        check()
    receipt = dict(
        id=key,
        state="complete",
        sha256="a" * 64,
        prediction_sha256=hashlib.sha256(prediction.read_bytes()).hexdigest(),
    )
    (path / "_status").mkdir()
    (path / "_status" / prediction.name).write_text(json.dumps(receipt))
    assert check()["methods"]["saved"]["overall"]["status"] == {"complete": 1}
    prediction.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed prediction"):
        check()
    (dataset / "truth" / prediction.name).write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed truth"):
        check()


def test_invalid_gaze_clock_and_duplicate_names_are_errors(dataset):
    variant = dataset / "candidate"
    r = reading()
    r.gaze[1].ms += 1
    (variant / "one.json").write_text(r.model_dump_json())
    with pytest.raises(ValueError, match="timing"):
        scorer.score({"changed": variant}, root=dataset)
    with pytest.raises(SystemExit):
        scorer.main([f"run={variant}", f"run={variant}"])


def test_matched_endings_require_both_correct_even_when_one_has_no_lift():
    def row(key, control, claims):
        info = dict(id=key, shopper="a", scenario="test", pair="p", tags=[])
        decision = scorer.actions(reference(key, control=control), claims)
        return scorer.Result(info, "provided", Counter(), None, decision, "ineligible")

    first = row("one", False, reading().events[1:])  # Omit the reach but keep the outcome.
    assert first.actions.outcomes and not first.actions.exact_path
    assert scorer.report([first])["matched_endings"]["single_members"] == 1
    for claims, expected in ((None, None), ([], 1), (reading().events, 0)):
        result = scorer.report([first, row("two", True, claims)])["matched_endings"]
        assert result["pairs"] == 1 and result["hit_rate"] == expected
        assert result["both_assessed"] == int(claims is not None)


def test_frozen_readings_check_manifest_and_video_identity(dataset):
    bundle = dataset / "frozen.json"
    entry = dict(sha256="a" * 64, reading=reading().model_dump(mode="json"))
    digest = hashlib.sha256((dataset / "manifest.json").read_bytes()).hexdigest()

    def check(stamp):
        bundle.write_text(json.dumps(dict(manifest_sha256=stamp, cases={"one": entry})))
        return scorer.score({"example": bundle}, root=dataset)["methods"]["example"]["overall"]

    assert check(digest)["status"] == {"recorded": 1, "missing": 2}
    with pytest.raises(ValueError, match="different manifest"):
        check("bad")
    entry["sha256"] = "b" * 64
    with pytest.raises(ValueError, match="input mismatch"):
        check(digest)


def test_frame_opportunity_is_separate_from_the_model_answer():
    ref, r = reference(), reading()
    assert scorer.sampled_windows(ref, r) is None
    r.events = []
    r.action_frames_ms = [0, 750, 1000, 1083, 1167, 1250, 1333, 1417, 1500, 1583, 1667, 1917]
    assert scorer.sampled_windows(ref, r) == {"lift": 1, "held": 1}
    r.action_frames_ms = None
    r.video = VideoAudit(reads=1, full_ms=FRAMES, gaze_ms=TICKS, remote_deleted=True)
    assert scorer.sampled_windows(ref, r) == {"reach": 1, "lift": 1, "held": 1}
