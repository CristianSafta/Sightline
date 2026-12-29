# Following a shopper through a supermarket

A still photograph with a marked head makes the task easier. In a moving sequence, a single missed turn can leave the model following the background. The second study asks how much this matters and whether fixing the track is enough to estimate shelf attention.

**Start in Benchmark → Moving shoppers.** Choose **Second half** to see where tracking broke. Then select **Outside bay** in the sample table. The original method made zero false shelf calls on the 105 samples outside the bay. It answered just nine of them.

## What changed

We used [Retail Gaze](https://www.kaggle.com/datasets/dulanim/retailgaze/versions/1), introduced by [Senarath et al.](https://doi.org/10.1109/DASA54658.2022.9765224). Participants followed instructions in a supermarket. The sequences include motion, oblique views and partially obscured faces. The [data audit](retail-sequences.md) matched 3,922 annotations to original JPEGs from 42 sessions and 11 people. It also caught an alignment issue in the converted videos.

The initial head box was given once per session. The [original tracker](../sightline/gaze/tracking.py) followed image features. The [follow-up](detection.md) detects heads afresh and links them by position and scale. The original passed the overlap criterion on 818 of 3,880 labelled frames after initialization. The follow-up passed on 2,748. It still missed or withheld 1,132 boxes.

| Portion | Fixed first box | Optical flow | Detector |
| --- | ---: | ---: | ---: |
| First half, 1,945 labelled frames | 45.6% | 38.0% | 70.8% |
| Second half, 1,935 labelled frames | 6.2% | 4.0% | 70.9% |
| Both, 3,880 labelled frames | 25.9% | 21.1% | 70.8% |

The overlap test requires intersection over union strictly above 0.5. A missing box counts as a failed opportunity. This test cannot prove that the track followed the right person through an encounter with another shopper.

## Estimating a target

We marked a dominant display in each initial view, divided it into two rows and three columns and [fixed the sampling rule](sequence-protocol.md) before scoring. Seven isolated GPT-6.3 Astra readers in Codex each received six sets of a marked guide and 16 ordered frames. The frames spanned the rest of each sequence in equal index ranges. The local method tracked through the intervening images and ran Gaze-LLE at the same selected moments. A control gave Gaze-LLE a labelled head box at each scored moment.

Of 672 sampled frames, **93 had no reference target**. In one sequence, only three frames had labels and none coincided with the selected indices. That left 579 scored samples from 41 sessions, including 474 on the marked display and 105 elsewhere. No sample was replaced. A correct answer identifies the same cell or correctly places a target outside the marked area. Unknowns reduce coverage.

| Method | Answered | Correct across all | Correct among answers | On-bay cell hits / on-bay answers | False shelf calls / outside-bay answers |
| --- | ---: | ---: | ---: | ---: | ---: |
| Astra in Codex | 560/579 · 96.7% | 320/579 · 55.3% | 320/560 · 57.1% | 261/459 · 56.9% | 42/101 |
| Gaze-LLE with optical flow | 119/579 · 20.6% | 56/579 · 9.7% | 56/119 · 47.1% | 47/110 · 42.7% | 0/9 |
| Gaze-LLE with detector | 411/579 · 71.0% | 173/579 · 29.9% | 173/411 · 42.1% | 135/360 · 37.5% | 13/51 |
| Gaze-LLE given boxes | 417/579 · 72.0% | 172/579 · 29.7% | 172/417 · 41.2% | 132/360 · 36.7% | 17/57 |

A constant answer chosen after seeing the most common reference label would get 112/579 right. It would answer every frame. This is a descriptive baseline with access to the answer distribution.

**Refreshing the head track gained 117 correct calls and 175 errors across 579 samples.** It added 299 answers, of which 119 were correct, and lost seven answers, of which four were correct. On the 112 frames where both local variants answered, three wrong answers became correct and one correct answer became wrong. The gain in correct calls per opportunity was 20.2 percentage points with a descriptive 95% participant interval of +16.1 to +24.0 points. All 11 participants had more correct calls. The new pipeline reached a similar overall count to the supplied-box control. There is much more work to do on the target prediction itself.

### Same frames answered by both methods

| Local comparator | Astra correct | Local correct | Difference in percentage points | 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Optical flow, original comparison | 65/117 · 55.6% | 56/117 · 47.9% | +7.7 | −11.9 to +22.8 |
| Detector, follow-up | 223/402 · 55.5% | 170/402 · 42.3% | +13.2 | +4.8 to +23.4 |
| Detector, only on-bay targets | 196/351 · 55.8% | 132/351 · 37.6% | +18.2 | +7.5 to +30.5 |
| Supplied boxes, diagnostic | 228/408 · 55.9% | 169/408 · 41.4% | +14.5 | +7.2 to +23.4 |

Each row has a different set of responses. The original comparison is inconclusive. The follow-up addresses an observed weakness on the same data. Its intervals describe 10,000 resamples of the 11 participants with their observations paired across methods. They do not capture variation between stores, camera placement, calibration choices or model runs. The Astra version comes from the Codex session. There is no native video API receipt for these decisions.

## When the advantage reverses

The following split was added **after** inspecting the first results. On the 402 shared answers with the detector, Astra had 53 extra correct predictions. The difference combines two effects that work in opposite directions.

| Reference on shared answers | Astra right | Detector + Gaze-LLE right | Astra minus local, percentage points | People contributing |
| --- | ---: | ---: | ---: | ---: |
| Exact cell on display | 196 / 351 | 132 / 351 | +18.2 (+7.5 to +30.5) | 11 |
| Outside the display | 27 / 51 | 38 / 51 | −21.6 (−37.1 to −2.9) | 7 |

Astra made 24 false shelf calls among these 51 outside targets and the local pipeline made 13. Over **all 105 outside targets**, Astra answered 101 and made 42 false shelf calls. The local pipeline answered 51 and made 13. A method that withholds difficult calls has fewer chances to make errors. Across all 579 labelled moments, Astra had 320 right, 240 wrong and 19 withheld. The local pipeline had 173 right, 238 wrong and 168 withheld.

A binary check needs its own baseline. Of 579 labelled targets, 474 were on the display. Among the detector workflow’s 411 answers, always saying “on the display” would have been correct 360 times. The workflow got the binary question right 345 times. On Astra's 560 answers, the same constant rule gets 459 right against Astra's 508. This majority comparison differs from picking one of seven labels for exact target accuracy. The easier bay-level question still needs a local check.

## Where the labels are missing

The 93 samples without a target have a different prediction mix. Astra assigned 55 of them outside the display (59.1%), compared with 69 of the 579 labelled samples (11.9%). It assigned 32 of the remaining unlabelled cases to cells and withheld six answers. There is no basis to count these as hits or errors. Extending the observed error rate to every sample could be misleading.

The [additional diagnostics](sequence-diagnostics.json) give the counts for all three pairs and the [scorer](../scripts/sequence_diagnostics.py) reproduces them from the frozen responses and cached predictions. It samples all 11 participants with replacement 10,000 times per comparison. It removes draws without shared answers from the corresponding interval only. For the optical-flow outside comparison, 9,986 draws were usable. For the detector split, all 10,000 were usable. These exploratory intervals have no adjustment for multiple comparisons. Astra could use later images for context. The tracker advanced forward through intervening frames.

## What a shelf manager could miss

Astra assigned **491 samples to the display against 474 references**. That difference of 17 hides 42 false shelf calls, 10 visible targets on the display placed outside it and 15 unanswered on-display targets. Another 188 landed on the display in the wrong cell. Looking at the overall count would miss all of those location errors.

For each session, take the share of its labelled samples assigned to each cell and the corresponding reference share. Keep unknowns in the denominator. Average the absolute differences equally over six cells, then equally over the 41 sessions. Mean error was **7.9 percentage points** for Astra, **11.8** for flow, **10.6** for the detector and **10.9** given boxes. Swapping different moments between cells can cancel in this metric. Always inspect the underlying decisions as well.

Only a target in the marked quadrilateral counts as on-bay. Other displays may be visible. The input has ordering and incomplete labels. It does not establish elapsed time, natural browsing, individual product accuracy or buying intent. A practical next step is a [held-out trial with timed targets](pilot.md) and a separately calibrated camera.

[Method and exclusions](sequence-protocol.md) · [Frozen camera polygons](sequence-cameras.json) · [First-pass answers](sequence-choices.json) · [Original results](cross-store.json) · [Detector results](detected-gaze.json) · [Reproduction](reproduction.md)
