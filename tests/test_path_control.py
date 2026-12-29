import json

import pytest

from scripts.path_control import ROOT, judge, prepare, score


def test_picture_or_time():
    row = {"adaptive": [0, 36, 72, 319, 396], "support": list(range(316, 345))}
    for ref in (4, 319):
        text = json.dumps({"result": "return", "frame": ref})
        assert judge(text, row, "ordinal")["correct"] == (ref == 4)
        assert not judge(text, row, "masked")["correct"]
        assert not judge(text, row, "timed")["correct"]
        assert (judge(text, row, "timed")["result"] == "invalid") == (ref == 4)
    assert judge('{"result":"unknown","frame":null}', row, "masked")["correct"]
    assert not judge('{"result":"stayed","frame":null}', row, "masked")["correct"]
    assert not judge(None, row, "ordinal")["correct"]


def test_time_only_shortcut_fails():
    order, plan, _, assignment, original = prepare(ROOT)
    replies = dict.fromkeys(order, '{"result":"unknown","frame":null}')
    for name, keys in assignment.items():
        if "masked" not in keys:
            continue
        observed = plan[keys["ordinal"]]
        altered = plan[keys["masked"]]
        assert observed[1] == altered[1] and altered[0] == plan[keys["timed"]][0]
        assert sum(a != b for a, b in zip(observed[0], altered[0], strict=True)) == 1
        frame = next(i for i in original["cases"][name]["adaptive"] if i % 36)
        replies[keys["timed"]] = json.dumps({"result": "return", "frame": frame})
    result = score(ROOT, replies)
    assert result["comparisons"]["timed"]["negative"]["unsupported"] == 6
    assert result["comparisons"]["timed"]["pairs"] == 0
    assert result["comparisons"]["masked"]["positive"]["unique"] == 4
    assert result["comparisons"]["masked"]["negative"]["unique"] == 4
    with pytest.raises(ValueError):
        score(ROOT, {})
