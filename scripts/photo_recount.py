"""Recount the two photographic experiments from public records, using only Python.

Packet codes bind each question to the recorded PNG digest. Checking the pixels
themselves, private sessions or source-dependent baselines requires other evidence.
"""

import json
import random
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHOTO = ("photo", "close", "examples")
DETAIL = ("native", "half", "quarter", "eyes", "lower")
PRIMARY = ("eyes_vs_lower", "quarter_vs_native")
CONTRASTS = (*PRIMARY, "half_vs_native", "eyes_vs_native", "lower_vs_native", "quarter_vs_half")
LABELS = {"AB": "tracks", "BA": "reverse", "AA": "same", "BB": "same"}
DIGESTS = {
    "referent": "cf2768dcbd2d87e23918355ba6cb414bf4f6426b32be0e025f9c7691dcbaf63d",
    "referent-stress": "f99fdd6553f589344f59ddaca503efaa38ddb702acd2fd4642b41aef45795419",
    "referent-sensitivity": "f24c2b884497eb8508038887fe42933aee46495968e580af32614e7c93ae3b6e",
}

# Public Candidates and starting Stimulus_ID in stimuli_1766691418.csv.
# Each complete six-ID block holds two examples, then directed RR, RL, LL, LR.
OBJECTS = {
    "SiteB": {
        2026: ("keys", "remote control"),
        2260: ("tissue", "stuffed bird"),
        2314: ("tulips", "kettle"),
    },
    "SiteH": {
        1468: ("bunny", "wooden hand"),
        1810: ("wooden hand", "kettle"),
        1864: ("wooden hand", "tulips"),
    },
}
VIEWS = ("front", "left", "right")


def require(ok, where):
    if not ok:
        raise ValueError(f"Photographic evidence mismatch in {where}")


def check_balance(layout, assignments):
    require(set(Counter(layout.values()).values()) == {3}, "object balance")
    for site in OBJECTS:
        lines = [
            [obj for (s, view, gap), obj in layout.items() if s == site and x in (view, gap)]
            for x in (*VIEWS, 1, 2, 3)
        ]
        repeats = sum(a == b for line in lines for a, b in combinations(line, 2))
        require(repeats == (3 if assignments else 0), f"row and column balance {site}")
    for group, flags in assignments.items():
        letter, side, head = map(sum, zip(*flags, strict=True))
        if len(flags) == 6:  # Pooled by view or spacing.
            ok = letter == side == 3 and head in (2, 4)
        else:
            # Site rows and columns constrain only the first two margins.
            margins = (letter, side) if isinstance(group, tuple) else (letter, side, head)
            ok = all(abs(2 * n - len(flags)) == 1 for n in margins)
        require(ok, f"assignment balance {group}")


def check_masks(settings, protocol):
    for line in protocol.splitlines():
        if line.startswith("| ") and line[2].isdigit():
            key, *coords = line.strip("| ").split(" | ")
            x, y, u, v, a, b = map(int, coords)
            s = settings[key]
            region = [[332, 156, 360, 180]] if key == "13" else []
            require(s["protected"] == region, f"protected tiles {key}")
            require(
                s["eyes"] == [x, y, u, v] and s["lower"] == [a, b, a + u - x, b + v - y],
                f"masks {key}",
            )


def sample(settings, detail, protocol, used):
    """Decode labels and assignments from the six public ID ranges."""
    names, layout = {}, {}
    assignments = defaultdict(list)
    cells = product(OBJECTS, VIEWS, (1, 2, 3))
    require(len(settings) == 18, "setting count")
    for n, cell in enumerate(cells, 1):
        site, view, gap = cell
        key = f"{n:02}"
        s = settings.get(key, {})
        require(tuple(s.get(k) for k in ("site", "view", "spacing")) == cell, f"cell {key}")
        # The CSV uses the reverse of the registered spacing number.
        offset = 6 * (3 * ("right", "front", "left").index(view) + 3 - gap)
        first_id = min(s["ids"].values())
        starts = [i for i in OBJECTS[site] if first_id - i - offset in (2, 4)]
        require(len(starts) == 1, f"source IDs {key}")
        start = starts[0]
        base = start + offset
        # These four blocks lack at least one of the six eligible annotations.
        require(base not in (1894, 1912, 2038, 2074), f"incomplete setting {key}")
        require(base not in used, f"reused setting {key}")
        used.add(base)
        layout[cell] = start
        require(s["first"] in ("A", "B"), f"assignment {key}")
        right, left = "AB" if s["first"] == "A" else "BA"
        names[key] = {right: OBJECTS[site][start][0], left: OBJECTS[site][start][1]}
        directed = (right + right, right + left, left + left, left + right)
        ids = {code: base + j for j, code in enumerate(directed, 2)}
        if detail:
            require(s["head"] in ("A", "B"), f"head {key}")
            flags = (right == "A", s["head"] == right, s["head"] == "A")
            for group in (site, view, gap, (site, view), (site, gap), start):
                assignments[group].append(flags)
            ids = {k: v for k, v in ids.items() if k[0] == s["head"]}
        else:
            parity = (int(site == "SiteH") + VIEWS.index(view) + gap - 1) % 2
            require(right == "AB"[parity], f"assignment {key}")
            require(s["refs"] == {right: base, left: base + 1}, f"example IDs {key}")
        require(s["ids"] == ids, f"directed labels {key}")
    check_balance(layout, assignments)
    if detail:
        require(sum(s["head"] == "A" for s in settings.values()) == 8, "head balance")
        check_masks(settings, protocol)
    return names


