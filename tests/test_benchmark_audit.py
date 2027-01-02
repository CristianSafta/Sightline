import json

import pytest

from scripts import benchmark_audit as audit


def test_published_inventory_and_denominators():
    assert audit.build() == json.loads(audit.REPORT.read_bytes())


def test_evidence_hashes_normalize_only_checkout_line_endings(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "GROUPS", {"test": "reading"})
    path = tmp_path / "reading.json"
    path.write_bytes(b'{"count": 42}\n')
    published = audit.inventory(tmp_path)
    path.write_bytes(b'{"count": 42}\r\n')
    assert audit.inventory(tmp_path) == published
    for changed in (b'{"count": 41}\n', b'{"count":42}\n'):
        path.write_bytes(changed)
        assert audit.inventory(tmp_path) != published


def test_grid_cannot_credit_declined_answers():
    data = {
        "images": 10,
        "shared": {"answered": 5, "model": [5, 5, 4, 3]},
        "models": {"model": {"answered": 6, "correct": 5, "total": 10, "false_shelf": 0, "on_total": 7}},
    }
    with pytest.raises(ValueError, match="exclusive hits"):
        audit.grid(data)
