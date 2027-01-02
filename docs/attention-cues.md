# What can head pose tell us when eyes are hard to see?

**Astra found more useful regions when we allowed a separate pose estimate.** On 60 labeled photos, it placed 29 points near the target, up from four. Six points fell outside our tolerance. On eight overhead videos, it went from zero points to 39. Nobody recorded the actual eye targets for those videos.

**Current dashboard.** New Astra video and selected-still runs allow inference by default. Amber sample buttons mark inferred points. Clear **Include inferred points on heatmap** to inspect eye-supported points alone. This filter uses the existing answers. A fresh run with the strict instructions can produce different answers. The experiment below and earlier reports retain their original results.

## What changed

We ran a [paired comparison](attention-cues-protocol.md) in fresh GPT-6.3 Astra sessions in Codex. Each reader saw the same views as its counterpart without labels, other answers or previous results. The only intended difference was one paragraph in the [instructions](../scripts/attention_cues.py).

| Rule | When Astra can place a point |
| --- | --- |
| Eyes required | A visible eye and head pose support one region. |
| Inference allowed | Use the same eye rule first. If that fails, separately mark an inferred region when head pose, torso orientation and the scene layout support it. |
| Both | Decline when several regions are plausible. Never substitute a hand or a later action for a visual direction. |

There were eight independent sessions for the overhead video comparison and eight for the photographs. Each condition used four sessions per dataset. We kept first judgments and checked all 312 responses across the two conditions. When the display limit hid the last views, the reader received the missing views separately and retained its existing answers. No new metered API runs were made.

## Were the new points close?

We reused the first 60 [GOO-Real pilot](paired-protocol.md) photos of 30 people at two cameras. Astra saw 1024 × 576 photos without a head outline or shelf grid. A point qualified as near if its distance from the annotated target was at most 10% of the photo diagonal, about 117 pixels. That is a broad region. It can span several products.

| Method | Near | Far | No point | Near among answered | Median distance among answered |
| --- | ---: | ---: | ---: | ---: | ---: |
| Astra requiring eyes | 4 | 0 | 56 | 4/4 | 5.9% of diagonal |
| Astra allowing inference | 29 | 6 | 25 | 29/35 | 5.3% |
| Gaze-LLE with supplied head box | 23 | 22 | 15 | 23/45 | 9.0% |

**Where did the extra 25 useful answers come from?** Both readers were near on the original four. The second reader placed 31 additional points. It marked 29 as inferred, of which **24 were near and five were far**. It described two additional points as eye-based, one near and one far. The evidence category is a model judgment and can vary between sessions.

The primary score went from 4/60 to 29/60. That gain of 41.7 percentage points had a 95% participant bootstrap interval of +28.3 to +55.0 points. Eighteen participants gained a near answer, twelve tied and none lost one. We resampled participants with both photos together 10,000 times. The interval describes variation among these participants. It does not account for how answers might vary if we repeated the reader sessions.

### How much does the scoring rule matter?

| Success rule, out of 60 | Eyes required | Inference allowed | Gaze-LLE |
| --- | ---: | ---: | ---: |
| Within 5% of diagonal | 1 | 15 | 14 |
| Within 10% | 4 | 29 | 23 |
| Within 15% | 4 | 33 | 32 |
| Correct marked bay versus outside | 4 | 32 | 39 |
| Correct one of six cells or outside | 3 | 28 | 30 |

Gaze-LLE received the annotated head locations in its original evaluation. It was willing to answer more often. The two models’ ranking changes with the metric. On the 25 images answered by both Gaze-LLE and the extended reader, 15 and 20 respectively landed within 10%. Across all 60 the difference was +10 percentage points for Astra, with an exploratory participant bootstrap interval from −5 to +25 points. This is inconclusive as a model ranking.

The [earlier 88.9% result](findings.md) asked whether the target was inside one outlined bay. It applied to the 395 images both methods answered in a larger sample. Here Astra first had to place an unassisted point anywhere in the scene. A bay decision can be right even when a point is far from the label.

### Additional checks after scoring

- **Camera sensitivity.** The inferred points were near for 11 of 16 photos at one camera and all 13 at the other. All five inferred misses were at one camera. This merits testing new views before deployment.
- **How well would a generic guess work?** Pairing each of the 29 inferred points with every target at its camera gives an expected 4.9 near points under random reassignment, compared with 24 actual matches. This checks for a camera-wide hotspot. It cannot rule out other scene cues.
- **Visible eyes.** Two more readers inspected the same normalized 12-second generated side-view film A in the video tool. Both placed all 12 eye-based samples within 5% of the diagonal of the scripted targets. This is one controlled animation.

## Did this help on the original overhead videos?

We used all eight [MERL Shopping clips](encounter-native-reach.md). The video tool received the full silent MP4 for each. We fixed the schedule at 12 full views per clip so both readers saw the same evidence. The new experiment isolates the gaze question. The earlier production API allowed the reader to choose additional video reads and asked about actions in the same response.

| Condition | Eye-based | Inferred | Unclear | Visits with points |
| --- | ---: | ---: | ---: | ---: |
| Eyes required | 0 | 0 | 96 | 0/8 |
| Inference allowed | 0 | 39 | 57 | 8/8 |

Each visit gained two to seven estimates. This shows coverage. There are no gaze labels for this overhead camera, so the photo success rate must not be applied here. The next decisive test would use independently instructed targets at the intended camera angle.

## Reproduce and inspect

The [aggregate results](attention-cues.json) contain no individual photos, video references or subject records. Run `python -B -m scripts.attention_cues check` to check the arithmetic and protocol fingerprint. The following steps require the original private research caches.

1. Run `python -B -m scripts.attention_cues prepare` to verify the prior surveys and create unmarked photos plus the two question files under `.local/context-cues`. Keep labels hidden. For each arm and group 1–4, assign a fresh reader the consecutive block of 15 photos or two survey movies. Use the movie order from sorted opaque survey codes. Request full 920 × 680 video frames from 0 to 18 seconds at 132/215 fps. Copy returned timestamps.
2. A photo file named `p1-strict.json`, for example, holds 15 answers. Its video counterpart `v1-strict.json` holds two objects each containing `times` and `answers` arrays. A point uses `["E",x,y]` or `["H",x,y]` in integer thousandths. The other options are the decline strings from the prompt. The second arm uses the name `extended`.
3. Run `python -B -m scripts.attention_cues score` to reproduce the frozen report. The scorer refuses to replace different results. Use `diagnostics` for the additional camera and local comparisons. The separate `control` command uses `control-strict.json` and `control-extended.json`, each one video object for the normalized side-view film at 12/13 fps.
4. Run `python -B -m scripts.attention_viewer` to build the private local viewer. Open **Review attention.html** inside the study folder. Keep it on this device with its local video and photo files. It contains individual estimates and references.

MERL Shopping Dataset © 2016 Mitsubishi Electric Research Laboratories. Research and educational use. B. Singh et al., [A Multi-Stream Bi-Directional Recurrent Neural Network for Fine-Grained Action Detection](https://doi.org/10.1109/CVPR.2016.216), CVPR 2016.