def readings(data, protocol, modes, seed, used):
    require(data["protocol"] == sha256(protocol.encode()).hexdigest(), "protocol hash")
    questions = [line[2:] + "\n" for line in protocol.splitlines() if line.startswith("> ")]
    prompts = dict(zip(modes, questions * (len(modes) if modes == DETAIL else 1), strict=True))
    require(data["prompts"] == prompts and data["model"] == "gpt-6.3-astra", "prompts or reader")
    require(all(tuple(data[k]) == modes for k in ("prompts", "answers", "summary")), "condition order")
    settings = data["sample"]["settings"]
    names = sample(settings, modes == DETAIL, protocol, used)
    cases = {k + t for k, s in settings.items() for t in s["ids"]}
    rows = data["readings"]
    require(
        Counter((r["mode"], r["case"]) for r in rows) == Counter(product(modes, cases)), "case coverage"
    )
    codes = [r["code"] for r in rows]
    shuffled = sorted(set(codes))
    random.Random(seed).shuffle(shuffled)
    require(codes == shuffled, "presentation order")
    result = {m: {} for m in modes}
    for r in rows:
        case, mode = r["case"], r["mode"]
        prompt = prompts[mode].format(**names[case[:2]]).encode("ascii")
        require(sha256(prompt).hexdigest() == r["text"], f"prompt hash {mode} {case}")
        png = bytes.fromhex(r["png"])
        require(
            len(png) == 32 and sha256(prompt + png).hexdigest()[:12] == r["code"],
            f"packet {mode} {case}",
        )
        require(r["audited"] is True and r["raw"] in ("A", "B", "U"), f"first reply {mode} {case}")
        result[mode][case] = r["raw"]
    require(result == data["answers"], "answer table")
    return result


def pairs(replies, head=False):
    """Read A then B with one instruction held fixed. Transpose to vary the head."""
    if head:
        replies = {k[:2] + k[3] + k[2]: v for k, v in replies.items()}
    return {k[:3]: v + replies[k[:3] + "B"] for k, v in replies.items() if k.endswith("A")}


def counts(labels):
    freq = Counter(labels)
    return {label: freq[label] for label in ("tracks", "reverse", "same", "incomplete")}


def summarize(replies, detail):
    hits = {k for k, v in replies.items() if k[-1] == v}
    unclear = sum(v == "U" for v in replies.values())
    aligned = sum(k[2] == k[3] for k in hits)
    total = dict(
        n=len(replies),
        answered=len(replies) - unclear,
        a=sum(v == "A" for v in replies.values()),
        correct=len(hits),
        aligned=aligned,
        opposed=len(hits) - aligned,
        follows_head=sum(k[2] == v for k, v in replies.items()),
    )
    eyes = pairs(replies)
    eye_counts = counts(LABELS.get(v, "incomplete") for v in eyes.values())
    if detail:
        return dict(**total, pairs=len(eyes), unclear=unclear, **eye_counts)
    heads = pairs(replies, head=True)
    complete = sum(n == 4 for n in Counter(k[:2] for k in hits).values())
    return dict(
        **total,
        complete=complete,
        eyes=dict(n=len(eyes), **eye_counts),
        head=dict(n=len(heads), **counts(LABELS.get(v, "incomplete") for v in heads.values())),
    )


