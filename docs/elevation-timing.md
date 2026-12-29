# How sensitive is the measured head direction to one frame?

An exploratory check added after seeing the recorded head geometry and the sensitivity counts, before collecting any gaze replies. It leaves the [main protocol](elevation-protocol.md), sample, stills and denominators unchanged.

For each trial, take every frame marked open by all annotators within ±500 ms of the RGB midpoint. Apply the same timing and geometric checks. For each pair, compare every permitted H5 frame with every permitted H2 frame. Count the signs of the minimum and maximum downward pitch difference. Cases whose difference stays positive at both extrema are always aligned, those negative at both are always opposed. Leave all remaining cases in a separate variable group. Also check that the reference order stays positive for every pairing.

The geometry suggests 90 always aligned, 15 always opposed and 45 variable. Report the main visible, lower cover, eye cover, head and local gaze results within these groups as an additional timing check. Unstable classification of the head direction does not on its own imply unstable model replies. We present only one selected pair per condition.
