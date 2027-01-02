"""Build reference observations from the two 3D trajectories, independently of any reader."""

import staging as s
from verify import require


def ms(frame):
    return round(1000 * frame / s.FPS)


def event(kind, product, start, end, description):
    return {
        "kind": kind,
        "product": product,
        "start_ms": ms(start),
        "end_ms": ms(end),
        "description": description,
    }


def events(film):
    """Time intervals are half-open. The script stops at the edge of the picture."""
    opening = [
        event("reach", "A", 37, 67, "The shopper reaches for the red can in the upper opening."),
        event("touch", "A", 67, 72, "The hand closes around the red can while it is still seated."),
        event("lift", "A", 72, 91, "The red can comes forward and clears the shelf."),
        event("inspect", "A", 91, 140, "The shopper looks toward the red can while turning it in hand."),
        event("return", "A", 140, 165, "The red can goes back into the upper opening and is released."),
        event("reach", "B", 196, 226, "The shopper reaches for the green can in the lower opening."),
    ]
    if film == "carry":
        return opening + [
            event("touch", "B", 226, 231, "The hand closes around the green can."),
            event("lift", "B", 231, 251, "The green can comes forward and clears the shelf."),
            event("held", "B", 251, 288, "The green can remains in hand as the clip ends."),
        ]
    require(film == "release", "Unknown ending")
    return opening + [
        event("touch", "B", 226, 257, "The hand closes around the green can. It stays on the shelf."),
        event("other", "B", 257, 288, "The hand pulls away empty. Both cans remain in their openings."),
    ]


def evidence(film, rows=None):
    """Check the reference against measured contact and displacement before publication."""
    expected = {
        "A": ((67, 165), (72, 160), (88, 144)),
        "B": ((226, 288), (231, 288), (247, 288)) if film == "carry" else ((226, 257), None, None),
    }
    measured = []
    for slot, intervals in expected.items():
        predicates = {
            "grip": lambda item: max(item["surface_gaps_mm"].values()) < 0.05,
            "off_seat": lambda item: not item["seat_intersections"],
            "clear_of_shelf": lambda item: item["back_m"] > 0.0467,
        }
        for (name, test), interval in zip(predicates.items(), intervals, strict=True):
            if rows is not None:
                found = [i for i, row in enumerate(rows) if test(row["drinks"][slot])]
                require(
                    found == (list(range(*interval)) if interval else []), f"Changed {name} for {slot}."
                )
            if interval:
                measured.append(
                    dict(product=slot, condition=name, start_ms=ms(interval[0]), end_ms=ms(interval[1]))
                )
    return measured


def gaze(rows):
    result = []
    for frame in s.PICKS:
        row = rows[frame]
        pose = row["command"]
        fixed = pose["weight"] == 1 and pose["blink"] == 0
        x, y = row["target_px"]
        result.append(
            dict(
                ms=ms(frame),
                x=round(x / s.SIZE[0], 6) if fixed else None,
                y=round(y / s.SIZE[1], 6) if fixed else None,
                state="target" if fixed else "unclear",
                product=pose["slot"] if fixed else None,
            )
        )
    return result


def metadata(film, digest):
    return dict(
        schema="sightline.encounter.scene.v1",
        synthetic=True,
        filename=s.FILMS[film][0],
        sha256=digest,
        fps=s.FPS,
        width=s.SIZE[0],
        height=s.SIZE[1],
        duration_ms=s.DURATION_MS,
        common_prefix_frames=s.FORK,
        units="Rounded milliseconds. End times are exclusive. Gaze XY is relative to the top left.",
        products=[
            dict(id="A", label="Red Berry can", row="upper"),
            dict(id="B", label="Green Apple can", row="lower"),
        ],
        events=events(film),
    )


def script(film, rows, digest):
    return {**metadata(film, digest), "gaze": gaze(rows), "measured": evidence(film, rows)}
