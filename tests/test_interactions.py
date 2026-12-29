import json

import pytest
from fastapi.testclient import TestClient

from scripts import can_study, reach_check
from sightline.app import ROOT, create_app
from sightline.interactions import MEDIA, REACH_FILES


def test_public_examples_only(tmp_path):
    with TestClient(create_app(tmp_path, demo=None, ui=None), base_url="http://127.0.0.1") as c:
        assert len(REACH_FILES) == 6
        for name, (path, mime) in MEDIA.items():
            assert path.startswith("demo/") and (ROOT / path).name == name
            response = c.get("/api/interactions/" + name)
            assert response.status_code == 200 and response.headers["content-type"] == mime
            assert response.content == (ROOT / path).read_bytes()
            assert "media-src 'self' blob:" in response.headers["content-security-policy"]
            assert response.headers["cross-origin-resource-policy"] == "same-origin"
        for name in (
            "upper_rest.png",
            "measurements.json",
            "reach.json",
            "upper_rest.webp.bak",
            "video.mp4",
            "folder/file",
            "UPPER_REST.webp",
        ):
            assert c.get("/api/interactions/" + name).status_code == 404
        assert (
            c.get(
                "/api/interactions/" + REACH_FILES[0], headers={"sec-fetch-site": "cross-site"}
            ).status_code
            == 403
        )


def test_reach_inputs():
    result = reach_check.verify()
    assert result["conflict"] == 2
    assert result["joint_hits"] == result["gaze_hits"] == result["hand_hits"] == 6
    assert result["uncertain_contact"] == 4 and result["local_unknown"] == 2
    assert result["shift_px"] == pytest.approx(144.0106, abs=0.0001)


@pytest.mark.parametrize("label", can_study.FLAVOURS)
def test_transfer_reversal_controls(label):
    tasks = can_study.plan(label)
    assert len(tasks) == 26 and can_study.plan(label) == tasks
    assert len(can_study.prompts()) == 5
    for route in ("AA", "BB"):
        lookup = {r["name"][3:]: r for r in tasks if r["route"] == route}
        out = lookup["out"]["source"]
        coming = lookup["in"]["source"]
        assert coming == [out[i] for i in (0, 3, 2, 1, 4)]
        assert lookup["pair_in"]["source"] == lookup["pair_out"]["source"][::-1]
        assert (
            lookup["grip"]["source"]
            == lookup["gap"]["source"]
            == [can_study.route(route, i) for i in (0, 19, 32, 113, 132)]
        )
        assert lookup["grip"]["expected"] == "absent" and lookup["gap"]["expected"] == "unknown"
        assert lookup["pull"]["source"] == lookup["witness"]["source"]


def test_transfer_parser_keeps_abstentions():
    pos = dict(start="A", end="B", flavour="unknown")
    assert can_study.parse("position", json.dumps(pos)) == (pos, True)
    for invalid in (
        "{}",
        "null",
        '{"start":"A","start":"B","end":"B","flavour":"berry"}',
        '{"start":"A","end":"B","flavour":"lilac"}',
    ):
        assert not can_study.parse("position", invalid)[1]
    assert can_study.parse("history", "unknown") == ("unknown", True)
    assert can_study.parse("history", "probably") == ("unknown", False)
