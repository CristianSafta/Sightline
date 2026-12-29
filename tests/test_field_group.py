"""The contact sheet must preserve individual answers and exported counts."""

from copy import deepcopy

import pytest

from scripts import field_study as field


@pytest.fixture
def proof(tmp_path):
    base, output = tmp_path / "panel", tmp_path / "group"
    base.mkdir()
    output.mkdir()
    group = {
        "photos": [
            {"id": "p001", "status": "suggested", "head": [0.1, 0.1, 0.2, 0.2], "zone": "unknown"},
            {"id": "p002", "status": "multiple", "head": None, "zone": None},
        ],
        "posts": {"suggest-head": 2, "predict": 1, "guide": 0},
    }
    original = {"browser": "before", "groups": [group, deepcopy(group)]}
    grouped = {
        "browser": "after",
        "groups": [deepcopy(g) | {"reviewClicks": 3} for g in original["groups"]],
    }
    field.write(base / "local.json", original)
    field.write(output / "local.json", grouped)
    for folder in (base, output):
        for i in range(2):
            field.write(folder / f"local-{i}.json", {"report": i})
    return base, output


def test_group_replay_preserves_counts_and_skips(proof):
    assert field.compare_arm(*proof, "local") == {
        "browser": "after",
        "selected": 4,
        "confirmed": 2,
        "review_clicks": 6,
        "identical_exports": 2,
    }


@pytest.mark.parametrize(
    "key,value", [("status", "invalid"), ("head", [0.12, 0.1, 0.2, 0.2]), ("zone", "B1")]
)
def test_group_replay_rejects_changed_item_even_with_identical_totals(proof, key, value):
    _, output = proof
    path = output / "local.json"
    current = field.read(path)
    current["groups"][1]["photos"][0][key] = value
    field.write(path, current)
    with pytest.raises(ValueError, match="changed"):
        field.compare_arm(*proof, "local")


def test_group_replay_requires_identical_download_bytes(proof):
    _, output = proof
    path = output / "local-1.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="downloaded"):
        field.compare_arm(*proof, "local")


def test_group_output_cannot_be_original_panel(proof, monkeypatch):
    base, _ = proof
    monkeypatch.setattr(field, "OUT", base.parent)
    field.write(base / "prepare.json", {})
    monkeypatch.setattr(
        field, "launch", lambda *args, **kwargs: pytest.fail("Browser should not launch")
    )
    with pytest.raises(ValueError, match="separate"):
        field.browser("local", base, output=base)


def test_group_comparison_uses_disposable_output_and_public_totals(proof, monkeypatch):
    from scripts import field_score

    base, grouped = proof
    monkeypatch.setattr(field, "OUT", base.parent)
    saved = {"study": "trial"}
    field.write(base / "results.json", saved)
    monkeypatch.setattr(field_score, "collect", lambda *args: saved)
    for name in ("local.json", "local-0.json", "local-1.json"):
        (base / name.replace("local", "replay")).write_bytes((base / name).read_bytes())
    outputs = []

    def run(action, original, *, output, ui):
        assert original == base and output.parent == base.parent and output != original
        outputs.append(output)
        for name in ("local.json", "local-0.json", "local-1.json"):
            (output / name.replace("local", action)).write_bytes((grouped / name).read_bytes())
        field.write(
            output / (action + "-proof.json"),
            {"ui": "candidate", "sqlite": {"photo_reports": 0, "shelf_reports": 0}},
        )

    monkeypatch.setattr(field, "browser", run)
    summary = field.compare_group(base, {}, {}, base.parent)
    assert len(outputs) == 2 and all(not output.exists() for output in outputs)
    assert summary["original_files_unchanged"]
    assert not summary["matches_published"]
    assert summary["methods"]["local"] == summary["methods"]["replay"]
    assert "p001" not in str(summary)
