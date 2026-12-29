"""Verify the public delayed-check counts and denominators without the private data or NumPy."""

import json
from statistics import mean

from scripts.gaze_refresh import pool
from scripts.mogaze_check import PROTOCOL as ORIGINAL
from scripts.mogaze_check import ROOT, SOURCE, TABLES, counts, read, require

PROTOCOL = "c5ab49e0a30f9ad2de3c8d6c97e35baab7028da7d9e8dcb62bed6c25f30563d4"
RESULT = "7cf0e934f507d1a4134ff3e4295634f3c928ab1adc80e27aff52968b3584d7d8"
FIXTURES = ("table", "laiva_shelf", "vesken_shelf")
LOCATIONS = ("moving", "unstable", "unclear", "source", "destination", "third")
DELAYS = (15, 30, 60, 120)
RADII = (5, 10, 15)
VARIANTS = {"no_margin": (0, 0.02), "margin_10cm": (0.10, 0.02), "stable_1cm": (0.05, 0.01)}
SIZES = {"p1": 173, "p2": 216, "p3": 192, "p4": 254, "p5": 210, "p6": 261, "p7": 321}


def integers(tree):
    if isinstance(tree, dict):
        return all(map(integers, tree.values()))
    if isinstance(tree, list):
        return all(map(integers, tree))
    return type(tree) is int and tree >= 0


def matrix_total(matrix):
    require(len(matrix) == 3 and all(len(row) == 3 and counts(row) for row in matrix), "Fixture matrix")
    return sum(map(sum, matrix))


def check_spot(spot):
    require(
        set(spot) == {"paired", "original", "other_only", "empty", "other_away"}
        and counts(spot.values())
        and spot["original"] + spot["other_only"] + spot["empty"] == spot["paired"]
        and spot["other_away"] <= spot["other_only"],
        "Spot partition",
    )


def subset(part, full):
    require(
        all(v <= full[k] for k, v in part.items())
        and part["other_only"] - part["other_away"] <= full["other_only"] - full["other_away"],
        "Impossible spot subset",
    )


def check_reading(row, seconds):
    require(integers(row), "Invalid observation count")
    seen, repeat = row["observed"], row["repeat"]
    again = repeat["once"] + repeat["multiple"]
    loc, repeated = row["locations"], row["locations_with_repeat"]
    require(
        row["clipped"] + seen == row["departures"]
        and repeat["none"] + again == seen
        and repeat["after_instruction"] <= min(again, row["new_instruction"])
        and row["new_instruction"] <= seen
        and again <= repeat["first_delay_frames"] <= again * seconds * 120,
        "Follow-up accounting",
    )
    require(
        loc.keys() == repeated.keys() == set(LOCATIONS)
        and sum(loc.values()) == seen
        and sum(repeated.values()) == again
        and all(repeated[k] <= loc[k] for k in LOCATIONS)
        and repeated["moving"] == loc["moving"],
        "Later location accounting",
    )
    spot, isolated = row["spot"], row["isolated"]
    by_type, both = row["same_type"], row["isolated_same_type"]
    for group in (spot, isolated, by_type, both):
        check_spot(group)
    require(
        spot["paired"] + row["blocked"] == loc["source"] + loc["destination"] + loc["third"]
        and spot["other_away"] <= loc["destination"] + loc["third"]
        and spot["other_only"] - spot["other_away"] <= loc["source"],
        "Paired eligibility",
    )
    subset(isolated, spot)
    subset(both, by_type)
    for narrow, full in ((by_type, spot), (both, isolated)):
        # Removing other types can turn an occupied spot into an empty one.
        require(
            all(narrow[k] <= full[k] for k in ("paired", "original", "other_only", "other_away"))
            and narrow["paired"] - narrow["original"] <= full["paired"] - full["original"],
            "Type restriction",
        )


def check_total(row, moves):
    matrix = row["fixture_pairs"]
    resolved = matrix_total(matrix)
    primary = row["primary"]
    check_reading(primary, 60)
    require(
        integers(row)
        and row["moves"] == moves
        and resolved + row["missing"] + row["unstable"] + row["unassigned"] == moves
        and sum(sum(matrix[i]) - matrix[i][i] for i in (1, 2)) == primary["departures"]
        and row["duration_frames"] <= row["frames"],
        "Fixture endpoints",
    )


