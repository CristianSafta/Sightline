"""Score one view per context. Keep the matched interventions separate."""

from __future__ import annotations

from collections import Counter
from itertools import product

from tools.customer.score import MODEL, interpret
from tools.customer.trial import ROOT, check, dump, load, sha
from tools.glance.packets import (
    ALL,
    CASES,
    EYES,
    HANDS,
    HEADS,
    LATE,
    LATE_FRAME,
    LOCK,
    NAMES,
    VIEWS,
    WORK,
    instructions,
    order_for,
    validate,
)

AXES = {"eyes": (3, EYES), "arm": (2, ("A", "B")), "head": (1, ("up", "down"))}
CATEGORIES = ("tracks", "reverse", "same", "incomplete")
AUDIT = {"model", "prompt", "picture", "command", "clean", "final"}


def pairs(axis, camera=None):
    pos, levels = AXES[axis]
    pools = [VIEWS if camera is None else (camera,), HEADS, HANDS, EYES]
    pools[pos] = ("",)
    for item in product(*pools):
        yield tuple("-".join((*item[:pos], level, *item[pos + 1 :])) for level in levels)


def category(a, b):
    if a not in EYES or b not in EYES:
        return "incomplete"
    if a == b:
        return "same"
    return "tracks" if a == "A" else "reverse"


def paired(answers, axis, camera=None):
    outcomes = Counter(category(answers[a], answers[b]) for a, b in pairs(axis, camera))
    return {"n": outcomes.total(), **{k: outcomes[k] for k in CATEGORIES}}


def group(answers, names):
    counts = Counter(answers[k] for k in names)
    return dict(
        n=len(names),
        correct=sum(answers[k] == k[-1] for k in names),
        answered=counts["A"] + counts["B"],
        upper=counts["A"],
        lower=counts["B"],
        unclear=counts["U"],
        elsewhere=counts["X"],
    )


def scores(answers):
    check(
        set(answers) == set(NAMES) and all(v in {*EYES, "U", "X"} for v in answers.values()),
        "Invalid row answer",
    )
    names = {}
    for v, h, r, k in CASES:
        label = "rest" if r == "N" else "aligned" if r == k else "opposed"
        names.setdefault(label, []).append("-".join((v, h, r, k)))
    by_camera = {}
    for view in VIEWS:
        keys = [k for k in NAMES if k.startswith(view + "-")]
        by_camera[view] = dict(**group(answers, keys), pairs=paired(answers, "eyes", view))
    follows = sum(answers[name] == name.split("-")[2] for name in names["aligned"] + names["opposed"])
    return dict(
        total=group(answers, NAMES),
        camera=by_camera,
        arms={label: group(answers, keys) for label, keys in names.items()},
        follows_arm=follows,
        pairs={axis: paired(answers, axis) for axis in AXES},
    )


def score_all(answers, original):
    result = scores({k: answers[k] for k in NAMES})
    films = []
    for a, b in product(EYES, repeat=2):
        key = a + "-reach" + b
        first, hand, item = next(row["split"] for row in original["episodes"] if row["id"] == key)
        late = answers["film-" + b]
        films.append(dict(id=key, first=first, late=late, hand=hand, item=item))
    result["films"] = films
    return result


def audit_private(work=WORK):
    frames = load(work / "frames.json")
    order, ids = order_for(frames, instructions())
    check(order == load(work / "order.json"), "Different presentation order")
    rows = load(work / "receipts.json")
    check(len(rows) == len({row["session"] for row in rows}) == len(ALL), "Context reuse")
    return frames, public_rows(work, order, ids, rows, frames)


def public_rows(work, order, ids, rows, frames):
    names = {v: k for k, v in ids.items()}
    readings = []
    for code, r in zip(order, rows, strict=True):
        check(r["id"] == code and set(r["audit"]) == AUDIT, "Wrong task")
        folder = work / "images" / code
        check((folder / "read.txt").read_bytes() == instructions().encode("ascii"), "Changed prompt")
        check(sha((folder / "1.png").read_bytes()) == frames[names[code]]["png"], "Changed input")
        audited = r["model"] == MODEL and all(v is True for v in r["audit"].values())
        readings.append(dict(id=names[code], code=code, audited=audited, raw=r["reply"]))
    return readings


def results(frames, readings, root=ROOT, full=True):
    order, ids = validate(frames, root, full)
    answers = {}
    for code, row in zip(order, readings, strict=True):
        k = row["id"]
        check(ids[k] == row["code"] == code, "Mismatched response")
        check(type(row["audited"]) is bool and isinstance(row["raw"], str), "Malformed log")
        answers[k] = interpret(1, row["raw"], row["audited"])
    check(set(answers) == set(ALL), "Missing reply")
    original = load(root / "docs/customer.json")
    audit = load(root / "tools/scene/glance/audit.json")
    setup = {
        name: dict(
            head=row["head_box"],
            eyes=[e["pupil_px"] for eye, e in row["eyes"].items() if e["camera_front"] == eye],
            hand=row["hand_box"],
            point=row["target_px"],
            cans={k: d["box"] for k, d in row["drinks"].items()},
        )
        for name, row in audit["rows"].items()
    }
    changes = {
        k: dict(box=p["eye_box_px"], changed=p["changed_ge12_px"], eye=p["eye_changed_ge12_px"])
        for k, p in audit["pairs"].items()
    }
    check(set(changes) == {k[:-2] for k in NAMES}, "Missing eye pair")
    return dict(
        schema="sightline-glance/1",
        protocol=LOCK,
        model=MODEL,
        prompt=instructions(root),
        frames=frames,
        readings=readings,
        answers=answers,
        summary=score_all(answers, original),
        late=dict(frame=LATE_FRAME, grip=67, fps=24, inputs=LATE),
        geometry=setup,
        changes=changes,
    )


def publish():
    result = results(*audit_private())
    path = ROOT / "docs/glance.json"
    dump(path, result)
    print(sha(path.read_bytes()))
    print("Invalid presentations", sum(not r["audited"] for r in result["readings"]))
    print(result["summary"])
    return result


if __name__ == "__main__":
    publish()
