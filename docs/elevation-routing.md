# Which pairs would we send to Astra?

**Asking for help on the 68 unclear comparisons recovered 62 correct answers. The one incorrect answer the local rule had already accepted stayed wrong.** Sending all 150 comparisons instead gave the same number correct, on a slightly different set, with no opposite answers. The number of calls on unchanged targets matters too. A local rule that withholds on every short control would still ask Astra about all 50.

Open **Shopper → Astra readings → Gaze change → When would a second opinion help?** Try **Fill unclear pairs**, then **Require agreement**. The replay uses the [same 50 participants](elevation.md) and existing readings. No pictures go to a model when you change the rule.

## Calls and answers

The task compares two photographs. The requested tabletop marker is at a steeper downward angle in one. The short controls hold the marker fixed for about 1.5 seconds. The measured head can move in either group. Use “direction” in the controls to mean that the method chose a side even though the instruction stayed the same.

| Rule | Correct | Opposite | Unclear | Calls for 150 changes | Directions | Unclear | Calls for 50 controls | Total calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Intel without cutoff | 137 | 8 | 5 | 0 | 48 | 2 | 0 | 0 |
| Intel at 2° | 81 | 1 | 68 | 0 | 0 | 50 | 0 | 0 |
| Astra on every pair | 143 | 0 | 7 | 150 | 1 | 49 | 50 | 200 |
| Fill unclear pairs | 143 | 1 | 6 | 68 | 1 | 49 | 50 | 118 |
| Check small gaps | 132 | 1 | 17 | 63 | 1 | 49 | 48 | 111 |
| Require agreement | 131 | 0 | 19 | 145 | 1 | 49 | 48 | 193 |
| Check large gaps | 80 | 0 | 70 | 82 | 0 | 50 | 0 | 82 |

We fixed the [seven rules](elevation-routing-protocol.md) after seeing the local model’s performance and before scoring Astra. Intel without a cutoff takes any available estimated difference between the two angles. Intel at 2° takes only differences of at least two degrees. Intel returns unclear on a missing crop or a tie. Astra uses only the unmarked pair, without local direction or sensor input.

- **Fill unclear pairs** keeps every local choice at 2°. Ask Astra about everything else.
- **Check small gaps** also keeps the large differences. On a smaller nonzero estimate, ask Astra and require the two directions to match. Leave unavailable estimates blank.
- **Require agreement** asks Astra on every available nonzero estimate. Keep only agreements.
- **Check large gaps** asks Astra only at or above 2°. Require agreement and leave all smaller gaps unresolved.

Calling Astra on all pairs and filling local gaps both yield 143 correct answers. Relative to Intel at 2°, Astra alone gains 63 and loses one. Filling gaps gains 62 and loses none. Of the original 82 directional calls, Astra confirmed 80 correct ones, abstained on one correct one and chose the correct direction on the single error. Requiring agreement on those 82 would withhold that error and one correct answer. **Whether to ask about a gap or audit an accepted answer depends on what a mistake costs.**

## Where the gains came from

Each entry gives correct / opposite / unclear. The first two columns partition the 68 local gaps. The last column overlaps those groups.

| Rule | 63 small estimates, 35 people | 5 unusable crops, 2 people | 28 head conflicts, 21 people |
| --- | --- | --- | --- |
| Intel without cutoff | 56 / 7 / 0 | 0 / 0 / 5 | 27 / 1 / 0 |
| Intel at 2° | 0 / 0 / 63 | 0 / 0 / 5 | 19 / 0 / 9 |
| Astra on every pair | 57 / 0 / 6 | 5 / 0 / 0 | 26 / 0 / 2 |
| Fill unclear pairs | 57 / 0 / 6 | 5 / 0 / 0 | 27 / 0 / 1 |
| Check small gaps | 51 / 0 / 12 | 0 / 0 / 5 | 26 / 0 / 2 |
| Require agreement | 51 / 0 / 12 | 0 / 0 / 5 | 25 / 0 / 3 |
| Check large gaps | 0 / 0 / 63 | 0 / 0 / 5 | 18 / 0 / 10 |

The five failures were cases where the expanded local face region reached outside the image. A supplied head rectangle still allowed a paired crop for Astra. In a store without head boxes there is an extra problem of finding the person and keeping the right two images together.

## How variable were the differences?

Each interval compares a rule with Intel at 2° on the same participants. The first two columns count changes in the **set** of correct answers. The remaining columns give paired 95% percentile intervals in percentage points, with denominator 150 for marker changes and 50 for short controls.

| Rule | Correct gained | Correct lost | Correct rate | Opposite rate | Short control direction rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| Intel without cutoff | 56 | 0 | +27.3 to +47.3 | +1.3 to +8.7 | +90.0 to +100.0 |
| Astra on every pair | 63 | 1 | +31.3 to +51.3 | −2.0 to 0 | 0 to +6.0 |
| Fill unclear pairs | 62 | 0 | +32.0 to +50.7 | 0 to 0 | 0 to +6.0 |
| Check small gaps | 51 | 0 | +24.7 to +43.3 | 0 to 0 | 0 to +6.0 |
| Require agreement | 51 | 1 | +24.0 to +42.7 | −2.0 to 0 | 0 to +6.0 |
| Check large gaps | 0 | 1 | −2.0 to 0 | −2.0 to 0 | 0 to 0 |

Each of the 20,000 resamples keeps one person’s three changed pairs and short control together, using the [primary study draws](elevation.md#where-the-answers-changed). A zero interval occurs when every sampled participant has zero difference. It says nothing about a new camera, pose, target order or person.

**Limits.** The near marker came later in 149 of 150 changes. The short controls came from one recording each, whereas changes came from different recordings. The mix of 150 changes and 50 controls was chosen for a lab comparison. With frequent quiet periods the costs can look very different. The [head-turn test](elevation-turn.md) already shows a weakness in the local 2° rule. No latency, price or commercial return has been measured. The app leaves actual shopper judgments to the reviewer.

Run `python -m tools.elevation.routing` with NumPy installed to recompute the [rule table and intervals](elevation-routing.json). The [source](../tools/elevation/routing.py) checks the methods, sample and protocol. Derived from [Gaze4HRI](https://gazeforhri.github.io/), Sezer et al., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
