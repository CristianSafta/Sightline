"""Public consistency checks for whole recordings and the browser follow-up. No private data."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WHOLE = "0afedbf537f1dfaa87bed1dd52fe23ced29859ebc0c5bf16fa708f2924463301"
BROWSER = "ac9946df7bd63fcade8e938f692b34f7b0c4ddae58df21aa0c66262a1485caf8"
COMMON = ("fixed", "median", "paired", "direct", "even", "earlier", "later", "wide")
LINES = ("edge36", "edge41", "edge46", "edge51", "edge56")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(root, name, pin):
    payload = (root / ("docs/" + name + ".json")).read_bytes()
    require(hashlib.sha256(payload).hexdigest() == pin, "Altered " + name)
    report = json.loads(payload)
    plan = (root / ("docs/" + name + "-protocol.md")).read_bytes()
    require(hashlib.sha256(plan).hexdigest() == report["protocol"], "Altered plan")
    return report


def counts(item):
    require(all(type(q) is int and q >= 0 for q in item.values()), "Expected nonnegative counts")


def arm(name, data):
    c, s = data["cost"], data["score"]
    counts(c)
    counts(s)
    require(
        c["offers"] == c["matches"] + c["failed"]
        and c["matches"] == c["timely"] + c["late"]
        and c["failed"] == c["duplicate"] + c["inactive"],
        "Unbalanced review list",
    )
    require(
        c["matches"] <= 425
        and max(c["clipped"], c["fallback"]) <= c["offers"]
        and c["span_steps"] >= 4 * c["offers"]
        and c["unique_steps"] <= min(c["span_steps"], 115662),
        "Unrealistic time budget",
    )
    n = s["found"]
    require(n <= min(c["matches"], 138) and c["matches"] - n <= 425 - 138, "Wrong eligible population")
    require(
        s["reach"] + s["withdraw"] - s["both"] <= n
        and s["both"] <= min(s["reach"], s["withdraw"])
        and s["prior"] + s["both"] - s["prior_both"] <= n
        and s["prior_both"] <= min(s["prior"], s["both"]),
        "Invalid phase counts",
    )
    require(
        s["five"] <= s["exact"] <= s["prior_both"]
        and s["five"] <= min(38, s["both_inside"], s["both_following"]),
        "Wrong ordered coverage",
    )
    require(
        s["no_pause_both"] <= min(s["both"], 88)
        and s["short_both"] <= min(s["both"], 4)
        and s["both_inside"] <= s["both"] - s["no_pause_both"] <= 50
        and s["both_following"] <= min(s["both"], 101),
        "Wrong subgroup",
    )
    require(
        max(s.values()) <= n and s["any_repair"] <= c["clipped"] and s["different"] <= s["others"],
        "Invalid checks",
    )
    if name in ("paired", "direct"):
        require(
            s["with_reverse"] + s["without_reverse"] == n
            and s["fallback_hit"] <= min(s["prior_both"], s["without_reverse"])
            and s["without_reverse"] <= c["fallback"],
            "Fallback accounting",
        )
    else:
        require(
            not (s["with_reverse"] + s["without_reverse"] + s["fallback_hit"] + c["fallback"]),
            "Unexpected second cue",
        )


def paired(comparisons, arms):
    for title, cell in comparisons.items():
        a, b = title.split("-")
        both, gain, loss, neither = (cell[k] for k in ("together", "gain", "loss", "neither"))
        require(
            all(type(x) is int and x >= 0 for x in (both, gain, loss, neither))
            and both + gain + loss + neither == 138,
            "Incomplete pair table",
        )
        require(
            arms[a]["score"]["prior_both"] == both + gain
            and arms[b]["score"]["prior_both"] == both + loss,
            "Reversed comparison",
        )
        interval = cell["interval"]
        require(
            cell["delta_pp"] == round((gain - loss) * 100 / 138, 4)
            and -100 <= interval["low"] <= interval["high"] <= 100
            and interval["missing"] == 0,
            "Changed contrast",
        )


def continuous(report):
    a = report["arms"]
    n = report["counts"]
    counts(n)
    require(
        [
            n[k]
            for k in [
                "people",
                "sessions",
                "frames",
                "reaches",
                "events",
                "short",
                "inside",
                "following",
                "both_extra",
            ]
        ]
        == [15, 28, 115662, 425, 138, 4, 50, 101, 38]
        and n["reaches"] == sum(n[k] for k in ["no_shelf", "no_withdrawal", "join", "long", "events"]),
        "Recording total",
    )
    require(
        report["draws"] == 20000
        and report["seed"] == 27122688
        and set(a) == set(COMMON + LINES + ("specialist",)),
        "Wrong branches",
    )
    for name, data in a.items():
        arm(name, data)
    for name in COMMON:
        require(
            all(
                a[name]["cost"][k] == a["fixed"]["cost"][k]
                for k in ("offers", "inactive", "duplicate", "matches", "timely", "late")
            )
            and a[name]["score"]["found"] == a["fixed"]["score"]["found"],
            "Changed forward cue",
        )
    top = report["ceiling"]
    require(
        all(
            a[name]["score"][key] <= limit
            for key, limit in top.items()
            for name in ("paired", "fixed", "direct")
        ),
        "Exceeds oracle",
    )
    require(report["no_warnings"]["recordings"] + report["reference"]["flagged"] == 28, "Warnings")
    require(len(report["comparisons"]) == 13, "Roll-up contrasts")
    paired(report["comparisons"], a)


def short(report, whole):
    a = report["arms"]
    n = report["counts"]
    k = report["clock"]
    counts(n)
    counts(k)
    require(
        n["reaches"] == 425 and n["events"] == 138 and 0 <= n["intact"] <= 138, "Wrong short population"
    )
    require(
        report["draws"] == 20000 and report["seed"] == 27122689 and set(a) == {"full", "cuts", "chrome"},
        "Browser branches",
    )
    require(
        k["clips"] == 245
        and k["unreadable"] <= 245
        and k["reopened"] % 5 == 0
        and k["reopened"] <= 28 * 5,
        "Browser clock",
    )
    require(max(k["fully_equal"], k["clock_equal"]) <= 245 - k["unreadable"], "Timeline agreement")
    for name, data in a.items():
        arm(name, data)
        counts(data["intact"])
        require(
            data["intact"]["found"] <= n["intact"]
            and set(data["score"]) == set(data["intact"])
            and all(
                data["score"][field] - value in range(139 - n["intact"])
                for field, value in data["intact"].items()
            ),
            "Intact subset",
        )
        if name == "full":
            require(
                all(data[m] == whole["arms"]["edge46"][m] for m in ("cost", "score")),
                "Changed continuous score",
            )
            continue
        take = report["clips"][name]
        counts(take)
        require(
            take["empty"] + take["nonempty"] == 245
            and take["multiple"] <= take["nonempty"]
            and take["multiple"] + take["nonempty"] <= take["offers"] == data["cost"]["offers"]
            and k["agreed"] <= take["offers"]
            and 5 * (245 - k["unreadable"]) <= take["pictures"] <= 245 * 241,
            "Clip budget",
        )
    require(set(report["comparison"]) == {"cuts-full", "chrome-cuts", "chrome-full"}, "Browser pairs")
    paired(report["comparison"], a)


def verify(root=ROOT):
    whole = read(root, "shelf-events", WHOLE)
    clips = read(root, "edge-browser", BROWSER)
    continuous(whole)
    short(clips, whole)
    return {
        label: {"offers": a["cost"]["offers"], "prior_both": a["score"]["prior_both"]}
        for label, a in clips["arms"].items()
    }


if __name__ == "__main__":
    print(json.dumps(verify()))
