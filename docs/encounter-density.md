# Adaptive video reads versus every frame

**Asking for every frame cost 73% more and tied on the main accuracy measures.** Both settings got the product outcome right in all four films and timed 10 of 16 labeled actions correctly. The clearest benefit of 12 fps was knowing that the exact requested frame was available for every scored gaze target. Adaptive had 9 of those 23 frames.

In this study, both settings requested **12 gaze estimates per film**. Reading every frame cost an extra **$0.143 per film** on average. The [current Every frame setting](encounter-astra.md#native-video) also requests a gaze estimate for each frame and splits clips over 18 seconds across two requests. The figures below describe the earlier experiment. Use the report's confirmed timestamps and usage estimate to assess a new run.

## Cost and coverage

| Film | Adaptive frames | 12 fps frames | Adaptive time | 12 fps time | Adaptive USD | 12 fps USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A · Green can taken | 52/144 | 144/144 | 60.750 s | 70.468 s | $0.172776 | $0.307512 |
| B · Green can released | 52/144 | 144/144 | 38.797 s | 54.344 s | $0.154216 | $0.284832 |
| C · Lift and return | 81/216 | 216/216 | 52.328 s | 69.406 s | $0.264120 | $0.381584 |
| D · Grip in place | 76/216 | 216/216 | 54.640 s | 52.485 s | $0.188624 | $0.377008 |
| **Total** | **261/720** | **720/720** | **206.515 s** | **246.703 s** | **$0.779736** | **$1.350936** |
| **Average per film** | | | **51.6 s** | **61.7 s** | **$0.194934** | **$0.337734** |

The eight responses together cost an estimated **$2.130672 before credits**. All succeeded on the first attempt and all eight uploads had deletion receipts. The 12 fps prompt cost more on every film and took 19.5% longer overall, although it finished faster on D. The four movies total one minute. These timings include validation, uploads, network waits and cleanup. They exclude normalization.

Adaptive used 14 reads, 76,502 input tokens and 4,193 output tokens. The 12 fps requests used 18 reads, 145,937 input tokens and 4,586 output tokens. We applied the [project’s Standard rate card](../sightline/astra/evidence.py) dated 2026-12-25 to the reported usage, at $8 per million input tokens and $40 per million output tokens. No cache usage was reported. Repeated or cropped reads can add tokens without adding verified full frames. The totals are estimates, and the invoice may differ.

## Did the additional frames change the answer?

Both prompts received the same silent MP4 for each film. Adaptive requested a 4 fps overview. The second prompt requested every frame at 12 fps. Both could take closer looks, including a check of the ending. Open **Experiments → Does asking for every frame improve timing?** to switch films and compare the verified timestamps. This study used separate readings, so counts can differ from the [earlier replays](encounter-results.md).

### Action timing on A and B

| Measure | Adaptive | 12 fps |
| --- | ---: | ---: |
| Labeled intervals with at least one verified frame | 14/16 | 16/16 |
| Reported inside the correct interval | 10/16 | 10/16 |
| Exact F1 | 0.606 | 0.606 |
| Missed intervals | 6 | 6 |
| Unmatched claims | 7 | 7 |
| Within ±200 ms | 12/16 | 13/16 |

Both methods timed the same six actions correctly in A and four in B. Both missed the four touches and the two returns. Each claimed an extra inspection of the green can in A. The additional tolerant match was the first touch in B, cited at 2.667 s, 125 ms early.

**Why coverage matters.** As a follow-up, we counted the verified frames inside each scored interval. The first red-can touch lasts from 2.792 s to just before 3.000 s in both films. Adaptive had no full view in that interval. The 12 fps runs had two each, but both anchors still landed early. All four reports placed the red return at 7.500 s, after the labeled movement ended at 6.875 s. A later view can show the can back on the shelf while missing the action itself.

**Product check.** Both readers reported the red lift and return, then the green lift and final hold in A. Both B reports explicitly describe an empty hand withdrawing while the green can remains on the shelf. The scorer checks ordered changes and product colors on A and B. We reviewed the descriptions separately.

### Repeated reaches on C and D

Both settings separated the two short attempts on each film, with no early touch or lift. Each correctly distinguished the later red-can lift and return on C from the stationary grip and empty withdrawal on D. Both passed the timing check on C. Both placed D’s touch before the grip window started at 13.833 s. Adaptive cited 13.750 s and 12 fps cited 13.667 s. These two checks are separate from the 16 action intervals above.

### Gaze on A and B

Both prompts mapped all 23 visible scripted targets. Adaptive used the exact target frame 9 times, accepting a nearby frame for the other 14. The 12 fps runs used the exact frame all 23 times. Each run asked 12 gaze questions per film. The last pose in B has no scored target. The scripted projections are a geometric reference, with no human eye tracking.

On the nine targets where both estimates used the same exact frame, mean error was **29.01 pixels for adaptive and 29.32 pixels for 12 fps** on the 1,280 × 720 image. Five targets came from A and four from B. This small overlap gives little evidence of a difference in spatial accuracy.

## How to verify the results

The [protocol](encounter-density-protocol.md) fixed the comparison before submission. We used the [existing matching rules](../scripts/encounter_video.py) and [cycle checks](../scripts/encounter_cycles.py). The only request change was the overview instruction. Each response used GPT-6.3 Astra, medium reasoning and up to eight hosted video reads. We alternated which prompt ran first. Neither received action labels or prior answers. One pair per film on a shared animation rig cannot establish repeatability or predict real-store accuracy.

The [saved readings](../demo/encounters/density-study.json) contain the verified actions, gaze points, timestamps, token counts and request fingerprints. The [computed metrics](encounter-density.json) include per-film results. Run the following offline from the project root with the project environment active.

```sh
python -B -m scripts.encounter_density
python -B -m pytest -q tests/test_encounter_density.py tests/test_encounter_video.py
```

The [collection script](../scripts/run_encounter_density.py) without arguments verifies the four original and normalized movies without uploading them. A new collection costs money. To collect another batch, run `python -B -m scripts.run_encounter_density --paid .local/density-repeat` with a new directory. Use the hidden terminal prompt or the project’s usual environment variable. It stops before another request once estimated spend reaches $4. An in-flight request can take the total past that amount. Keep the original archive for comparison. Only `python -B -m scripts.encounter_density --import-run .local/density-repeat` replaces the published archive and metrics after validation. Review the text, product descriptions and conclusions again before publishing new results.
