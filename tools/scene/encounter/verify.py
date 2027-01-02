"""Check the rig before rendering. All lengths refer to the 3D mesh."""

from math import dist

import staging as s

HAND = {"L Hand/L Hand", "R Hand/R Hand", "L Finger0/L Hand", "R Finger0/R Hand"}
CONTACTS = {"R Hand", *(f"R Finger{i}2" for i in range(5))}
SEATS = {"A": 1.432, "B": 1.242}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def geometry(film, rows):
    require(len(rows) == s.N_FRAMES, "Incomplete geometry")
    risks = {}
    links, grip_gaps, pupil_errors, speeds = [], [], [], []
    for i, row in enumerate(rows):

        def check(ok, label, i=i):
            if not ok:
                risks.setdefault(label, []).append(i)

        cmd = row["command"]
        slot = cmd["slot"]
        arm = row["arm"]
        section, step = s.command(film, i)
        check(slot == section[-1] and cmd["step"] == (0 if section == "lookA" else step), "Wrong phase")
        check(abs(cmd["blink"] - s.blink(i)) < 1e-6, "Blink timing")
        if 92 <= i <= 139 or film == "carry" and i >= 252:
            path = s.INSPECT if slot == "A" else s.CARRY
            x, y, z, beta, _, _ = s.move(path, i)
            active = row["drinks"][slot]
            check(dist(active["position_m"], (x, y, z)) < 1e-6, "Changed carry position")
            check(abs(active["spin_deg"] - (40 - beta)) < 1e-6, "Changed wrist turn")
        check(not row["fixture_intersections"], "Body touches the case")
        check(not row["contact_between_cans"], "Can collision")
        check(set(row["skin"]) <= HAND, "Sleeve intersection")
        links.append(row["max_link_length_error_mm"])
        check(links[-1] < 0.003 and arm["wrist_solve_error_mm"] < 0.006, "Joint drift")
        check(arm["wrist_from_bind_deg"] < 35, "Wrist flexion")
        check(arm["forearm_twist_deg"] < 90, "Arm twist")
        check(10 < arm["elbow_flex_deg"] < 115, "Elbow flexion")
        if i:
            speed = s.FPS * dist(arm["wrist_m"], rows[i - 1]["arm"]["wrist_m"])
            speeds.append(speed)
            check(speed < 1.9, "Jump between frames")
        if cmd["weight"] == 1 and cmd["blink"] == 0:
            check(set(row["eyes"]) == {"LEye", "REye"}, "Missing eye")
            for eye in row["eyes"].values():
                valid = all(
                    eye[k] is not None and eye[k] < 0.15 for k in ("pupil_error_mm", "bone_error_mm")
                )
                check(eye["blocker"] is None and valid, "Sightline")
                if valid:
                    pupil_errors.append(eye["pupil_error_mm"])
            if i in s.PICKS:
                check(row["eyes"]["REye"]["camera_front"] == "REye", "Eye covered at sample")
        bounds = [row["hand_box_px"], row["head_box_px"]]
        for name, item in row["drinks"].items():
            check(not item["body_intersections"], "Penetration of a can")
            step = cmd["step"] if slot == name else 0
            check(item["grip"] == (step >= 31), "Wrong grip phase")
            check(item["seat_intersections"] == (["Seat " + name] if step <= 35 else []), "Support")
            if step <= 35:
                check(dist(item["position_m"], (0.4, -0.046, SEATS[name])) < 1e-6, "Seat drift")
            if step == 56:
                check(item["back_m"] > 0.0467, "Can did not clear the front rail")
            gaps = item["surface_gaps_mm"]
            check(set(gaps) == CONTACTS, "Missing contact sample")
            check(item["grip"] == (max(gaps.values()) < 0.05), "Measured grip")
            if item["grip"]:
                grip_gaps.extend(gaps.values())
                check(
                    dist(item["hand_to_can_m"], (-0.048279074, 0.090005546, -0.052)) < 0.00001
                    and item["rotation_error_deg"] < 0.1,
                    "Grip slip",
                )
            view = item["projection"]
            bounds.append(view["body_box_px"])
            check(view["visible_can_samples"] >= 0.30 * view["can_samples"], "Can obscured")
            check(
                view["visible_wordmark_band_samples"] >= 0.90 * view["wordmark_band_samples"],
                "Wordmark obscured",
            )
        for x0, y0, x1, y1 in bounds:
            check(0 < x0 < x1 < s.SIZE[0] and 0 < y0 < y1 < s.SIZE[1], "Crop")

    require(not risks, f"{film} geometry failures {risks}")
    return dict(
        frames=len(rows),
        verified_pupil_rays=len(pupil_errors),
        max_pupil_error_mm=max(pupil_errors),
        max_grip_gap_mm=max(grip_gaps),
        max_link_error_mm=max(links),
        max_wrist_speed_m_s=max(speeds),
    )
