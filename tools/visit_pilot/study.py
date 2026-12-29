"""Generate two-row visit cards, then join independently coded, locked forms."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import secrets
from collections import Counter
from itertools import product
from pathlib import Path

SPLITS = ("practice", "held-out")
REFERENCE_ROLES = ("eye", "side", "view")
ROLES = {
    "eye": {"opening": "ABXIU"},
    "side": {"reach": "ABNU", "state": "RHOGTPNSU"},
    "view": {"end": "VCU"},
    "opening": {"look": "ABXU"},
    "head": {"look": "ABXU"},
    "hand": {"reach": "ABNU", "item": "RHSU"},
    "later": {"look": "ABXU"},
}
ACTIONS = {
    "short": "Reach toward {row}. Stop short, then lower your hand.",
    "grip": "Grip {row} without moving it. Let go.",
    "back": "Take {row} fully out. Put it back in the same place.",
    "keep": "Take {row} fully out. Hold it in view until the end.",
    "covered": "Take {row} fully out. {end} after the screen rises.",
    "still": "Keep your hands down. Leave both items in place.",
    "held": "Keep the spare there. Leave both shelf items alone.",
}
ROW = {"A": "upper", "B": "lower", "-": "free"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def deck(late, rng):
    cards = []
    for action, first, second in product(ACTIONS, "AB", "AB" if late else "-"):
        reaches = "-" if action in {"still", "held"} else "AB"
        for reach in reaches:
            cards.append((first, second, reach, action))
    rng.shuffle(cards)
    # Balance each individual target against the covered outcome, with a random
    # flip per person. The hidden outcome is not a separate fully crossed factor.
    flip = rng.randrange(2)
    for first, second, reach, action in cards:
        parity = (flip + (first, second, reach).count("B")) % 2
        yield (
            first,
            second,
            reach,
            action,
            ("Hold it", "Replace it")[parity] if action == "covered" else "-",
        )


def page(rows, split, rehearsal):
    heading = ("Synthetic rehearsal · " if rehearsal else "") + split
    sheet = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<title>Visit cards · {heading}</title>
<style>
@page {{size:A4;margin:10mm}}*{{box-sizing:border-box}}
body{{font:11pt/1.4 system-ui,sans-serif;color:#142545;margin:0}}
main{{margin:0 auto;width:188mm;display:grid;gap:3mm;grid-template-columns:1fr 1fr}}
main+main{{break-before:page;margin-top:3mm}}
article{{border:1px dashed #789;border-radius:2mm;padding:4mm;height:86mm;break-inside:avoid}}
b{{color:#1549c2}}section{{margin:3mm 0}}small{{font-size:9pt}}code{{white-space:nowrap}}
</style><body>"""
    for i, record in enumerate(rows):
        slot, step, code, first, second, reach, action, end = record
        if i % 6 == 0:
            sheet += "<main>"
        ready = "Hold a spare in front of the shelf." if action == "held" else "Hands down."
        later = "look freely" if second == "-" else "look at the " + ROW[second] + " item"
        instruction = ACTIONS[action].format(row="the " + ROW.get(reach, "") + " item", end=end)
        sheet += f"""<article><small>{heading} · Card {step} · Private</small><br>
        <small>Slot <code>{slot}</code><br>Clip <code>{code}</code></small>
        <section><b>Ready</b> {ready}<br><b>Start</b> Look at the {ROW[first]} item.<br>
        <b>1 s</b> Now {later}.<br><b>1.5 s</b> {instruction}</section>
        <small>End at 6 s. You can stop at any time.</small></article>"""
        if i % 6 == 5:
            sheet += "</main>"
    return sheet + "</body></html>"


def table(path, columns, rows):
    with path.open("x", encoding="utf-8", newline="") as handle:
        out = csv.writer(handle)
        out.writerow(columns)
        out.writerows(rows)


def forms(late):
    return (
        {**ROLES, "eye": {"opening": "ABXIU", "later": "ABXIU"}}
        if late
        else {k: v for k, v in ROLES.items() if k != "later"}
    )


def empty_form(folder, name, ids, fields):
    table(
        folder / (name + ".csv"),
        [name + "_id", *fields],
        ([i, *([""] * len(fields))] for i in sorted(ids)),
    )


