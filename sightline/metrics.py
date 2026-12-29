"""Duration accounting and abstention-aware, sample-wise comparisons."""

from collections import Counter

from sightline.contracts import Analysis, Clip


def summarize(clip: Clip, labels: list[str | None], reference: list[str | None]) -> dict:
    """Score only intervals whose reference is a target or an explicit look away.

    Missing labels are unreviewed. 'unknown' is an explicit unobservable interval.
    All duration quantities are integers in milliseconds until presentation.
    """
    durations = {zone: 0 for zone in [*clip.layout.zones, "off", "unknown"]}
    reviewed = scored = answered = correct = away = false_shelf = 0
    on_pred = on_ref = 0
    confusion: dict[str, Counter] = {}
    resolution = dict.fromkeys(("exact", "row", "column", "bay"), 0)
    matched_ms = 0
    scorable_ms = 0
    predicted_ms = dict.fromkeys(durations, 0)
    reference_ms = dict.fromkeys(durations, 0)
    for (t, end), zone, truth in zip(clip.windows(), labels, reference, strict=True):
        elapsed = end - t
        if zone is not None:
            durations[zone] += elapsed
        if truth is None:
            continue
        reviewed += 1
        if truth == "unknown":
            continue
        scored += 1
        chosen = zone or "unknown"
        confusion.setdefault(truth, Counter())[chosen] += 1
        answered += chosen != "unknown"
        correct += truth == chosen
        is_shelf = chosen not in {"off", "unknown"}
        same_bay = is_shelf and truth != "off"
        same_away = chosen == truth == "off"
        resolution["exact"] += truth == chosen
        resolution["row"] += same_away or (same_bay and truth[0] == chosen[0])
        resolution["column"] += same_away or (same_bay and truth[1] == chosen[1])
        resolution["bay"] += same_away or same_bay
        scorable_ms += elapsed
        matched_ms += elapsed * (chosen == truth)
        predicted_ms[chosen] += elapsed
        reference_ms[truth] += elapsed
        away += truth == "off"
        false_shelf += truth == "off" and is_shelf
        on_pred += elapsed * is_shelf
        on_ref += elapsed * (truth != "off")
    return {
        "durations": durations,
        "on_shelf_ms": sum(durations[z] for z in clip.layout.zones),
        "reviewed": reviewed,
        "scored": scored,
        "answered": answered,
        "correct": correct,
        "away": away,
        "false_shelf": false_shelf,
        "accuracy": correct / answered if answered else None,
        "coverage": answered / scored if scored else None,
        "dwell_delta_ms": on_pred - on_ref if scored else None,
        "confusion": confusion,
        "resolution": resolution,
        "scorable_ms": scorable_ms,
        "matched_ms": matched_ms,
        "predicted_ms": predicted_ms,
        "reference_ms": reference_ms,
    }


def report(clip: Clip, result: Analysis, reference: list[str | None]) -> dict:
    result.check(clip)
    return summarize(clip, [obs.zone for obs in result.observations], reference)
