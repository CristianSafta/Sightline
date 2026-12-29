# Could Astra fill the gaps in local estimates?

**Astra recovered 13 of 17 unanswered photos. All 14 mistakes the local model had already made stayed in the result.** This is an exploratory replay of the [78-photo camera check](camera-results.md). We added the question after seeing those results.

Keep each Gaze-LLE answer, including a clear look outside the bay. If it withheld, use the first archived Astra reading of the same photo. Four pictures had multiple head candidates and never reached either method. The rule would consult Astra on **17 of 74** eligible photos. In the actual study, Astra read all 74 separately in Codex. This replay made no new model calls and measured neither latency nor cost.

| Strategy on all 78 | Correct | Wrong | Withheld | Skipped | False shelf / outside targets |
| --- | ---: | ---: | ---: | ---: | ---: |
| Gaze-LLE | 43 | 14 | 17 | 4 | 7/38 |
| Gaze-LLE then Astra on unknowns | 56 | 14 | 4 | 4 | 7/38 |
| Astra on every eligible photo | 53 | 6 | 15 | 4 | 3/38 |

Astra recovered three upper targets, four lower and six outside. It withheld on the other four. The combined result has **17 lower assignments for 17 lower targets**, yet only 12 correspond. Four of the other five came from outside the bay and one from the upper row. The matching totals conceal five missed lower targets.

| View with fallback | Consulted | Recovered | New errors | Still held | Correct / selected | Lower matches / assigned | False shelf / outside |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Camera 0 | 7 | 3 | 0 | 4 | 26/40 | 3/6 | 6/20 |
| Camera 1 | 10 | 10 | 0 | 0 | 30/38 | 9/11 | 1/18 |

Filling gaps cannot remove an accepted error. A pilot should check some accepted assignments against known targets too, especially if a false shelf call matters more than an unanswered picture.

## How much confidence does this deserve?

Very little for a new store. The 17 cases came from two fixed views of one staged scene, with repeated participants. In the [earlier six-cell study](findings.md), a similar [secondary check](paired-protocol.md) on 512 photos added 73 correct answers **and 43 mistakes** on 116 local abstentions, including six more false shelf calls. The people, head marks, prompt, grid resolution and reading procedure differed. These studies cannot isolate which change mattered.

## Recalculate it

Run `python scripts/field_policy.py` from the project root with Python 3.12. It needs only the standard library and the two published files. The [script](../scripts/field_policy.py) verifies their frozen digests and checks each camera, target and choice against the [original counts](camera-results.json).

In the [joint counts](camera-joint.json), each instructed target has a table with Gaze-LLE on rows and Astra on columns. Both axes run upper, lower, outside, unknown. Keep the first three row totals as local decisions. Distribute the last row by its Astra columns. The final cell counts pictures where both methods withheld. Add detector skips from the original counts to retain every selected target.

The marginal counts alone cannot establish which pictures received both answers. With the original private logs, add `--panel PATH` to rebuild the joint counts by matching each selected photo and head across the two passes. The public counts contain no picture identifiers, personal records or links between observations.
