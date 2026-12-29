# Is it the same object a minute later?

**An object was near the old shelf spot in 346 of 868 readable checks. Only 72 of those 346 included the original object.** In the other 274, the spot held only different objects. That is **31.6% of all paired checks** and **79.2% of occupied checks**. A further 522 spots were empty.

Seven participants followed spoken instructions to move tableware between two shelves and a table. We measured the old spot within 10 cm in three dimensions, relative to the shelf, 60 seconds after the labelled motion ended. We compared the presence of any stable tracked object with the presence of the departing ID on the same observations. MoGaze supplies those IDs through marker-based tracking. The 868 checks came from repeated moves, often under new instructions.

For Sightline, keep the time, object identity and location together. An occupied spot answers a question about space. To say the original object came back requires evidence linking it across time. When identity is unavailable, leave that question open.

## Where was the original object?

Of 951 shelf departures to a different fixture, **925** had a full minute of follow-up. Recordings ended too early for 26. At the deadline the original object was still moving or had moved during the preceding quarter-second in 47 cases. In 10 more, another moving or unstable object crossed the spot. That left **868 paired readings**, 91.3% of departures.

| Original ID at the one-minute check | Checks | With a later start for that ID | Without one |
| --- | ---: | ---: | ---: |
| Back at the source shelf | 278 | 274 | 4 |
| At the first destination | 422 | 81 | 341 |
| At the third fixture | 178 | 178 | 0 |
| Moving during the check | 47 | 47 | 0 |
| **Observed** | **925** | **580** | **345** |

The 278 on the original shelf could be anywhere on it. Among the 274 **other-only spots**, the departing object was elsewhere on the same shelf in 114 cases and on a different fixture in 160. The 274 checks with a later start in the first row and the 274 other-only spots are different counts that happen to be equal.

The average initial shelf move lasted 2.58 seconds (294,443 elapsed frames across 951 moves at 120 Hz). Within a minute the same object began one more labelled move in 404 cases and at least two more in 176. Among these **580 of 925** checks (62.7%), the first later start averaged 30.92 seconds after the previous end (2,152,026 frames across 580). The average excludes cases without another start by the deadline. A fresh instruction intervened before or at 556 of those first starts. **924 of 925** follow-ups crossed at least one new instruction. The observed changes reflect that task sequence.

## Could a neighbour explain it?

We checked whether other objects were already near the source and whether the spot became empty. For cups and plates we also asked what an observer who knew the type but could not distinguish colours would see.

| Rule and subset | Paired | Original present | Only another qualifying object | None qualifying |
| --- | ---: | ---: | ---: | ---: |
| Any object | 868 | 72 | 274 | 522 |
| Any object, initially isolated spot confirmed empty after departure | 861 | 71 | 273 | 517 |
| Same type, cups or plates only | 728 | 46 | 126 | 556 |
| Same type, initially isolated and then empty | 721 | 45 | 126 | 550 |

The original wins if more than one object qualifies. A cup near a plate's old spot counts as empty under the same-type rule. The jug and bowl each had only one instance.

## Does the timing or radius matter?

The first columns show available observations at each delay. The last two follow the **same 701 departures** readable at all four delays. A later start counts even if the object is still moving at the deadline.

| Delay | Full follow-up | Later same-ID start | Other only / paired | Later start / 701 | Other only / 701 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 15 s | 951 | 98 | 80 / 918 | 56 | 62 |
| 30 s | 945 | 286 | 166 / 893 | 178 | 124 |
| 60 s | 925 | 580 | 274 / 868 | 411 | 210 |
| 120 s | 867 | 762 | 260 / 825 | 598 | 213 |

At one minute, **864** checks were readable at all three radii. The size of the spot matters substantially.

| Radius | Other only / all paired at that radius | Original / 864 | Other only / 864 | Empty / 864 |
| --- | ---: | ---: | ---: | ---: |
| 5 cm | 151 / 872 | 60 | 151 (17.5%) | 653 |
| 10 cm | 274 / 868 | 72 | 274 (31.7%) | 518 |
| 15 cm | 372 / 864 | 88 | 372 (43.1%) | 404 |

Changing the fixture footprint margin from 5 cm to zero gave 274 other-only spots in 868 checks. A 10 cm margin gave 274 in 869. Tightening the stability limit from 2 cm to 1 cm gave 272 in 856. Each variant changes one setting.