def check_common(rows, common, settings, is_delay):
    require(set(rows) == set(common) == set(map(str, settings)), "Sensitivity settings")
    pairs = common[str(settings[0])]["spot"]["paired"]
    previous = None
    for setting in settings:
        row, shared = rows[str(setting)], common[str(setting)]
        check_reading(row, setting if is_delay else 60)
        check_spot(shared["spot"])
        subset(shared["spot"], row["spot"])
        require(
            integers(shared)
            and shared["spot"]["paired"] == pairs
            and shared["source"] <= min(pairs, row["locations"]["source"])
            and shared["repeated"] <= min(pairs, row["observed"] - row["repeat"]["none"]),
            "Common checks",
        )
        if previous:
            last, prior = previous
            if is_delay:
                require(
                    row["observed"] <= last["observed"] and shared["repeated"] >= prior["repeated"],
                    "Delay ordering",
                )
            else:
                require(
                    row["spot"]["paired"] <= last["spot"]["paired"]
                    and shared["spot"]["original"] >= prior["spot"]["original"]
                    and shared["spot"]["empty"] <= prior["spot"]["empty"]
                    and shared["source"] == prior["source"]
                    and shared["repeated"] == prior["repeated"],
                    "Radius ordering",
                )
        previous = row, shared
    if not is_delay:
        require(pairs == rows[str(max(settings))]["spot"]["paired"], "Largest sphere")


def check(data):
    people, total = data["participants"], data["total"]
    require(
        data["schema"] == "sightline-delayed-check/1"
        and data["source"] == SOURCE
        and data["tables"] == TABLES
        and data["protocol"] == PROTOCOL
        and data["fixtures"] == list(FIXTURES)
        and people.keys() == SIZES.keys()
        and (total["recordings"], total["frames"], total["instructions"]) == (11, 1296600, 439),
        "Different study",
    )
    for name, row in people.items():
        check_total(row, SIZES[name])
    check_total(total, sum(SIZES.values()))
    require(pool(list(people.values())) == total, "Participant totals")
    d = data["diagnostics"]
    quiet = d["quiet"]
    require(
        integers(d)
        and d["instruction_crossing"] + d["clear_table"] + matrix_total(d["goal_by_destination"])
        == matrix_total(total["fixture_pairs"])
        and sum(d["other_ids"].values()) == total["moves"] * 9
        and quiet["same"] + quiet["changed"] + quiet["unresolved"] == quiet["gaps"] * 10,
        "Diagnostic denominators",
    )
    main = total["primary"]
    delays = {**data["other_delays"], "60": main}
    radii = {**data["other_radii"], "10": main}
    for row in [*delays.values(), *radii.values()]:
        require(row["departures"] == main["departures"], "Departure cohort")
    for row in radii.values():
        for field in (
            "observed",
            "clipped",
            "new_instruction",
            "repeat",
            "locations",
            "locations_with_repeat",
        ):
            require(row[field] == main[field], "Radius changed follow-up")
    check_common(delays, data["common_delays"], DELAYS, True)
    check_common(radii, data["common_radii"], RADII, False)
    require(data["variants"].keys() == VARIANTS.keys(), "Geometry variants")
    for row in data["variants"].values():
        check_reading(row, 60)
        require(row["departures"] <= total["moves"], "Geometry cohort")


def verify(root=ROOT):
    read(root / "docs/mogaze-protocol.md", ORIGINAL)
    read(root / "docs/delayed-check-protocol.md", PROTOCOL)
    data = json.loads(read(root / "docs/delayed-check.json", RESULT))
    check(data)
    total = data["total"]
    main = total["primary"]
    spot = main["spot"]
    people = [p["primary"]["spot"] for p in data["participants"].values()]
    return dict(
        moves=total["moves"],
        departures=main["departures"],
        observed=main["observed"],
        repeated=main["observed"] - main["repeat"]["none"],
        **spot,
        other_pct=round(100 * spot["other_only"] / spot["paired"], 2),
        occupied_other_pct=round(100 * spot["other_only"] / (spot["paired"] - spot["empty"]), 2),
        participant_mean_pct=round(
            mean(100 * s["other_only"] / s["paired"] for s in people if s["paired"]), 2
        ),
    )


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
