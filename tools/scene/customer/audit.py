"""Replay the geometry and pairing evidence without photos, Blender or a model."""

from __future__ import annotations

import argparse
import json
import math
import re
from hashlib import sha256
from pathlib import Path

if __package__:
    from . import projection, timing
else:
    import projection
    import timing

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PUBLISHED = "381fdc9f90ec30472d55bb0d6237a67bc5614ed83db3f263159e2da71dd09cb0"
SCHEMA = "sightline-matched-visits/1"
SOURCES = {
    "actor.py",
    "design.py",
    "render.py",
    "shelf.py",
    "subtle.py",
    "subtle_rig.py",
    "reach/reach.py",
    *(
        "transfer/" + k + ".py"
        for k in (
            "worker",
            "transfer_io",
            "motion",
            "fixture",
            "geometry",
            "hand",
            "frames",
            "validation",
        )
    ),
    *("customer/" + k + ".py" for k in ("blender", "measure", "rig", "timing", "publish")),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def normalized(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def digest(path):
    return sha256(normalized(path)).hexdigest()


def compact(row, sha, rgb):
    drinks = {}
    for slot, d in row["drinks"].items():
        projection = d["projection"]
        gaps = sorted(d["surface_gaps_mm"].values())
        drinks[slot] = dict(
            pos=d["position_m"],
            spin=d["spin_deg"],
            back=d["back_m"],
            seat=d["seat_intersections"],
            grip=d["grip"],
            gap_mm=gaps,
            box=projection["body_box_px"],
            visible=[projection["visible_can_samples"], projection["can_samples"]],
            band=[projection["visible_wordmark_band_samples"], projection["wordmark_band_samples"]],
            body_intersections=d["body_intersections"],
            marker_points=row["slot_markers"][slot]["clear_points"],
        )
        if d["grip"]:
            drinks[slot].update(offset=d["hand_to_can_m"], rotation_error=d["rotation_error_deg"])
    eyes = {}
    if row["command"]["weight"] == 1:
        keys = (
            "origin_m",
            "ray",
            "bone_ray",
            "pupil_error_mm",
            "bone_error_mm",
            "camera_front",
            "blocker",
        )
        eyes = {k: {key: eye[key] for key in keys} for k, eye in row["eyes"].items()}
    return dict(
        sha256=sha,
        rgb_sha256=rgb,
        wrist=row["arm"]["wrist_m"],
        hand_box=row["hand_box_px"],
        head_box=row["head_box_px"],
        link_mm=row["max_link_length_error_mm"],
        target=row["target_m"],
        eyes=eyes,
        fixture_intersections=row["fixture_intersections"],
        can_intersections=row["contact_between_cans"],
        skin=row["skin"],
        drinks=drinks,
    )


def summarize(data, spec, files, groups, metrics, events, rgb_hashes):
    poses = []
    indices = {}
    for group in groups:
        for key in group:
            indices[key] = len(poses)
        first = group[0]
        poses.append(compact(data["frames"][first], files[first]["sha256"], rgb_hashes[first]))
    sequence = {
        name: [indices[timing.file(name, i)] for i in range(n)] for name, n in timing.SECTIONS.items()
    }
    return dict(
        schema=SCHEMA,
        spec=spec,
        summary=metrics,
        events=events,
        order=sequence,
        poses=poses,
        camera={k: data[k] for k in ("camera_m", "lens_mm", "camera_matrix", "openings")},
    )


def comparison(data):
    rows = data["poses"]
    order = data["order"]

    def need(yes):
        require(yes, "Changed frame composition")

    need(set(order) == set(timing.SECTIONS))
    need(all(len(order[k]) == count for k, count in timing.SECTIONS.items()))
    ids = [i for seq in order.values() for i in seq]
    need(all(type(i) is int for i in ids) and set(ids) == set(range(len(rows))))
    need(all(re.fullmatch("[a-f0-9]{64}", p["sha256"]) for p in rows))
    need(all(re.fullmatch("[a-f0-9]{64}", p["rgb_sha256"]) for p in rows))
    by_name = {k: [rows[i] for i in indices] for k, indices in order.items()}
    paths = timing.controls()
    by_file = {timing.file(name, i): p for name, seq in by_name.items() for i, p in enumerate(seq)}
    hashes = [by_file[k]["rgb_sha256"] for k in sorted(by_file)]
    decoded = data["summary"]["decoded"]
    need(len(set(hashes)) == decoded["unique_rgb"])
    need(
        sha256(b"".join(bytes.fromhex(h) for h in hashes)).hexdigest()
        == decoded["sorted_source_rgb_sha256"]
    )
    tails = {name: [by_file[k] for k in seq] for name, seq in paths.items()}
    films = {}
    seam = by_name["lookA"][-1]
    for slot in timing.SLOTS:
        opening = by_name["look" + slot]
        reach = by_name["reach" + slot]
        need(opening[-1] == seam == reach[0] == reach[-1])
        need(all(v["wrist"] == seam["wrist"] and v["hand_box"] == seam["hand_box"] for v in opening))
        need(reach == tails["reach" + slot])
        for end in timing.SLOTS:
            films[slot + end] = [v["sha256"] for v in opening + tails["reach" + end]]
    for name in tails:
        need(tails[name][0] == seam == tails[name][-1])
    need(len(films) == 4)
    for i in range(timing.PREFIX + timing.TAIL):
        need(sorted(films[k][i] for k in ("AA", "BB")) == sorted(films[k][i] for k in ("AB", "BA")))
    need(films["AA"][12] != films["BB"][12] and films["AA"][100] != films["BB"][100])
    hashes = {
        name: sha256(b"".join(bytes.fromhex(h) for h in run)).hexdigest() for name, run in films.items()
    }
    need(data["summary"]["ordered_png_hashes_sha256"] == hashes)
    return by_name, tails


def intervals(values):
    runs = []
    for i, ok in enumerate(values, timing.PREFIX):
        if ok:
            if not runs or i != runs[-1][1] + 1:
                runs.append([i, i])
            else:
                runs[-1][1] = i
    return runs


def check_events(events, tails):
    require(
        events["front_y_m"] == 0.0467
        and events["opening"] == [0, 23]
        and events["transition"] == [24, 35]
        and events["branch"] == [36, 167],
        "Visit timing",
    )
    cases = {}
    for name, tail in tails.items():
        cases[name] = {}
        for slot in timing.SLOTS:
            samples = [row["drinks"][slot] for row in tail]
            cases[name][slot] = dict(
                closed_grip=intervals(max(q["gap_mm"]) < 0.05 for q in samples),
                off_seat=intervals(not q["seat"] for q in samples),
                fully_clear=intervals(q["back"] > events["front_y_m"] for q in samples),
                extended=intervals(abs(q["pos"][1] - 0.094) < 1e-7 for q in samples),
            )
            full = name == "reach" + slot
            active = full or name == "grip" + slot
            require(
                cases[name][slot]
                == dict(
                    closed_grip=[[67, 136]] if active else [],
                    off_seat=[[72, 131]] if full else [],
                    fully_clear=[[88, 115]] if full else [],
                    extended=[[92, 111]] if full else [],
                ),
                "Unexpected physical event in " + name,
            )
    require(events["cases"] == cases, "Recorded events")


def sidewall(eye, ray, centre, spin):
    """Intersect a forward ray with the 40 flat faces on the printed band.

    Reproduce the can cross section from transfer/fixture.py independently
    of the renderer's triangle intersections. Heights are checked separately.
    """
    step = math.tau / 40
    support = 0.0305 * math.cos(step / 2)
    enter, leave = -math.inf, math.inf
    for i in range(40):
        angle = math.radians(spin) + 0.25 + step * (i + 0.5)
        x, y = math.cos(angle), math.sin(angle)
        speed = x * ray[0] + y * ray[1]
        gap = support + x * (centre[0] - eye[0]) + y * (centre[1] - eye[1])
        if speed < 0:
            enter = max(enter, gap / speed)
        elif speed > 0:
            leave = min(leave, gap / speed)
        else:
            require(gap >= 0, "Parallel miss")
    require(0 < enter <= leave and math.isfinite(enter), "Ray missed can")
    return tuple(a + b * enter for a, b in zip(eye, ray, strict=True))


def check_pose(row, name, i):
    command = timing.segment(name, i)
    for slot in timing.SLOTS:
        can = row["drinks"][slot]
        require(can["seat"] in ([], ["Seat " + slot]), "Unexpected contact")
        require(not can["body_intersections"] and can["marker_points"] == 9, "Hidden or crossed can")
        x, y, z = can["pos"]
        base = 1.432 if slot == "A" else 1.242
        active = slot == command["slot"] and command["step"] > 35
        if active:
            require(not can["seat"] and can["grip"], "Unsupported can")
            require(
                abs(x - 0.4) < 1e-6 and -0.046001 <= y <= 0.094001 and base < z <= base + 0.006501,
                "Can outside travel",
            )
        else:
            require(
                can["seat"] and math.dist((x, y, z), (0.4, -0.046, base)) < 1e-6,
                "Seated can moved",
            )
        require(0.0304 < y - can["back"] < 0.03051, "Rear plane")
        gaps = can["gap_mm"]
        require(len(gaps) == 6 and min(gaps) >= 0 and gaps == sorted(gaps), "Grip sampling")
        require(can["grip"] == (max(gaps) < 0.05), "Measured grip")
        if can["grip"]:
            require(
                math.dist(can["offset"], (-0.048279074, 0.090005546, -0.052)) < 0.00001
                and 0 <= can["rotation_error"] < 0.1,
                "Hand slipped",
            )
    require(not row["fixture_intersections"] and not row["can_intersections"], "Collision")
    allowed = {"L Hand/L Hand", "R Hand/R Hand", "L Finger0/L Hand", "R Finger0/R Hand"}
    require(set(row["skin"]) <= allowed, "Sleeve collision")
    if command["weight"] != 1:
        require(not row["eyes"], "Unscripted eye targets")
        return []
    can = row["drinks"][name[-1]]
    target = row["target"]
    require(abs(target[2] - can["pos"][2] - 0.107) < 1e-6, "Wrong can band")
    require(set(row["eyes"]) == {"REye", "LEye"}, "Missing pupil")
    if name.startswith("look"):
        require(row["eyes"]["REye"]["camera_front"] == "REye", "Hidden near pupil")
    for eye in row["eyes"].values():
        require(eye["blocker"] is None, "Blocked gaze")
        for key, error in (("ray", "pupil_error_mm"), ("bone_ray", "bone_error_mm")):
            hit = sidewall(eye["origin_m"], eye[key], can["pos"], can["spin"])
            gap = 1000 * math.dist(hit, target)
            require(0 <= eye[error] < 0.15 and gap < 0.15, "Gaze missed")
            require(abs(gap - eye[error]) < 0.001, "Sidewall and mesh disagree")
    return [eye["pupil_error_mm"] for eye in row["eyes"].values()]


def separation(left, right):
    vectors = []
    for row in (left, right):
        a, b = row["target"], row["eyes"]["REye"]["origin_m"]
        vectors.append([(x - y) / math.dist(a, b) for x, y in zip(a, b, strict=True)])
    dot = sum(x * y for x, y in zip(*vectors, strict=True))
    return math.degrees(math.acos(min(1.0, max(-1.0, dot))))


def check_metrics(data, segments):
    points = data["poses"]
    metrics = data["summary"]

    def boxes(slot, frame):
        row = segments["reach" + slot][frame - timing.PREFIX]
        return row["hand_box"], row["drinks"][slot]["box"]

    require(metrics["projected_hand_overlap"] == projection.samples(boxes), "Different overlap")
    rows = [p for items in segments.values() for p in items]
    drinks = [d for p in rows for d in p["drinks"].values()]
    gaps = [max(v["gap_mm"]) for v in drinks if v["grip"]]
    speed = max(
        timing.FPS * math.dist(a["wrist"], b["wrist"])
        for seg in segments.values()
        for a, b in zip(seg[:-1], seg[1:], strict=True)
    )
    rays = []
    for name, seq in segments.items():
        for i, row in enumerate(seq):
            rays.extend(check_pose(row, name, i))
    require(
        len(rays) == 544 and min(rays) >= 0 and max(rays) < 0.15 and max(gaps) < 0.05, "Grip or gaze"
    )
    computed = dict(
        frames=len(rows),
        unique_poses=len(points),
        pupil_rays=len(rays),
        max_pupil_error_mm=max(rays),
        max_link_error_mm=max(r["link_mm"] for r in rows),
        max_grip_gap_mm=max(gaps),
        minimum_ungripped_max_gap_mm=min(max(d["gap_mm"]) for d in drinks if not d["grip"]),
        maximum_wrist_speed_m_s=speed,
        minimum_can_fraction=min(r["visible"][0] / r["visible"][1] for r in drinks),
        minimum_wordmark_band_fraction=min(r["band"][0] / r["band"][1] for r in drinks),
    )
    for key, value in computed.items():
        require(math.isclose(metrics[key], value, rel_tol=1e-10, abs_tol=1e-10), "Different " + key)
    require(
        speed < 1.9
        and computed["max_link_error_mm"] < 0.003
        and computed["minimum_can_fraction"] >= 0.30
        and computed["minimum_wordmark_band_fraction"] >= 0.90
        and metrics["initial_wrist_max_distance_m"] == 0.0,
        "Arm or visibility",
    )
    angles = [separation(segments["lookA"][i], segments["lookB"][i]) for i in range(24)]
    require(
        math.dist(metrics["eye_ray_separation_degrees"], [min(angles), max(angles)]) < 1e-8,
        "Opening sightlines",
    )
    for slot in timing.SLOTS:
        approach = [p["drinks"][slot] for p in segments["reach" + slot][:20]]
        gap = min(v["gap_mm"][0] for v in approach)
        require(metrics["hand_gap_mm_through_approach"][slot] == gap and gap > 0.05, "Approach gap")
        require(
            metrics["seated_box_px"][slot] == approach[0]["box"]
            and metrics["extended_box_px"][slot] == segments["reach" + slot][56]["drinks"][slot]["box"],
            "Different can projection",
        )
    require(
        metrics["issues"] == {}
        and metrics["decoded"]["frames"] == len(rows)
        and metrics["decoded"]["decoded"] == len(points),
        "Decode evidence",
    )


def check(data, root=ROOT):
    require(data["schema"] == SCHEMA, "Scene version")
    spec = data["spec"]
    scene = root / "tools/scene"
    require(
        spec["size"] == [1280, 720]
        and spec["fps"] == 24
        and spec["engine"] == "CYCLES"
        and spec["seed"] == 417
        and spec["threads"] == 4
        and spec["samples"] == 6
        and spec["poses"] == len(data["poses"]) == 149,
        "Rendering settings",
    )
    require(set(spec["source"]) == SOURCES, "Renderer dependencies")
    for name, expected in spec["source"].items():
        require(digest(scene / name) == expected, "Changed renderer " + name)
    require(spec["assets"] == json.loads(normalized(scene / "transfer/assets.json")), "Artwork pins")
    by_name, tails = comparison(data)
    check_events(data["events"], tails)
    check_metrics(data, by_name)
    return data["summary"]


def verify(root=ROOT):
    path = Path(root) / "tools/scene/customer/audit.json"
    blob = normalized(path)
    require(sha256(blob).hexdigest() == PUBLISHED, "Changed customer evidence")
    return check(json.loads(blob), Path(root))


def derive(output):
    import run

    rgb = {}
    report = run.inspect(output, rgb_hashes=rgb)
    geometry = run.read(output / "geometry.json")
    proof = run.read(output / "manifest.json")
    data = summarize(
        geometry,
        proof["spec"],
        proof["files"],
        run.source_map(geometry["frames"]),
        report,
        run.read(output / "events.json"),
        rgb,
    )
    check(data)
    return (json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def compare_rgb(output):
    """Compare the pixels for every frame, ignoring Blender's PNG timestamps."""
    import run

    verify()
    expected = run.read(HERE / "audit.json")
    rgb = {}
    run.inspect(output, rgb_hashes=rgb)
    changed = []
    for name, order in expected["order"].items():
        for i, index in enumerate(order):
            key = timing.file(name, i)
            if rgb[key] != expected["poses"][index]["rgb_sha256"]:
                changed.append(key)
    require(not changed, f"Different RGB at {len(changed)} frames, including {changed[:3]}")
    return f"Matched all {len(rgb)} decoded source frames."


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("derive", "compare", "compare-rgb", "verify"), nargs="?", default="verify"
    )
    parser.add_argument("--output", type=Path, default=ROOT / ".local/customer-render")
    options = parser.parse_args()
    if options.command == "verify":
        print(verify())
    elif options.command == "compare-rgb":
        print(compare_rgb(options.output))
    else:
        raw = derive(options.output)
        target = HERE / "audit.json"
        if options.command == "derive" and not target.exists():
            with target.open("xb") as f:
                f.write(raw)
        require(raw == normalized(target), "Published evidence differs from measured output")
        print(sha256(raw).hexdigest())
