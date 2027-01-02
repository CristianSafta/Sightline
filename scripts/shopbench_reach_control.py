"""Change only the arm on distinct development attempt frames, using each original head box."""

import json
from collections import Counter

import numpy as np

from scripts.shopbench_openings import RADIUS, distance, prediction, xy
from scripts.shopbench_reach_astra import DATA as NEW
from scripts.shopbench_reach_astra import ROOT as WORK
from tools.scene.shopbench.director import CAST, DATA, SIZE, Visit
from tools.scene.shopbench.opening_controls import project
from tools.scene.shopbench.reach import ReachVisit
from tools.scene.shopbench.rig import Actor, unit
from tools.scene.shopbench.verify import require


def wrist_angles():
    """Compare the same instant, defined by the revised closest approach."""
    cases = {c["id"]: c for c in json.loads((NEW / "manifest.json").read_bytes())["cases"]}
    rigs = [Actor(k) for k in CAST[:6]]
    result = []
    for item in json.loads((NEW / "attempts.json").read_bytes()):
        case = cases[item["id"]]
        p = int(case["shopper"][1:]) - 1
        require(case["split"] == "dev" and 0 <= p < 6, "Development angles only")
        rig = rigs[p]
        frame = item["peak"]
        row = dict(item)
        for label, cls in (("original", Visit), ("corrected", ReachVisit)):
            visit = cls(p, case["scenario"])
            rig.solve(visit, frame, visit.pose(frame))
            wrist = rig.pos["R Hand"]
            fore = unit(wrist - rig.pos["R Forearm"])
            palm = unit(rig.pos["R Finger2"] - wrist)
            row[label] = round(float(np.degrees(np.arccos(np.clip(fore @ palm, -1, 1)))), 3)
        require(abs(row["corrected"] - item["bend_deg"]) < 0.01, "Mismatched wrist angle")
        result.append(row)
    return result


def controls():
    from sightline.gaze import page, page_intel
    from sightline.gaze.intel import get_gpu_model
    from tools.scene.shopbench.render import Renderer

    boxes = WORK.parent / "phase1/gazelle-dense"
    renderer = Renderer()
    models = {"gazelle": get_gpu_model(), "page": page_intel.compiled(page.directory())}
    manifest = json.loads((NEW / "manifest.json").read_bytes())
    records = []
    seen = set()
    exclusions = Counter()
    actor = None
    for case in sorted(manifest["cases"], key=lambda x: x["shopper"]):
        key = case["id"]
        require(case["split"] == "dev", "Development controls only")
        v = Visit(int(case["shopper"][1:]) - 1, case["scenario"])
        changed = ReachVisit(v.person, v.scenario)
        require(key == v.id == changed.id, "Different scene")
        old = json.loads((DATA / case["truth"]).read_bytes())
        head = json.loads((boxes / (key + ".json")).read_bytes())["gaze"]
        target = [e for e in old["events"] if e["kind"] == "attempt"]
        if not actor or actor.name != v.rig:
            actor = Actor(v.rig)
            head_ids = np.flatnonzero(
                np.isin(
                    actor.mesh["ids"][:, 0], [actor.names.index(k) for k in ("Head", "LEye", "REye")]
                )
            )
        allowed = {"R UpperArm", "R Forearm", "R Hand", *actor.fingers}
        renderer.setup(actor, v)
        for f, ref in enumerate(old["gaze"]):
            t = ref["ms"]
            if ref["state"] != "target" or not any(e["start_ms"] <= t < e["end_ms"] for e in target):
                continue
            require(head[f]["ms"] == t, "Misaligned gaze clock")
            frame_id = (case["pair"] or key, f)
            if frame_id in seen:
                require(f < case["shared_frames"], "Not an identical opening")
                exclusions["duplicate"] += 1
                continue
            seen.add(frame_id)
            box = head[f]["head"]
            if not box:
                exclusions["missing_box"] += 1
                continue
            old_pose = v.pose(f)
            new_pose = changed.pose(f)
            trial = old_pose | {
                k: new_pose[k] for k in ("wrist", "angle", "pole", "params", "extension")
            }
            actor.solve(v, f, old_pose)
            fixed = actor.transforms.copy()
            pts = project(actor.skin(head_ids), renderer.camera.matrix)
            bounds = np.clip(np.concatenate([pts.min(0), pts.max(0)]), 0, 1)
            a = np.ascontiguousarray(renderer.draw(old_pose)[:, :, :3])
            actor.solve(v, f, trial)
            moved = {
                n for i, n in enumerate(actor.names) if not np.array_equal(fixed[i], actor.transforms[i])
            }
            require(moved and moved <= allowed, "Change outside the arm")
            b = np.ascontiguousarray(renderer.draw(trial)[:, :, :3])

            def equal(rect, a=a, b=b):
                x, y, u, w = np.rint(np.array(rect) * (*SIZE, *SIZE)).astype(int)
                return np.array_equal(a[y:w, x:u], b[y:w, x:u])

            outputs = {
                name: [prediction(model, frame, box) for frame in (a, b)]
                for name, model in models.items()
            }
            records.append(
                dict(
                    id=key,
                    frame=f,
                    shopper=case["shopper"],
                    aim=[ref["x"], ref["y"]],
                    head=box,
                    same_crop=equal(box),
                    same_head=equal(bounds),
                    outputs=outputs,
                )
            )
        print(key, len(records), flush=True)
    require(len(records) + sum(exclusions.values()) == 893, "Incomplete control")
    return dict(exclusions=exclusions, records=records)


def summary(data):
    def tally(rows, model):
        metrics = Counter(n=len(rows))
        for row in rows:
            for label, p in zip(("original", "arm_only"), row["outputs"][model], strict=True):
                hit = distance(xy(p), row["aim"]) <= RADIUS
                metrics[label + "_hit"] += int(hit and p["state"] == "target")
                metrics[label + "_raw"] += int(hit)
                metrics[label + "_away"] += int(p["state"] == "away")
        return dict(metrics)

    return dict(
        exclusions=data["exclusions"],
        **{
            name: {k: tally(rows, k) for k in ("page", "gazelle")}
            for name, rows in (
                ("all", data["records"]),
                ("unchanged_head", [r for r in data["records"] if r["same_head"] and r["same_crop"]]),
            )
        },
    )


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "motion-comparison.json").write_text(
        json.dumps(wrist_angles(), indent=2) + "\n", encoding="utf-8"
    )
    result = controls()
    (WORK / "control-readings.json").write_text(json.dumps(result) + "\n", encoding="utf-8")
    totals = summary(result)
    (WORK / "control-summary.json").write_text(json.dumps(totals, indent=2) + "\n", encoding="utf-8")
    print(totals)
