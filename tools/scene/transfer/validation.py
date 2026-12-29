"""Check only geometry from the staged rig and generate the paired frame map."""

import math

import motion as m
import numpy as np

MILLISECONDS = 1000 / m.FPS
CARD_FRONT = 0.0467


def intervals(numbers):
    if not numbers:
        return []
    out = [[numbers[0], numbers[0]]]
    for n in numbers[1:]:
        if n > out[-1][1] + 1:
            out.append([n, n])
        else:
            out[-1][1] = n
    return out


def validate(rows):
    if [q["frame"] for q in rows] != list(range(m.LAST + 1)):
        raise ValueError("Incomplete frame order")
    problems = {}

    def flag(reason, frame):
        problems.setdefault(reason, []).append(frame)

    positions = []
    wrist = []
    visibility = []
    contact = []
    rigid = []
    angles = []
    gaze = []
    links = []
    arm = []
    labels = []
    intrinsic = {"L Hand/L Hand", "L Finger0/L Hand", "R Hand/R Hand", "R Finger0/R Hand"}
    for row in rows:
        i = row["frame"]
        p = m.sample(i)
        if row["route"] != "AB" or row["gripped"] != (p["openness"] == 0):
            flag("wrong grip phase", i)
        if abs(row["opening"] - p["openness"]) > 1e-8 or abs(row["can_spin_deg"] - p["spin"]) > 1e-6:
            flag("changed motion", i)
        if set(row["eyes"]) != {"LEye", "REye"} or len(row["hand_gaps_mm"]) != 6:
            raise ValueError(f"Missing eye or grip measurements at frame {i}")
        if row["body_shelf"]:
            flag("shopper on fixture", i)
        if row["body_can_intersections"]:
            flag("hand through can", i)
        for pair, n in row["skin"].items():
            if n and pair not in intrinsic:
                flag(pair, i)
        allowed = []
        if i <= 35:
            allowed = ["Seat A"]
        if i >= 97:
            allowed = ["Seat B"]
        if sorted(row["can_shelf"]) != allowed:
            flag("bad fixture crossing", i)
        if allowed and abs(row["can_bottom_m"] - m.BASE_Z[0 if i <= 35 else 1]) > 0.00001:
            flag("floating at rest", i)
        if not allowed and not row["gripped"]:
            flag("unsupported object", i)
        if 56 <= i <= 76 and row["can_nearest_y_m"] < CARD_FRONT:
            flag("incomplete withdrawal", i)
        if row["gripped"]:
            c = np.r_[m.GRIP[:2], -1000 * m.GRIP_Z]
            err = np.linalg.norm(np.array(row["hand_to_can_m"]) * 1000 - c)
            rigid.append(float(err))
            angles.append(row["can_in_hand_rotation_error_deg"])
            contact.extend(row["hand_gaps_mm"].values())
            if err > 0.01 or row["can_in_hand_rotation_error_deg"] > 0.1:
                flag("slip", i)
            if max(row["hand_gaps_mm"].values()) > 0.05:
                flag("grip gap", i)
        positions.append(row["can_m"])
        wrist.append(row["arm"]["wrist_m"])
        links.append(row["max_link_length_error_mm"])
        if links[-1] > 0.003 or row["arm"]["wrist_solve_error_mm"] > 0.006:
            flag("joint drift", i)
        arm.append(
            [row["arm"][k] for k in ("elbow_flex_deg", "forearm_twist_deg", "wrist_from_bind_deg")]
        )
        if arm[-1][2] > 35 or arm[-1][1] > 90 or not 10 < arm[-1][0] < 115:
            flag("extreme arm pose", i)
        for key, e in row["eyes"].items():
            if e["blocker"] is not None:
                flag("blocked " + key, i)
            else:
                gaze.append(e["pupil_error_mm"])
                if gaze[-1] > 0.15 or e["bone_error_mm"] is None or e["bone_error_mm"] > 0.15:
                    flag("eye alignment " + key, i)
        bbox = row["projection"]["body_box_px"]
        for x0, y0, x1, y1 in (row["head_box_px"], row["hand_box_px"], bbox):
            if x0 <= 0 or y0 <= 0 or x1 >= m.SIZE[0] or y1 >= m.SIZE[1]:
                flag("cropped", i)
        if set(row["slot_markers"]) != {"A", "B"} or not all(
            v["foreground_clear"] for v in row["slot_markers"].values()
        ):
            flag("obscured slot marker", i)
        v = row["projection"]
        visibility.append(v["visible_can_samples"] / v["can_samples"])
        labels.append(v["visible_wordmark_band_samples"] / v["wordmark_band_samples"])
        if visibility[-1] < 0.30 or labels[-1] < 0.9:
            flag("insufficient visible can", i)
        if math.dist(row["can_m"], p["can"]) > 0.00001:
            flag("stale trajectory", i)

    def maxspeed(x):
        return float(np.linalg.norm(np.diff(x, axis=0), axis=1).max() * m.FPS)

    def span(values):
        return [float(min(values)), float(max(values))]

    report = dict(
        frames=len(rows),
        frame_rate=m.FPS,
        last_frame_ms=round(m.LAST * MILLISECONDS),
        gripped_frames=len(rigid),
        pupil_rays=len(gaze),
        max_pupil_surface_error_mm=max(gaze),
        arm_degrees={
            name: span(q)
            for name, q in zip(
                ("elbow_flex", "forearm_twist", "wrist_from_bind"), zip(*arm, strict=True), strict=True
            )
        },
        max_attachment_length_error_mm=max(links),
        max_grip_vector_error_mm=max(rigid),
        max_relative_orientation_error_deg=max(angles),
        gripped_six_surface_samples_gap_mm=span(contact),
        can_visible_sample_fraction=span(visibility),
        wordmark_band_visible_sample_fraction=span(labels),
        minimum_can_y_during_transfer_m=min(row["can_nearest_y_m"] for row in rows[56:77]),
        peak_can_speed_m_s=maxspeed(positions),
        peak_wrist_speed_m_s=maxspeed(wrist),
        issues={k: intervals(sorted(set(t))) for k, t in problems.items()},
    )
    return report


