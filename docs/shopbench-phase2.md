# ShopBench phase 2 · Astra on synthetic shopping visits

The [current v1.2 results](shopbench-inspection.md) count a turn or bringing the drink close. This earlier analysis uses the turn-only definition.

**Use adaptive video for grip decisions and repeated attempts. Use selected stills for a faster first pass.** On 75 shared visits both got the ordered product outcomes right. Stills had better event timing overall and a much shorter median wait. Adaptive video passed 24 of 24 strict pairs, compared with 21 of 24 for stills. Requesting every video frame did not improve timed action F1 on the 24 clips tested.

Open **Experiments → ShopBench · Phase 2** in Sightline. Use **Case review** to switch between the saved readings and see the original product descriptions. With the [video bundle](shopbench.md), select any timestamp to see its frame. Reviewing the study makes no paid requests.

## Spending and coverage

| Workflow | Visits | Scenarios | Model requests | Estimated USD |
| --- | ---: | ---: | ---: | ---: |
| Adaptive video | 88 | 24 | 88 | $15.492072 |
| Every frame requested | 24 | 4 | 24 | $8.426352 |
| Selected stills | 75 | 24 | 225 | $14.136320 |
| Total | 187 readings on 88 distinct videos | 24 | 337 | **$38.054744** |

The runner stopped with $1.95 of the $40 budget unspent. All 187 readings passed both gaze and action validation. All 112 remote video uploads had confirmed deletion. We retained warnings in 26 readings. These covered 20 long gaps between selected frames, five obscured views and one report where the evidence checker excluded duplicate or unsupported observations.

## Same 75 clips, stills versus video

| Measure | Adaptive video | Selected stills |
| --- | ---: | ---: |
| Ordered outcomes with color synonyms | 75 / 75 | 75 / 75 |
| Ordered outcomes with original aliases | 57 / 75 | 55 / 75 |
| Complete action sequences | 45 / 75 | 48 / 75 |
| Complete action sequences with every timestamp correct | 17 / 75 | 29 / 75 |
| Timed action F1 | 72.8% | 80.4% |
| Timed F1 with one frame of tolerance | 74.3% | 85.1% |
| Touch within scripted grip | 4 / 78 | 34 / 78 |
| Timed lift | 57 / 57 | 53 / 57 |
| Timed return | 32 / 32 | 30 / 32 |
| Action windows with an input frame | 326 / 326 | 285 / 326 |
| At least one correct lift and return on a restored shelf | 23 / 23 | 23 / 23 |
| False lifts | 0 / 27 | 0 / 27 |
| False reaches on controls | 0 / 12 | 0 / 12 |
| False touches when all attempts stop short | 1 / 2 | 0 / 2 |
| Gaze hits | 768 / 801 | 769 / 801 |
| Distinct first looks | 50 / 51 | 51 / 51 |
| First look, first reach and ordered outcomes on two-drink visits | 59 / 61 | 60 / 61 |
| Median time | 38.27 s | 16.53 s |
| Estimated usage on these visits | $13.18 | $14.14 |

Stills gained 7.55 percentage points of timed action F1, with a paired 95% interval of +4.57 to +10.94 points. The difference in gaze hits was +0.12 points, with an interval of −0.73 to +0.90. Stills used three requests per clip. A selected picture can give a later timestamp that aligns better with an established grip, while missing evidence of a brief event between pictures. Stills had fewer timed lift and return hits despite better aggregate F1.

The sample includes 27 visits without a lift. A score of 75/75 for ordered outcomes covers only the specified product movements. It does not establish that the shopper reached, touched or inspected the right item in every visit.

## Adaptive video across the 24 scenarios

We ran adaptive video on 88 of the 144 development clips. Each of the six synthetic shoppers contributed 14 or 15 visits. The sample covers all 48 paired endings, all 12 no-reach controls and two visits from each of the other 14 scenarios. Those last 14 scenarios have only two examples each. The sample gives extra weight to the paired tasks.

| Check | Result |
| --- | ---: |
| First frame, counting each opening once | 63 / 64 |
| First frame with eye support | 25 / 25 |
| First frame with inferred direction | 38 / 39 |
| All scheduled gaze samples after masking transitions | 912 / 949 |
| Of these, inferred points | 487 / 509 |
| Of these, eye-supported points | 405 / 414 |
| Correct offscreen calls on offscreen moments | 20 / 20 |
| Correct first reach destination in two-product visits | 74 / 74 |
| Opening, reach and outcome all correct | 72 / 74 |
| Both endings correct with additional grip and attempt checks | 24 / 24 pairs |
| Temporary removal recognized with shelf restored | 28 / 28 |
| False lifts on visits without a lift | 0 / 30 |
| False reach claims on visits without a reach | 0 / 12 |
| False touches in visits with short attempts only | 1 / 4 |

