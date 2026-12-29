"""Measure event intervals from mesh positions in the seven-second clips."""

from timing import PREFIX, SLOTS, TAIL, controls
from validation import CARD_FRONT, intervals


def branches(geometry):
    frames = geometry["frames"]
    result = {}
    for name, paths in controls().items():
        slots = {}
        for slot in SLOTS:
            samples = [frames[key]["drinks"][slot] for key in paths]

            def when(predicate, samples=samples):
                return intervals([PREFIX + i for i, r in enumerate(samples) if predicate(r)])

            slots[slot] = {
                "closed_grip": when(
                    lambda r: (
                        len(r["surface_gaps_mm"]) == 6 and max(r["surface_gaps_mm"].values()) < 0.05
                    )
                ),
                "off_seat": when(lambda r: not r["seat_intersections"]),
                "fully_clear": when(lambda r: r["back_m"] > CARD_FRONT),
                "extended": when(lambda r: abs(r["position_m"][1] - 0.094) < 1e-7),
            }
        result[name] = slots
    return dict(
        opening=[0, 23],
        transition=[24, PREFIX - 1],
        branch=[PREFIX, PREFIX + TAIL - 1],
        frame_basis="zero-based, inclusive, measured from film start",
        front_y_m=CARD_FRONT,
        cases=result,
    )