def windows(rows, test):
    ranges = intervals([i for i, r in enumerate(rows) if test(r)])
    return [
        dict(
            first=first,
            last=last,
            start_s=first / m.FPS,
            end_exclusive_s=(last + 1) / m.FPS,
        )
        for first, last in ranges
    ]


def describe(rows, route):
    supported = [(i, row["can_shelf"][0]) for i, row in enumerate(rows) if row["can_shelf"]]
    if not supported or supported[0][1] != "Seat " + route[0] or supported[-1][1] != "Seat " + route[1]:
        raise ValueError(f"Wrong support for {route}")
    events = dict(
        seat_a=windows(rows, lambda r: r["can_shelf"] == ["Seat A"]),
        seat_b=windows(rows, lambda r: r["can_shelf"] == ["Seat B"]),
        fully_open=windows(rows, lambda r: r["opening"] == 1),
        closed_grip=windows(rows, lambda r: r["gripped"]),
        lifted_off_seat=windows(rows, lambda r: not r["can_shelf"]),
        clear_of_card_plane=windows(rows, lambda r: r["can_nearest_y_m"] > CARD_FRONT),
        at_full_pull=windows(rows, lambda r: abs(r["can_m"][1] - m.WITHDRAW) < 1e-8),
    )
    for row in rows:
        if not row["can_shelf"] and (not row["gripped"] or max(row["hand_gaps_mm"].values()) > 0.05):
            raise ValueError(f"Unsupported can for {route}")
    if any(
        not events[k] for k in ("closed_grip", "lifted_off_seat", "clear_of_card_plane", "at_full_pull")
    ):
        raise ValueError(f"Missing event for {route}")
    return events


def reports(data):
    if data["route"] != "AB" or tuple(data["source_size"]) != m.SIZE:
        raise ValueError("Wrong source sequence or image size")
    measured = data["rows"]
    summary = validate(measured)
    if summary["issues"]:
        raise ValueError(f"Geometry failed: {summary['issues']}")
    mapping = m.routes()
    summary["verified_routes"] = list(mapping)
    events = dict(
        fps=m.FPS,
        first=0,
        last=m.LAST,
        card_front_y_m=CARD_FRONT,
        full_pull_y_m=m.WITHDRAW,
        routes={k: describe([measured[i] for i in ids], k) for k, ids in mapping.items()},
    )
    return {"verification.json": summary, "frame_map.json": mapping, "events.json": events}