### What inference contributed

Hiding the inferred predictions in the saved responses leaves 25 hits on 64 distinct openings. Including them yields 63. This describes which predictions supplied correct answers. We did not buy a second run with the old eyes-only prompt. Whole-visit gaze uses the requested clock. Of 949 eligible moments, 494 used a nearby confirmed frame within 125 ms.

| Same adaptive actions, different opening gaze | Opening hits | Look, reach and outcome | Same drink | Different drink |
| --- | ---: | ---: | ---: | ---: |
| Astra | 63 / 64 | 72 / 74 | 43 / 44 | 29 / 30 |
| PaGE | 36 / 64 | 45 / 74 | 25 / 44 | 20 / 30 |
| Gaze-LLE | 0 / 64 | 0 / 74 | 0 / 44 | 0 / 30 |

### Where the action reader failed

The [audit of all 40 sequence misses](shopbench-path-audit.md) separates a false touch from 39 visits where the prompt and benchmark used different definitions of inspection. The [v1.1 motion study](shopbench-reach.md) repeats the affected readings after changing the interrupted reach.

The product outcomes matched on 88 visits, but only 48 complete action sequences matched and only 19 also matched every time window. Timed precision was 68.6%, recall 76.3% and F1 72.2%. The 88 outcome matches include 30 visits with no lift.

| Action | Scripted | Reported | Correct product and time |
| --- | ---: | ---: | ---: |
| Reach | 94 | 95 | 94 |
| Short attempt | 36 | 35 | 35 |
| Touch | 94 | 95 | 4 |
| Lift | 70 | 70 | 70 |
| Inspect | 26 | 69 | 24 |
| Return | 40 | 40 | 40 |
| Held at cut | 24 | 24 | 24 |
| Basket placement | 4 | 4 | 4 |
| Move to another slot | 2 | 2 | 2 |
| Adjust in place | 2 | 2 | 2 |

**Touch.** Of 95 claims, 90 named the correct drink on the approach, a median 250 ms before grip onset. Four landed during the grip. In visit `d6c901f84def` the model reported contact with the green Apple bottle at 2.33 s. The hand overlaps the bottle in the view, but the 3D movement stops short. Open **Case review → False touch** to see the frame. An unchanged shelf earns a correct product outcome here even though the action is wrong.

**Inspection.** The prompt allows a turn or a product brought closer. The script marks a dedicated inspection. For example, the quick return in `63c1285da8ca` includes an unscored inspection claim at 3.5 s while the can moves toward the shopper. This mismatch matters when counting deliberate inspections. A lift alone is insufficient evidence of interest.

## The 48 matched endings

All four pair families span all six shoppers. Both methods identified the correct ordered outcomes on all 48 clips after resolving colors. Both matched 34/48 with the original aliases.

| Test | Adaptive video | Selected stills |
| --- | ---: | ---: |
| Return one, grip or take another | 6 / 6 pairs | 5 / 6 pairs |
| Two short attempts, then grip or temporarily lift | 6 / 6 pairs | 4 / 6 pairs |
| Grip or take | 6 / 6 pairs | 6 / 6 pairs |
| Turn and return or keep | 6 / 6 pairs | 6 / 6 pairs |
| Strict pairs across all families | 24 / 24 | 21 / 24 |
| Explicit grip on endings without a final lift | 18 / 18 | 16 / 18 |
| Correct opening, first reach and ordered outcomes | 46 / 48 | 47 / 48 |
| Complete action sequence | 30 / 48 | 32 / 48 |
| Touch within the grip window | 4 / 60 | 30 / 60 |
| Timed action F1 | 74.3% | 83.1% |
| Median time per visit | 40.85 s | 16.82 s |
| Estimated cost of 48 readings | $8.86 | $9.14 |

The stills workflow cited a timestamp inside the scripted grip more often. Stills gained 8.78 percentage points of timed F1, with a paired 95% interval from +4.14 to +12.83 points. The frame-selection and prompt procedures differ, so these are comparisons of complete workflows.

## What the extra frames bought

**Keep adaptive video as the default for action review.** Asking for every frame raised the estimated cost by 70% on the same 24 clips. It added three correct gaze samples and one correct look–reach link. The two workflows tied on all 24 ordered outcomes, all 12 strict pairs and pooled timed action F1.

