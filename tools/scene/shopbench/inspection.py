"""ShopBench v1.2 answer key. Derive a turn or a visible approach from the animation alone."""

from math import dist

from .director import ms

RULE = "turn-or-bring-close-v1"
RADIUS_M = 0.0305  # outer package envelope used for the reach clearance check


def close_window(tracks, key, pull, last):
    """Require visible product travel toward the shopper as well as reduced eye distance."""

    def distance(frame):
        x, y, z = frame["units"][key]["xyz"]
        return dist(frame["eye"], (x, y, z + 0.075))

    origin = tracks[pull]
    depth = origin["units"][key]["xyz"][1]
    initial = distance(origin)
    qualified = []
    for i in range(pull + 1, last + 1):
        frame = tracks[i]
        unit = frame["units"][key]
        if (
            frame["grip"] == key
            and unit["pixels"] >= 80
            and unit["xyz"][1] - depth >= 2 * RADIUS_M
            and initial - distance(frame) >= RADIUS_M
        ):
            qualified.append(i)
    if qualified:
        return qualified[0], qualified[-1] + 1
    return None


def events(visit, tracks):
    """One inspection per lift. Keep the original turn interval as part of a combined gesture."""
    result = [e for e in visit.events if e["kind"] != "inspect"]
    for action in visit.actions:
        scripted = {kind: (a, b) for kind, a, b in action.events()}
        if "lift" not in scripted:
            continue
        key = visit.key(action.row)
        # Basket motion changes direction immediately after the outward draw.
        last = action.out if action.kind == "basket" else action.back
        close = close_window(tracks, key, action.pull, last)
        turn = scripted.get("inspect")
        spans = [span for span in (close, turn) if span]
        if spans:
            result.append(
                dict(
                    kind="inspect",
                    product=key,
                    start_ms=ms(min(start for start, _ in spans)),
                    end_ms=ms(max(stop for _, stop in spans)),
                    basis="both" if turn and close else "turn" if turn else "close",
                )
            )
    return sorted(result, key=lambda e: e["start_ms"])
