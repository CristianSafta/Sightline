# What changed with the revised animation?

**The two sequence readings recovered the scripted turns. The single photos rarely did.** The controlled comparison uses an animated person, a fixed camera and six products. Both shelf layouts share the same underlying movement. There is one trajectory here. For results on photographed people, see the separate [photo](findings.md) and [moving shopper](transfer-results.md) studies.

The [protocol](render-protocol.md) records the decision to use the [recalibrated films](revision.md) if they passed the media and geometry checks, regardless of the estimator scores. The distributed films passed. The original readings are preserved in [the baseline record](render-baseline.json). The two versions have distinct video hashes and byte-identical layouts and scripts at render time.

## Same schedule, two renders

Read **correct / answered** alongside the **31** eligible windows in every row. Three of these windows are looks at the phone. A false shelf call assigns one of them to the display. Nine transition windows are excluded from accuracy. Shelf time includes all 40 half-second windows. The script assigns 14.0 s to the display, 1.5 s to the phone and 4.5 s to transitions.

| Stock | Method | Original correct / answered | Revised correct / answered | False shelf calls, original → revised | Shelf seconds, original → revised |
| --- | --- | ---: | ---: | ---: | ---: |
| Original | Astra video | 31 / 31 | 31 / 31 | 0 → 0 | 14.5 → 14.5 |
| Original | Astra frames | 31 / 31 | 31 / 31 | 0 → 0 | 14.5 → 14.5 |
| Original | Gaze-LLE with flow | 10 / 13 | 11 / 14 | 1 → 1 | 7.0 → 7.5 |
| Original | Gaze-LLE with detector | 11 / 13 | 12 / 13 | 0 → 0 | 6.5 → 6.5 |
| Rotated | Astra video | 31 / 31 | 31 / 31 | 0 → 0 | 14.5 → 14.5 |
| Rotated | Astra frames | 31 / 31 | 31 / 31 | 0 → 0 | 14.5 → 14.5 |
| Rotated | Gaze-LLE with flow | 10 / 15 | 10 / 14 | 1 → 1 | 8.0 → 7.5 |
| Rotated | Gaze-LLE with detector | 10 / 14 | 10 / 13 | 1 → 1 | 7.5 → 7.0 |

On the revised original stock, the local detector run answered only 41.9% of the eligible windows despite tracking the head in all 40. Its 12 / 13 is 92.3% conditional accuracy. It assigned 5.0 s of the 14.0 clear shelf seconds to the shelf. Another 1.5 s came from transitions. Check full-clip totals and errors on scored windows separately.

Both Astra sequences assigned the window beginning at 11.5 s to A2 during a scripted transition. The resulting shelf total is 0.5 s high despite matching every held target. Each visible product assignment relied on head direction according to the readers. A correct call is compatible with reasoning from the exaggerated head turns.

### How the images were read

Independent GPT-6.3 Astra readers in Codex received either the original silent video and guide or the separate fixed archive of 80 JPEGs, including the 40 decision midpoints. Each film received one reading per input path, including on the new render. Readers received no schedule, answers or product list. Neither path called the paid video API.

The video plugin returned the complete 4 fps grid at 768 × 432 for each revised clip. In the original-stock review the reader recorded 92 images total, including a repeat of 3.75 s after a display limit and eleven full-resolution inspections. In the rotated review it recorded 97 images, including nine full-resolution inspections and eight repeated views at the smaller size. Supplementary requests sometimes used a lower sampling rate. The validator preserves their actual rates and timestamp sources. **Only the primary 4 fps grid can satisfy the coverage check.** The [first log](../demo/video-review.json) and [rotated log](../demo/rotation/video-review.json) contain returned timestamps and first answers. These are reader accounts without independent provider receipts. First-render reviews recorded 89 and 93 images respectively, also covering 80 unique instants.

## Does the estimate move with the products?

A pair is eligible only at a held target. The consistency calculation below compares an estimator with itself on the two layouts, among samples where it answered on both. It counts the same incorrect choice twice as consistent. The last column checks both calls against the target.

| Method | Both answered, original → revised | Same answer | Both correct |
| --- | ---: | ---: | ---: |
| Astra video | 31 → 31 | 31 → 31 | 31 → 31 |
| Astra frames | 31 → 31 | 31 → 31 | 31 → 31 |
| Gaze-LLE with flow | 13 → 13 | 9 → 10 | 8 → 9 |
| Gaze-LLE with detector | 13 → 13 | 8 → 9 | 8 → 9 |

On the revised films both local pipelines changed at 4.25, 12.75 and 13.25 seconds. The detector also changed at 9.75 seconds, during the phone check. Astra's video estimates give blood orange 5.5 seconds at A2 and 1.0 at A1. The movement never changed. Grouping by product alone would make the difference look like a response to moving stock.

## One picture at a time

On the [preselected](stills-protocol.md) eight head-turn stills, six targets were scorable. One isolated reader saw one image only. The single-photo Astra readers withheld seven choices overall. Only the phone look at 10.25 s received a definite choice. The local model answered that frame and both clear A2 samples. The separate video reading answered all six. Both withheld transition samples are included in the eight-picture count.

| Time | Script | Astra photo | Gaze-LLE photo | Astra video |
| ---: | --- | --- | --- | --- |
| 0.25 s | A3 | Unknown | Unknown | A3 |
| 2.75 s | A2 | Unknown | A2 | A2 |
| 5.25 s | Transition | Unknown | Unknown | Unknown |
| 7.75 s | B3 | Unknown | Unknown | B3 |
| 10.25 s | Phone | Off | Off | Off |
| 12.75 s | A2 | Unknown | A2 | A2 |
| 15.25 s | A1 | Unknown | Unknown | A1 |
| 17.75 s | Transition | Unknown | Unknown | Unknown |

The [steady-head case](subtle.md) supplies a separate negative result. All four sequence methods withheld every answer, including 16 eligible targets. Both photo methods withheld all four sampled stills. The intended eye motion projects to well under one source pixel. An unknown is evidence of insufficient information. It does not imply zero attention.

These tests cannot separate the effects of motion, crop size, compression, reader variation or visual resolution. They test the software and make a failure observable. They cannot establish gaze accuracy, fixation or elapsed looking time for real customers. The [reproduction guide](reproduction.md) covers the input archives, logs, checksums and local inference commands.
