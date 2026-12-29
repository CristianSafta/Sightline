from itertools import product

import pytest

from tools.elevation import routing


@pytest.mark.parametrize(
    "base,gate,reader", [(b, g, r) for b, g, r in product("ABU", repeat=3) if g == "U" or g == b]
)
def test_all_route_decisions(base, gate, reader):
    hold = "U"

    def asked(s):
        return s in ("A", "B")

    expect = {
        "intel": (base, False),
        "intel2": (gate, False),
        "astra": (reader, True),
        "fill": (gate if asked(gate) else reader, not asked(gate)),
        "small": (
            gate if asked(gate) else reader if reader == base else hold,
            asked(base) and not asked(gate),
        ),
        "agree": (reader if reader == base else hold, asked(base)),
        "strong": (reader if reader == gate else hold, asked(gate)),
    }
    assert set(expect) == set(routing.RULES)
    for key, answer in expect.items():
        assert routing.choose(key, base=base, strong=gate, reader=reader) == answer


def test_invalid_route():
    for key, base, strong, reader in [
        ("other", "U", "U", "B"),
        ("intel", "U", "A", "A"),
        ("fill", "A", "B", "A"),
        ("small", "A", "A", None),
    ]:
        with pytest.raises(ValueError):
            routing.choose(key, base=base, strong=strong, reader=reader)


def test_request_counts_preserve_cutoff_and_failures():
    rules = routing.verify()
    requests = {
        "intel": (0, 0),
        "intel2": (0, 0),
        "astra": (150, 50),
        "fill": (68, 50),
        "small": (63, 48),
        "agree": (145, 48),
        "strong": (82, 0),
    }
    for key, (changed, same) in requests.items():
        record = rules[key]
        assert record["all"]["requests"] == changed
        assert record["same"]["requests"] == same
        assert record["same"]["direction"] + record["same"]["unclear"] == 50
        assert record["difference"]["direction"]["count"] == record["same"]["direction"]
        for name, n in (("all", 150), ("small", 63), ("failed", 5), ("opposes", 28)):
            r = record[name]
            assert sum(r[k] for k in routing.CHANGE) == r["pairs"] == n
            assert r["right"] == rules["intel2"][name]["right"] + r["gained"] - r["lost"]
        for k in ("right", "wrong"):
            assert record["difference"][k]["count"] == record["all"][k] - rules["intel2"]["all"][k]
    assert rules["fill"]["all"]["lost"] == rules["small"]["all"]["lost"] == 0
    assert rules["agree"]["all"]["right"] <= rules["intel"]["all"]["right"]
    assert rules["strong"]["same"]["direction"] == 0
    assert rules["small"]["failed"]["unclear"] == 5
    assert rules["fill"]["failed"] == rules["astra"]["failed"]
