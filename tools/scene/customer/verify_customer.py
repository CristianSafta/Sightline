"""Recheck the sightlines, contacts, arm path and physical support without Blender."""

import math

import motion
import timing
import validation

INTRINSIC = {"L Hand/L Hand", "R Hand/R Hand", "L Finger0/L Hand", "R Finger0/R Hand"}
CONTACTS = {"R Hand", *(f"R Finger{i}2" for i in range(5))}


def need(value, reason):
    if not value:
        raise ValueError(reason)


def study(data):
    need(data["fps"] == timing.FPS and tuple(data["size"]) == motion.SIZE, "Different footage")
    rows = data["frames"]
    keys = {timing.file(n, f) for n, length in timing.SECTIONS.items() for f in range(length)}
    need(set(rows) == keys, "Missing frames")
    risks = {}
    rays = []
    links = []
    gaps = []
    open_gaps = []
    wrist = []
    coverage = []
    labels = []
    stamps = {}
    for name, frames in timing.SECTIONS.items():
        for i in range(frames):
            key = timing.file(name, i)
            row = rows[key]
            cmd = timing.segment(name, i)

            def check(ok, issue, key=key):
                if not ok:
                    risks.setdefault(issue, []).append(key)

            check(row["command"] == cmd, "timestamp")
            check(not row["fixture_intersections"] and not row["contact_between_cans"], "intersection")
            check(set(row["skin"]) <= INTRINSIC, "sleeve")
            check(set(row["drinks"]) == set(row["slot_markers"]) == {"A", "B"}, "missing shelf")
            check(
                all(v["clear_points"] == v["total_points"] == 9 for v in row["slot_markers"].values()),
                "marker",
            )
            arm = row["arm"]
            links.append(row["max_link_length_error_mm"])
            check(links[-1] < 0.003 and arm["wrist_solve_error_mm"] < 0.006, "link")
            check(
                arm["wrist_from_bind_deg"] < 35
                and arm["forearm_twist_deg"] < 90
                and 10 < arm["elbow_flex_deg"] < 115,
                "angles",
            )
            if i:
                prior = rows[timing.file(name, i - 1)]["arm"]
                wrist.append(timing.FPS * math.dist(arm["wrist_m"], prior["wrist_m"]))
            if cmd["weight"] == 1:
                need(set(row["eyes"]) == {"LEye", "REye"}, "Expected two eyes")
                for eye, e in row["eyes"].items():
                    rays.append(e["pupil_error_mm"])
                    check(
                        e["blocker"] is None
                        and all(
                            e[k] is not None and e[k] < 0.15 for k in ("pupil_error_mm", "bone_error_mm")
                        ),
                        "sightline",
                    )
                    if eye == "REye" and name.startswith("look"):
                        check(e["camera_front"] == eye, "eye hidden")
            bounds = [row["hand_box_px"], row["head_box_px"]]
            for slot, r in row["drinks"].items():
                step = cmd["step"] if cmd["slot"] == slot else 0
                p = motion.sample(step, slot + slot)
                check(
                    math.dist(r["position_m"], p["can"]) < 1e-6
                    and abs(r["spin_deg"] - p["spin"]) < 1e-5,
                    "path",
                )
                check(not r["body_intersections"], "hand through can")
                check(r["seat_intersections"] == (["Seat " + slot] if step <= 35 else []), "support")
                check(r["grip"] == (p["openness"] == 0), "grip schedule")
                check(abs(r["bottom_m"] - p["can"][2]) < 1e-5, "height")
                g = r["surface_gaps_mm"]
                check(set(g) == CONTACTS and min(g.values()) >= 0, "contact samples")
                check(r["grip"] == (max(g.values()) < 0.05), "measured grip")
                if r["grip"]:
                    gaps.extend(g.values())
                    grip = [v / 1000 for v in motion.GRIP[:2]] + [-motion.GRIP_Z]
                    check(
                        math.dist(r["hand_to_can_m"], grip) < 0.00001 and r["rotation_error_deg"] < 0.1,
                        "slip",
                    )
                else:
                    open_gaps.append(max(g.values()))
                if step == 56:
                    check(r["back_m"] > validation.CARD_FRONT, "partial pull")
                v = r["projection"]
                bounds.append(v["body_box_px"])
                coverage.append(v["visible_can_samples"] / v["can_samples"])
                labels.append(v["visible_wordmark_band_samples"] / v["wordmark_band_samples"])
                check(coverage[-1] >= 0.30 and labels[-1] >= 0.90, "visibility")
            for x, y, a, b in bounds:
                check(0 < x < a < 1280 and 0 < y < b < 720, "cropped")
            if cmd["weight"] == 0:
                stamps[key] = row["signature"]
    need(not risks, "Geometry problems: " + str({k: (len(v), v[:3]) for k, v in risks.items()}))
    need(all(s == next(iter(stamps.values())) for s in stamps.values()), "Neutral seam drift")
    neutral = rows[timing.file("lookA", 35)]
    for n in ("lookA", "lookB"):
        for i in range(timing.PREFIX):
            r = rows[timing.file(n, i)]
            need(
                r["arm"] == neutral["arm"] and r["hand_box_px"] == neutral["hand_box_px"],
                "Different starting arm",
            )
    need(max(wrist) < 1.9, "Wrist speed")
    return dict(
        frames=len(rows),
        pupil_rays=len(rays),
        max_pupil_error_mm=max(rays),
        max_link_error_mm=max(links),
        max_grip_gap_mm=max(gaps),
        minimum_ungripped_max_gap_mm=min(open_gaps),
        maximum_wrist_speed_m_s=max(wrist),
        minimum_can_fraction=min(coverage),
        minimum_wordmark_band_fraction=min(labels),
        issues=risks,
    )