def contrast(before, after, detail):
    a, b = ({k for k, v in pairs(r).items() if v == "AB"} for r in (before, after))
    delta = dict.fromkeys((k[:2] for k in before), 0)
    for k in a | b:
        delta[k[:2]] += (k in b) - (k in a)
    change = dict(
        both=len(a & b),
        gained=len(b - a),
        lost=len(a - b),
        neither=len(before) // 2 - len(a | b),
        differences=delta,
    )
    if detail:
        levels = ("hit", "miss", "unclear")

        def classify(k, v):
            return "unclear" if v == "U" else "hit" if k[-1] == v else "miss"

        table = {x: dict.fromkeys(levels, 0) for x in levels}
        for k, v in before.items():
            table[classify(k, v)][classify(k, after[k])] += 1
        change.update(net=sum(delta.values()), pictures=table)
    return change


def recount(saved, settings, answers, detail=False):
    solved = {}
    denominator = len(next(iter(answers.values()))) // 2
    for mode, replies in answers.items():
        summary = summarize(replies, detail)
        eyes = pairs(replies)
        solved[mode] = sum(v == "AB" for v in eyes.values())
        if detail:
            summary["labels"] = {k[:2]: LABELS.get(v, "incomplete") for k, v in eyes.items()}
        for field in ("site", "view", "spacing") if detail else ("view", "spacing"):
            groups = {}
            for k, v in replies.items():
                groups.setdefault(str(settings[k[:2]][field]), {})[k] = v
            key = "views" if field == "view" and not detail else field
            summary[key] = {x: summarize(r, detail) for x, r in groups.items()}
        require(summary == saved["summary"][mode], f"{mode} summary or labels")
    out = dict(pairs=denominator, solved=solved)
    for name in CONTRASTS if detail else ("examples_vs_close",):
        after, before = name.split("_vs_")
        change = contrast(answers[before], answers[after], detail)
        require(change == (saved["comparisons"] if detail else saved)[name], name)
        if not detail or name in PRIMARY:
            out[name] = {k: change[k] for k in ("both", "gained", "lost", "neither")}
    return out


def directions(settings, answers):
    """Express all instructions and replies in image order, A left and B right."""
    sides = {}
    for key, s in settings.items():
        sides[key] = str.maketrans("AB", "BA" if s["first"] == "A" else "AB")
    mapped = {
        m: {k.translate(sides[k[:2]]): v.translate(sides[k[:2]]) for k, v in r.items()}
        for m, r in answers.items()
    }
    lr = str.maketrans("AB", "LR")
    outcomes = {
        m: {
            axis: Counter(v.translate(lr) for v in pairs(r, axis == "head").values())
            for axis in ("eyes", "head")
        }
        for m, r in mapped.items()
    }
    changes = {"L": Counter(), "R": Counter()}
    for k, v in mapped["close"].items():
        changes[k[-1].translate(lr)][(v + mapped["examples"][k]).translate(lr)] += 1
    unclear = Counter(k[-1] for k, v in answers["close"].items() if v == "U")
    return dict(pairs=outcomes, close_to_examples_by_target=changes, close_unclear_by_letter=unclear)


def verify(root=ROOT):
    docs = Path(root) / "docs"
    files = {name: (docs / f"{name}.json").read_bytes().replace(b"\r\n", b"\n") for name in DIGESTS}
    photo = json.loads(files["referent"])
    detail = json.loads(files["referent-stress"])
    extra = json.loads(files["referent-sensitivity"])
    used = set()
    p = readings(photo, (docs / "referent-protocol.md").read_text(encoding="utf-8"), PHOTO, 170693, used)
    d = readings(
        detail, (docs / "referent-stress-protocol.md").read_text(encoding="utf-8"), DETAIL, 314870, used
    )
    rows = photo["readings"] + detail["readings"]
    require(len({r["png"] for r in rows}) == len(rows) == 396, "unique images")
    require(directions(photo["sample"]["settings"], p) == extra["directions"], "image directions")
    trimmed = {m: {k: v for k, v in r.items() if k[:2] != "13"} for m, r in d.items()}
    settings = detail["sample"]["settings"]
    result = dict(
        presentations=len(rows),
        audited=sum(r["audited"] for r in rows),
        photo=recount(photo, photo["sample"]["settings"], p),
        face_detail=recount(detail, settings, d, True),
        without_protected=recount(detail["without_protected"], settings, trimmed, True),
    )
    # Pin opaque fields as well, including the geometry and published-reader aggregates.
    for name, content in files.items():
        require(sha256(content).hexdigest() == DIGESTS[name], f"{name} archive digest")
    return result


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