| Same 24 clips, six shoppers | Adaptive video | Every frame | Selected stills |
| --- | ---: | ---: | ---: |
| Distinct full video frames confirmed | 1,647 / 4,496 | 4,496 / 4,496 | Separate pictures |
| Action windows with a supporting frame | 156 / 156 | 156 / 156 | 138 / 156 |
| Correct gaze samples | 243 / 251 | 246 / 251 | 241 / 251 |
| First look, reach and ordered outcomes all correct | 23 / 24 | 24 / 24 | 24 / 24 |
| Two timed short attempts without premature contact | 12 / 12 | 12 / 12 | 11 / 12 |
| All outcomes correct in order | 24 / 24 | 24 / 24 | 24 / 24 |
| Both endings pass with grip and attempt checks | 12 / 12 | 12 / 12 | 9 / 12 |
| Complete action sequence in order | 12 / 24 | 12 / 24 | 10 / 24 |
| Timed action F1 | 74.1% | 74.1% | 81.0% |
| F1 with a one-frame tolerance | 75.3% | 74.1% | 86.0% |
| Touch inside the scripted grip | 2 / 36 | 0 / 36 | 18 / 36 |
| Touch during the preceding approach | 34 / 36 | 36 / 36 | 13 / 36 |
| Median time per visit | 43.34 s | 57.48 s | 18.27 s |
| Estimated usage | $4.97 | $8.43 | $4.65 |

These are the six [second-drink pairs](encounter-scene.md) and six [repeated-attempt pairs](encounter-cycles.md). Models saw only one visit per analysis. Each workflow’s frames count distinct full-frame times within a clip. The video reader can also request crops or read the same part twice. The two workflows differ in their sampling instructions. They both provide 12 gaze estimates, even when every source frame is read.

For every-frame minus adaptive video, the paired 95% interval for the difference in timed F1 was −2.47 to +3.09 percentage points. The estimated gaze difference was +1.20 points, with an interval from 0 to +2.69. Resampling six shoppers describes variation in this synthetic set. The benchmark cannot establish statistical equivalence or performance in a store.

Selected stills improved timed F1 by 6.92 points on these 24 clips, with a 95% interval of +3.43 to +11.21. Three strict pair failures illustrate why that score alone cannot establish reliability.

| Clip | What went wrong |
| --- | --- |
| `7ca101c5c874` | The final grip lasted from 10.667 to 11.667 s. Selected pictures jumped from 10.500 to 12.083 s. Astra reported a reach without a touch. |
| `d665cbd748b1` | A selected picture at 10.917 s landed inside the grip window. Astra still reported only a reach. |
| `e4411acf2ea2` | Both attempts appeared in the answer. The first timestamp was 3.500 s, two frames beyond the last eligible frame at 3.333 s. |

### What “touch” means here

The model was asked to report definite contact. The [animation](../tools/scene/shopbench/director.py) marks the frame when the grip is established. In the comparison above, the median early timestamp was 333 ms before that frame for both video workflows. A hand near an item may look like contact. The reference cannot determine the first instant of skin contact.

The primary timing check uses the original half-open window. A separate diagnostic associates at most one touch with the same drink from the start of its approach until the grip ends. It prefers an in-window timestamp and otherwise records the closest early one. This never changes timed F1. Use the grip windows to test precise timing and the ordered outcomes to test what moved.

The one-frame sensitivity check extends the first and last eligible frame of each action by one frame at 12 fps. A final hold must still occur at the cut. This diagnostic was added after reviewing the miss in `e4411acf2ea2`. The paired check only relaxes the timing of attempts and still requires explicit contact for grip endings. None of the three strict pair failures above passes with this tolerance.

## How to read the scores

