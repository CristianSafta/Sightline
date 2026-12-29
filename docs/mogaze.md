# Which object moves next?

Six people moved cups, plates, a jug and a bowl between a table and shelves. **Measured gaze identified the exact object in 885 of 1,435 moves (61.7%).** Breaking the link between a look and its move, while keeping the same counts within each spoken instruction, gave 232.34 expected matches (16.2%). The difference was **45.5 percentage points**.

We knew when motion started and used a half-second of data ending 250 ms beforehand. The rule needed a clear majority for one of ten tracked object centres. It made 918 calls, got 33 wrong and abstained 517 times. The 96.4% match rate among calls applies only to those 918 events.

## What could simpler rules recover?

| Rule | Calls | Matches / all 1,435 | Matches on the same 918 gaze calls |
| --- | ---: | ---: | ---: |
| Measured eye direction | 918 | 885 (61.7%) | 885 |
| Closest object to headset | 1,397 | 528 (36.8%) | 346 |
| Calibrated camera pointing straight ahead | 203 | 100 (7.0%) | 88 |

The straight-ahead rule uses the same eye-valid frames and angular thresholds. It often points away from every candidate. The proximity rule needs no eye readings. The final column keeps both controls' abstentions in its denominator.

## What counts alone can explain

We held every gaze call and abstention in place. Within each individual instruction, we counted every possible reassignment of the moved objects to events. This preserves object popularity and the participant, recording and task. The middle 95% of shuffled match counts spans **205 to 260**. This describes the shuffle. It cannot measure uncertainty for new people. Shuffling can assign an object to a later event after it has already moved.

| Moves per instruction | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Instructions | 3 | 30 | 102 | 58 | 84 | 51 | 29 | 13 | 10 | 9 | 1 |

The 30 singletons keep their 13 matches under every shuffle. Ten instructions included a repeated object. The aggregate file stores anonymous pairs of move and call counts per moved object, grouped by identical patterns. Those pairs suffice to replay the exact distribution without any event records.

## How did the six participants differ?

| Participant | Moves | Gaze calls | Matches | Shuffled mean | Difference in points | Overlap | Too few samples |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 173 | 105 | 97 | 26.24 | +40.9 | 0 | 1 |
| 2 | 216 | 125 | 121 | 30.49 | +41.9 | 0 | 1 |
| 4 | 254 | 156 | 146 | 39.11 | +42.1 | 8 | 27 |
| 5 | 210 | 173 | 171 | 41.17 | +61.8 | 3 | 1 |
| 6 | 261 | 147 | 143 | 37.45 | +40.4 | 8 | 62 |
| 7 | 321 | 212 | 207 | 57.89 | +46.5 | 9 | 9 |

Giving each person equal weight yields +45.6 points. Participant 3 lacked gaze for all 192 moves and is outside the 1,435. Of the 517 abstentions, 28 windows overlapped earlier motion, 101 had too few usable slots, 27 had no votes, 8 tied and 353 lacked a majority.

After excluding the 28 overlaps, 1,407 windows contained 84,420 frame slots. We lost 3,209 to invalid depth and 7,572 more to low confidence. Of 73,639 usable slots, 16,877 pointed outside the cone and 5,408 were too close to a second candidate. These are correlated readings.

## What this means for Sightline

Keep a look and the subsequent action linked to the same object and time window. Separate totals discard useful information. Preserve an unclear outcome for neighbouring targets. This result uses a wearable tracker, known 3D positions, instructed tasks and motion times supplied after the fact. It measures which object moved given a move occurred. It cannot estimate how often looks lead to picks, identify returns, establish purchase intent or validate an RGB or Astra pipeline. The original authors already reported a strong gaze signal near this time.

[Frozen protocol](mogaze-protocol.md) · [Aggregate counts](mogaze.json) · [Offline verifier](../scripts/mogaze_check.py) · [Recount](../tools/mogaze/study.py)

Run `python -m scripts.mogaze_check` with the standard library to verify counts and recompute the shuffle. For a private recount, verify the [official archive](https://github.com/humans-to-robots-motion/mogaze/blob/31f390670021b6520d8ada830ec6f5e81c008fd3/data/mogaze.7z) against the protocol. Put only the 44 listed files directly in `.local/mogaze/tables`. Run `uv run --no-project --python 3.12 --with numpy==2.5.5 --with h5py==3.16.0 python -m tools.mogaze.study`. The command verifies input hashes and compares the aggregate output byte for byte. No MoGaze recordings are distributed with this analysis.

Source credit goes to Philipp Kratzer, Simon Bihlmaier, Niteesh Balachandra Midlagajni, Rohit Prakash, Marc Toussaint and Jim Mainprice. [MoGaze: A Dataset of Full-Body Motions that Includes Workspace Geometry and Eye-Gaze](https://arxiv.org/abs/2011.11552), IEEE Robotics and Automation Letters. [Project and citation](https://humans-to-robots-motion.github.io/mogaze/).