def plan(root: Path, practice: int, held_out: int, late=False, *, synthetic=False):
    require(min(practice, held_out) > 0, "Each group needs at least one volunteer slot.")
    root.mkdir(parents=True, exist_ok=False)
    private = root / "private"
    private.mkdir()
    roles = forms(late)
    rng = secrets.SystemRandom()
    assignments = ["practice"] * practice + ["held-out"] * held_out
    rng.shuffle(assignments)
    routes = []
    cards = {s: [] for s in SPLITS}

    def code():
        return "v" + secrets.token_hex(8)

    for split in assignments:
        slot = code()
        for i, cue in enumerate(deck(late, rng), 1):
            clip = code()
            routes.append([split, slot, clip, *(code() for _ in roles)])
            cards[split].append((slot, i, clip, *cue))
    route = private / "routes.csv"
    table(route, ["split", "slot", "capture", *roles], routes)
    meta = dict(
        schema="sightline-visit-plan/1",
        synthetic=synthetic,
        late=late,
        slots=dict(Counter(assignments)),
        routes=hashlib.sha256(route.read_bytes()).hexdigest(),
    )
    (private / "plan.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    for split in SPLITS:
        folder = root / split
        folder.mkdir()
        (private / (split + "-cards.html")).write_text(
            page(cards[split], split, synthetic), encoding="utf-8"
        )
        table(
            private / (split + "-cues.csv"),
            ["slot", "step", "capture", "opening", "later", "row", "action", "end"],
            cards[split],
        )
        rows = roster(root, split)[1]
        table(
            private / (split + "-status.csv"), ["capture", "status"], ([r["capture"], ""] for r in rows)
        )
        for role in REFERENCE_ROLES:
            empty_form(folder, role, (r[role] for r in rows), roles[role])


def read(path, fields):
    with path.open("r", encoding="utf-8-sig", newline="") as data:
        reader = csv.reader(data, strict=True)
        require(next(reader, []) == list(fields), "Unexpected columns in " + path.stem + " form.")
        for i, values in enumerate(reader, 2):
            require(len(values) == len(fields), f"Unexpected column count in {path.stem} row {i}.")
            yield dict(zip(fields, values, strict=True))


def roster(root, split):
    require(split in SPLITS, "Choose practice or held-out.")
    private = root / "private"
    meta = json.loads((private / "plan.json").read_bytes())
    route = private / "routes.csv"
    require(
        isinstance(meta, dict)
        and set(meta) == {"schema", "late", "synthetic", "slots", "routes"}
        and meta["schema"] == "sightline-visit-plan/1"
        and type(meta["late"]) is bool
        and type(meta["synthetic"]) is bool
        and isinstance(meta["slots"], dict)
        and set(meta["slots"]) == set(SPLITS)
        and all(type(n) is int and n > 0 for n in meta["slots"].values()),
        "Invalid private plan.",
    )
    require(hashlib.sha256(route.read_bytes()).hexdigest() == meta["routes"], "Private routes changed.")
    rows = list(read(route, ["split", "slot", "capture", *forms(meta["late"])]))
    counts = Counter((r["split"], r["slot"]) for r in rows)
    require(
        Counter(s for s, _ in counts) == meta["slots"]
        and len({p for _, p in counts}) == len(counts)
        and set(counts.values()) == {48 if meta["late"] else 24},
        "Missing or overlapping slots.",
    )
    codes = [p for _, p in counts] + [
        v for r in rows for k, v in r.items() if k not in ("split", "slot")
    ]
    require(
        len(set(codes)) == len(codes) and all(re.fullmatch(r"v[0-9a-f]{16}", v) for v in codes),
        "Private codes are invalid or repeated.",
    )
    return meta, [r for r in rows if r["split"] == split]


def completed(folder, role, fields, expected, *, id_column=None):
    ids = set(expected)
    entries = {}
    key = id_column or role + "_id"
    for i, row in enumerate(read(folder / (role + ".csv"), [key, *fields]), 2):
        code = row.pop(key)
        require(code in ids and code not in entries, f"Foreign or duplicate code in {role} row {i}.")
        for k, choices in fields.items():
            require(len(row[k]) == 1 and row[k] in choices, f"Invalid or blank {k} in {role} row {i}.")
        if role == "side":
            require(
                (row["state"] not in "NP" or row["reach"] == "N")
                and (row["state"] not in "RHOGT" or row["reach"] != "N"),
                f"Conflicting side observations in row {i}.",
            )
        entries[code] = row
    hint = (
        "Use Y, M or W for each capture." if "status" in fields else "Use U for unresolved observations."
    )
    require(entries.keys() == ids, f"Missing {role} rows. {hint}")
    return entries


def references(root, split):
    meta, rows = roster(root, split)
    folder = root / split
    roles = forms(meta["late"])
    status = completed(
        root / "private",
        split + "-status",
        {"status": "YMW"},
        (r["capture"] for r in rows),
        id_column="capture",
    )
    refs = {r: completed(folder, r, roles[r], (x[r] for x in rows)) for r in REFERENCE_ROLES}
    withdrawn = {r["slot"] for r in rows if status[r["capture"]]["status"] == "W"}
    counts = Counter()
    active = []
    for row in rows:
        state = status[row["capture"]]["status"]
        require(row["slot"] not in withdrawn or state == "W", "Withdraw the entire volunteer slot.")
        counts[state] += 1
        truth = {k: v for role in REFERENCE_ROLES for k, v in refs[role][row[role]].items()}
        if state == "Y":
            active.append((row, truth))
        else:
            require(set(truth.values()) == {"U"}, "Unavailable or withdrawn rows must contain only U.")
    body = json.dumps([split, meta, status, refs], sort_keys=True).encode()
    return meta, active, counts, hashlib.sha256(body).hexdigest()


def seal(root, split):
    meta, active, _, digest = references(root, split)
    lock = root / "private" / (split + ".lock")
    require(not lock.exists(), "Reference forms already sealed.")
    roles = {k: v for k, v in forms(meta["late"]).items() if k not in REFERENCE_ROLES}
    require(
        not any((root / split / (role + ".csv")).exists() for role in roles),
        "An answer form already exists. Check the pilot folder before releasing any forms.",
    )
    for role, fields in roles.items():
        empty_form(root / split, role, (r[role] for r, _ in active), fields)
    with lock.open("x", encoding="ascii") as data:
        data.write(digest)


def joined(root, split):
    meta, active, counts, digest = references(root, split)
    lock = root / "private" / (split + ".lock")
    require(lock.is_file() and digest == lock.read_text("ascii"), "Missing seal or changed references.")
    answers = {
        name: completed(root / split, name, fields, (r[name] for r, _ in active))
        for name, fields in forms(meta["late"]).items()
        if name not in REFERENCE_ROLES
    }
    visits = [(row["slot"], truth, {k: v[row[k]] for k, v in answers.items()}) for row, truth in active]
    return meta, visits, counts
