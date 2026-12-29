# Can a recent eye reading stand in for a fresh one?

**At the same headset poses and object positions, a half-second-old eye reading often left the target unclear.** This exploratory follow-up to the [MoGaze pairing study](mogaze.md) asks what happens when the pose updates but the eye measurement lags. It cannot tell how much of the original shuffle gap came from proximity.

For each move we compared eye readings from 750 to 250 ms before motion with those from 1,250 to 750 ms before motion. We rotated both directions using the later window's headset orientation and kept the same ray origin, ten object positions and usable times. Both windows preceded movement. This is a replay of numeric sensor measurements. No video or Astra predictions entered the test.

## Paired outcomes

Across 1,339 eligible moves the current reading matched **768 (57.4%)**, compared with **115 (8.6%)** on replay. The difference was 48.8 percentage points including unclear answers.

| Current reading ↓ / earlier reading → | Match | Different object | Unclear | Total |
| --- | ---: | ---: | ---: | ---: |
| Match | 91 | 57 | 620 | 768 |
| Different object | 4 | 5 | 16 | 25 |
| Unclear | 20 | 17 | 509 | 546 |
| Total | 115 | 79 | 1,145 | 1,339 |

Current readings alone matched on 677 moves and earlier readings alone matched on 24. Both matched on 91. Neither matched on 547.

Most of the difference came from **whether the method could name an object**. On 620 moves the current reading matched and the replay gave no answer. The reverse happened 20 times. That accounts for 600 of the net 653 extra matches. On the 157 moves where both gave answers, the current reading matched 148 and the replay matched 95. This selected subset favours easier cases.

## How realistic was the replay?

An eye can counter a head turn to keep looking at a stationary object. Applying an earlier eye direction to a later head pose can therefore miss even if the person never changed targets. We checked a stricter subset where every pair of head poses differed by at most 10 cm and 10°.

Only **11 moves** qualified. Another 34 exceeded only the translation limit, 9 exceeded only the rotation limit and 1,285 exceeded both. Current readings matched 3 of the 11, replay matched 2, and both matched on the same 2. Both withheld answers on 8. This leaves too little evidence to estimate the benefit when the head barely moves. The engineering takeaway is to keep eye readings synchronized with pose and preserve an unclear result when that timing is uncertain.

| Participant | Eligible | Current matches | Earlier matches | Difference in points | Under both motion limits | Current / earlier matches there |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 168 | 92 | 17 | +44.6 | 2 | 1 / 0 |
| 2 | 206 | 112 | 31 | +39.3 | 0 | — |
| 4 | 234 | 124 | 7 | +50.0 | 0 | — |
| 5 | 203 | 164 | 36 | +63.1 | 3 | 2 / 2 |
| 6 | 230 | 105 | 14 | +39.6 | 4 | 0 / 0 |
| 7 | 298 | 171 | 10 | +54.0 | 2 | 0 / 0 |

## Accounting and reproduction

Participant 3 had no gaze stream for 192 moves. The other six supplied 1,435. No window crossed the file start. One crossed an instruction boundary, 74 overlapped a preceding movement and 21 exceeded the 2 cm object stability limit. The remaining 1,339 moves contribute 80,340 pairs of frame slots. Both readings were usable on 64,023 slots, only the current reading on 6,644, only the earlier reading on 6,526, and neither on 3,147.

Both methods withheld answers on 223 moves with fewer than 30 shared samples. Further unclear answers came from no votes (22 current, 326 earlier), a tie (6, 13) or no majority (295, 583). The longer observation requirement and shared sample mask change eligibility relative to the original analysis. These repeated movements in six people cannot establish retail accuracy or the probability of a pickup after a look.

[Frozen protocol](gaze-refresh-protocol.md) · [Aggregate counts](gaze-refresh.json) · [Verifier](../scripts/gaze_refresh.py) · [Recount](../tools/mogaze/refresh.py)

Run `python -m scripts.gaze_refresh` offline to reconcile the public tables. A full local recount uses the [same private setup](mogaze.md) and `uv run --no-project --python 3.12 --with numpy==2.5.5 --with h5py==3.16.0 python -m tools.mogaze.refresh`. No extra data is needed.

Credit goes to Philipp Kratzer, Simon Bihlmaier, Niteesh Balachandra Midlagajni, Rohit Prakash, Marc Toussaint and Jim Mainprice. [MoGaze: A Dataset of Full-Body Motions that Includes Workspace Geometry and Eye-Gaze](https://arxiv.org/abs/2011.11552), IEEE Robotics and Automation Letters. [Project](https://humans-to-robots-motion.github.io/mogaze/).