| Participant | Moves | Shelf departures | Observed at 60 s | Later start | Paired | Original | Other only | Empty |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 173 | 98 | 98 | 54 | 95 | 7 | 26 | 62 |
| 2 | 216 | 123 | 120 | 77 | 119 | 9 | 36 | 74 |
| 3 | 192 | 123 | 121 | 53 | 112 | 7 | 33 | 72 |
| 4 | 254 | 153 | 151 | 108 | 139 | 8 | 50 | 81 |
| 5 | 210 | 122 | 122 | 73 | 111 | 6 | 27 | 78 |
| 6 | 261 | 149 | 139 | 94 | 129 | 15 | 47 | 67 |
| 7 | 321 | 183 | 174 | 121 | 163 | 20 | 55 | 88 |

Giving each person equal weight yields 31.1% other-only checks. Participant 3 had no gaze data. The object tracks suffice for this analysis.

## How reliable are the endpoints?

All **1,627** movement labels had both time windows available. Six had unstable endpoints and six more lacked a unique fixture assignment. For the remaining **1,615**, we located the tracked point near a table or shelf surface using its measured pose and the authors' scene geometry. The four off-diagonal cells starting on a shelf give 482 + 143 + 186 + 140 = **951** departures.

| From ↓ / to → | Table | Large shelf | Small shelf |
| --- | ---: | ---: | ---: |
| Table | 3 | 459 | 190 |
| Large shelf | 482 | 7 | 143 |
| Small shelf | 186 | 140 | 5 |

* **Spoken instructions.** Excluding 79 movements spanning another instruction and 121 under a clearing task with no named destination left 1,415 comparisons. The destination matched the requested fixture in 1,202 (84.9%). A task may include incidental moves. The instruction provides an independent comparison but cannot certify where an object landed.
* **Other objects.** Of 14,643 comparisons on the nine other IDs, 16 overlapped that ID's own movement, 14 were unresolved, 14,611 stayed at the same fixture and two changed.
* **Quiet periods.** Across 609 gaps with no labelled motion, 6,078 of 6,090 object comparisons stayed at the same fixture, one changed and 11 were unresolved.

The [authors](https://arxiv.org/pdf/2011.11552#page=4) derived movement labels from position changes and corrected them by hand. The last two controls therefore test consistency using related measurements. The four apparent returns to a shelf without a later movement label also show that positions and labels can disagree. A stable tracked point near a surface cannot establish physical contact, exact placement or an uninterrupted identity track. Repeated and overlapping observations in assigned tasks cannot establish retail behaviour, purchase, restocking, gaze effects or camera performance.

## Reproduce the counts

From the project root run `python -m scripts.delayed_check` with the standard library. It verifies the pinned files, reconciles participants, endpoints, paired outcomes, controls and shared cohorts, and recomputes percentages. The [public JSON](delayed-check.json) contains aggregate counts and elapsed frame sums. The [frozen protocol](delayed-check-protocol.md) gives the exact windows and rules.

For a private recount, follow the [original source and hash instructions](mogaze-protocol.md). Extract only the 44 listed numeric and scene files into `.local/mogaze/tables`. Run `uv run --no-project --python 3.12 --with numpy==2.5.5 --with h5py==3.16.0 python -m tools.mogaze.delayed`. The [recount](../tools/mogaze/delayed.py) and [geometry reader](../tools/mogaze/delayed_geometry.py) verify the manifest and compare the result byte for byte after normalising line endings. The [offline verifier](../scripts/delayed_check.py) and [tests](../tests/test_delayed_check.py) need no private recordings.

Credit goes to Philipp Kratzer, Simon Bihlmaier, Niteesh Balachandra Midlagajni, Rohit Prakash, Marc Toussaint and Jim Mainprice. [MoGaze: A Dataset of Full-Body Motions that Includes Workspace Geometry and Eye-Gaze](https://arxiv.org/abs/2011.11552), IEEE Robotics and Automation Letters. The [paper, section IV-C](https://arxiv.org/pdf/2011.11552#page=6) already models transitions between these three fixtures. Sightline computed the delayed checks from the [project's numeric data](https://humans-to-robots-motion.github.io/mogaze/).
