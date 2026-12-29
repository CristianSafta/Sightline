"""Checks on public video evidence, selection integrity and detector cutoff diagnostics."""

import json

import pytest

from scripts.clip_study import ROOT, binding, parse, verify


def test_return_requires_a_witness_and_a_failed_read_earns_no_credit():
    assert verify() == {"examples": 10, "supported": 10, "frames": 397}
    table = json.loads((ROOT / "docs/clip-results.json").read_bytes())
    answers = {(r["scene"], r["method"]): r for r in table["rows"]}
    assert answers["third", "motion"]["valid"] == ["back3", "back4"]
    assert answers["third", "even"]["valid"] == ["unknown"]
    assert all(answers["gap3", m]["valid"] == ["unknown"] for m in ("even", "motion"))
    assert answers["AA", "motion"]["valid"] == ["back3"]
    assert answers["AB", "even"]["valid"] == ["elsewhere5"]
    for row in table["rows"]:
        check = row["check"]
        assert parse(check, row["reply"]) == row["choice"]
        for text in [
            None,
            row["reply"].replace(check, "bad"),
            row["reply"][:-1] + ',"choice":"unknown"}',
            row["reply"].replace(row["choice"], "guess"),
        ]:
            assert parse(check, text) == "invalid"
        for extra in (
            {"method": "even" if row["method"] == "motion" else "motion"},
            {"pngs": list(reversed(row["pngs"]))},
            {"prompt": "changed" + row["prompt"]},
        ):
            attrs = {k: row[k] for k in ("method", "scene", "pngs", "prompt")}
            with pytest.raises(ValueError):
                binding(**(attrs | extra))


def test_detector_ceiling_at_zero_false_in_absent_recordings():
    report = json.loads((ROOT / "docs/owl-results.json").read_bytes())["held"]
    for mode, expected in [("image", [(23, 2), (20, 0)]), ("text", [(11, 0), (11, 0)])]:
        values = [c["answers"][mode] for c in report["cases"] if c["kind"] != "excluded"]
        # Ties at the highest error must be withheld too.
        for errors, result in zip([{"false"}, {"false", "off"}], expected, strict=True):
            ceiling = max(v["logit"] for v in values if v["center_grade"] in errors)
            kept = [v["center_grade"] for v in values if v["logit"] > ceiling]
            assert "false" not in kept
            assert (kept.count("hit"), kept.count("off")) == result
        assert report["totals"]["diagnostics"][mode]["zero_false_ceiling"] == expected[0][0]