- **Gaze.** Both production workflows use GPT-6.3 Astra with contextual gaze. The protocols are `encounter-video-v3` and `encounter-stills-v2`. When eyes are unclear, head pose, torso orientation and scene geometry together can support a region. A head turn alone is insufficient. The prompt excludes the hand and later actions as clues. The returned basis records the model’s own explanation of its estimate. It cannot establish which visual cues the model actually used.
- **Opening and reach.** Count the lowest case ID once per identical opening, as in [Phase 1](shopbench-phase1.md). The joint test includes each two-product visit with a scripted reach or short attempt. The first gaze point must identify the right drink within 5% of the image diagonal, the first reach or attempt must identify the correct destination, and all ordered outcomes must match. Swapping only the gaze predictions measures the impact of using PaGE or Gaze-LLE with exactly the same Astra actions.
- **Actions.** The [standard scorer](shopbench-scoring.md) checks event kind, drink and timestamp one to one. An ordered outcome requires the exact sequence of lifts, returns, basket placements, misplaced products and holds at the cut. The complete action path also includes reaches, attempts, touches, inspections and adjustments. Both sequence metrics disregard timing. A visit can pass the outcome test and miss the path.
- **Paired endings.** Both clips must pass the outcome test. The stricter test additionally requires touch on the correct drink during the final reach in a grip-only ending. A drop or restock claim contradicts these pairs. Repeated attempts require exactly two distinct timed matches and no touch or lift before the third approach. Each pair shares its early movements.
- **Controls.** False lifts count assessed clips with a lift report when the script has none. False reaches count a reach or short attempt on a visit without either. The temporary-removal group includes only visits that restore the shelf. Detection requires a lift followed by a return of the same correct drink at least once. The ordered outcome check is stricter on visits with multiple removals.
- **Uncertainty.** All direct comparisons use the intersection of the two case lists. Intervals use 2,000 paired bootstrap draws with seed 2026, resampling shoppers and keeping each shopper’s visits together. Each timed F1 draw recomputes pooled counts. Identical answers on all observed cases can yield a zero-width interval.

### Naming and packaging

The first pilot used two endings of the same scene. On a Berry return, Astra wrote “pink drink can”. The [artwork](../tools/scene/artwork.py) uses a red and pink palette, while the original aliases accept red and Berry. We defined a shared color vocabulary after seeing this pilot and applied it uniformly to the pilot and remaining clips. The original answers and original-score comparison are preserved. This is development work.

| All readings in each workflow | Original outcomes | With aliases | Changed action labels | Clips with container mistakes |
| --- | ---: | ---: | ---: | ---: |
| Adaptive video | 69 / 88 | 88 / 88 | 114 | 4 |
| Every frame | 16 / 24 | 24 / 24 | 46 | 1 |
| Stills | 55 / 75 | 75 / 75 | 114 | 4 |

All changed labels used pink or magenta. One description can recur in several actions. The large score change reflects mapping the same words consistently. No new requests were made to correct a prediction.

The [resolver](../scripts/shopbench_phase2_results.py) matches whole words against all three products. For example, red, pink and magenta identify Berry. An unknown name, a bare position or a reference to both red and green stays unresolved. It never consults the expected action, target, timing or later movement to choose a drink. A wrong container is tracked separately because the task identifies the drink. The original package words remain visible in Case review.

## Sampling, spending and reproduction

The [runner](../scripts/shopbench_phase2.py) verifies the development manifest, input file hash and normalized movie hash against Phase 1. It uses Sightline’s connected local session and sends only the silent movie or selected pictures to OpenAI. The server receives generic filenames and temporary report titles. No script labels or saved answers go into the prompt. Temporary local reports are retired after the readings are saved and verified.

The six pilot readings count toward the same $40 cap. The fixed order prioritizes all 24 matched pairs for adaptive video, then the two original hard pair families for every-frame video, followed by no-reach controls and a rotating sample from the other scenarios. Stills follows the adaptive clip order. The runner chooses the cutoff using usage alone. Completed answers are never rerun to improve the result. This study reserved the 432 test visits. The later [v1.2 local gaze comparison](shopbench-heldout.md) scored those visits.

Estimates use reported token usage at [Astra Standard rates](https://developers.openai.com/api/docs/models/gpt-6.3-astra). [Video reads](https://developers.openai.com/api/docs/guides/tools-video-understanding) charge for the processed inputs. The ledger reserves $15.37 before a video request, based on the model’s 922,000 input ceiling and the workflow’s 10,240 output limit at long-context rates. When another video can no longer fit that reserve, it moves to selected stills. The three bounded image passes reserve $1.66 together, with a separate $0.40 buffer. Unused reserve is released after each verified result. The provider invoice may differ from these usage estimates.

The [study summary](shopbench-phase2.json) includes comparison cohorts and the case review. The [saved readings](shopbench-phase2-readings.json) include the evidence times and original wording. They exclude local connection and job identifiers. With the ShopBench v1 bundle installed, run this offline check from the project root.

```sh
python -m scripts.shopbench_phase2_results --check
```

To recompute from the original local receipts, use `python -m scripts.shopbench_phase2_results`. The detailed report is written to `output/shopbench/phase2/comparison.json`. Neither command invokes a model. The separate inference runner defaults to an offline preflight.
