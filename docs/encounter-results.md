# Astra on the whole video and on selected pictures

For a comparison of two ways to read the same MP4, see [adaptive sampling versus requesting every frame](encounter-density.md). That benchmark uses eight fresh responses and keeps the original readings below separate.

**Both workflows got the main product outcome right on each of four scripted clips.** Video used fewer requests and had a lower estimated cost here. Stills were faster. Neither localized every event correctly. The four clips share a scene and movements, so this is a check of the implementation and an example of what it can express. It cannot tell us which input is more accurate for a real store.

Open **Experiments** in Sightline. Choose **Video** or **Stills** beneath a film to inspect a saved report. Switching inputs plays the same footage. **Gaze-LLE** shows the independent local result. Replaying any of these reports incurs no new charges.

![Comparison of the workflows, a temporary lift and the timing of one return](images/encounter-comparison.png)

## What went into each report?

Every comparison used a single normalized silent MP4 per film, at 1,280 × 720 and 12 fps. The model received no expected labels, file title or local predictions. The upper red can is labeled Berry and the lower green can is labeled Apple. Films A and B run for 12 seconds. C and D run for 18 seconds. The repeated first two reaches in C and D are the same underlying motions.

- **Astra video** received the entire movie with [OpenAI’s video reader](https://developers.openai.com/api/docs/guides/tools-video-understanding). One metered response could contain up to eight reads. The prompt requested a small overview, a final-frame check and short revisits. We counted distinct full frames with verified receipts. The reader could inspect crops or revisit times. A confirmed frame establishes availability to the model.
- **Astra stills** used one call for gaze on 12 shuffled pictures, one to choose 10 interior views from 36 previews and a third to examine 12 detailed pictures in order, including the endpoints. That is 60 transmitted images per film including repeats. Only the last 12 were available to the action reader.
- **Gaze-LLE** ran locally alongside each paid analysis. Tinylens detected the head. The model estimated a gaze target on 12 scheduled frames without seeing an action label. Its two results per film matched. The archive stores one local reading per film and both elapsed times.

We kept the earlier stills run on A. It helped motivate the [first protocol](encounter-video-protocol.md). We specified the [repeat-reach checks](encounter-cycles.md) before scoring the second pair. The same procedures were used on both films of each pair. No completed prediction was retried to improve the answer. Timing, resolution, prompts, the number of calls and the order of information differ between methods. The comparison measures the workflows as deployed.

## Outcome and timing are different questions

| Film | What changed in the script? | Observations from both workflows |
| --- | --- | --- |
| A | Red comes out and goes back. Green comes out. | Two lifts, one return and the green can held in the final frame. |
| B | Red comes out and goes back. Green stays seated. | One lift, one return. Both explicitly describe the empty hand leaving green in place. |
| C | Two short reaches. The third removes red, then returns it. | Two separate attempts, then a red lift and return, with no final hold. |
| D | Two short reaches. The third grips red in place. | Two separate attempts, then contact and release, with no lift or return. |

For A and B the scorer checks the ordered changes by product color. B also needs a later observation after the green touch. We read the text of that observation to confirm that it describes release. An omitted pickup alone would be insufficient. For C and D the scorer checks the third action separately from the first two attempts. We checked the product in the captions. A matching outcome does not certify every label. The stills report for A calls the red can “grape.” Native video calls it a can with a grape graphic in C and D. The script names the product Berry. We did not score flavor recognition.

### A and B · 16 labeled actions

A match requires a reported action of the same kind with its cited time inside the script’s interval. Each interval and report can match at most once. Intervals include their start and exclude their end. The six kinds are reach, touch, lift, inspect, return and held. Gap and free-text observations are outside this timing test. The scorer checks kind and time here. Product attribution is a separate review.

| Film and method | Matched / labeled | Missed intervals | Unmatched claims | Matched with ±200 ms |
| --- | ---: | ---: | ---: | ---: |
| A · Video | 6 / 9 | 3 | 4 | 7 / 9 |
| A · Stills | 6 / 9 | 3 | 4 | 7 / 9 |
| B · Video | 4 / 7 | 3 | 3 | 5 / 7 |
| B · Stills | 5 / 7 | 2 | 2 | 5 / 7 |
| Both films · Video | **10 / 16** | **6** | **7** | **12 / 16** |
| Both films · Stills | **11 / 16** | **5** | **6** | **12 / 16** |

A cited time supports a description. It need not be the first instant of an action. For example, in film A the red return runs from 5.833 s up to 6.875 s. Video cites 7.500 s and stills cites 7.750 s. The can is back and the hand is clear. Each result gets the outcome right, misses one interval and contributes one unmatched report. Both methods also add a second inspection while the green can is held. The script does not label it as a separate inspection.

### C and D · the same final shelf

In both controls, the first two reaches stop short at 2.00–2.50 s and about 7.58–8.42 s. In C alone the red can leaves its seat from 14.00 to 16.50 s. These are separate checks from the 16 labels above.

| Film and method | Short reach times | Frames within the two short holds | Last action times | Final timing check |
| --- | --- | --- | --- | --- |
| C · Video | 2.25, 8.00 | 2, 3 | Lift 14.417, return 17.500 | Pass |
| C · Stills | 2.333, 7.750 | 1, 1 | Lift 14.500, return 17.917 | Pass |
| D · Video | 2.25, 8.00 | 2, 3 | Touch 13.750 | One video frame early |
| D · Stills | 2.333, 7.750 | 1, 1 | Touch 14.000 | Pass |

Neither method reported early contact or a lift during the short reaches. More views of those poses did not yield additional correct attempts here. A single well-chosen middle frame could distinguish C from D. This task alone cannot demonstrate that a model needs a whole video to solve it. The two same-ending scenes test the value of looking beyond the last frame.

## Gaze on known targets

The animation supplies target projections at 12 times. If a can is moving, scoring a nearby frame against a target from a different instant can be misleading. We report mean Euclidean distance in image pixels only on exact timestamps all four methods mapped. Lower is closer. A large fraction mapped says how often a target was reported.

| Method | A mapped | A error on 7 shared frames | B mapped | B error on 3 shared frames |
| --- | ---: | ---: | ---: | ---: |
| Astra video | 12/12 | 29.86 px | 11/11 | 28.73 px |
| Astra stills | 12/12 | 23.44 px | 11/11 | 28.46 px |
| Gaze-LLE | 7/12 | 35.23 px | 7/11 | 33.92 px |
| PaGE Small+ | 12/12 | 19.60 px | 11/11 | 19.44 px |

We added [PaGE Small+](encounter-page.json) in a follow-up local run. The [benchmark script](../scripts/encounter_page.py) checks each movie against the recorded input digest, verifies that every detected head box matches the Gaze-LLE run and scores all four readings together. PaGE had the smallest error on these few shared frames. Both films use the same animated shopper and much of the same motion. Neither result predicts performance in stores. Films C and D have action labels only.

In B the last pose has no gaze reference. Both Astra reports show a point for it. It is excluded here. Of the 11 scored samples, only four native video views fell at precisely the requested time. Three of those also had a local point. The comparison therefore describes very few frames. [The earlier pair study](encounter-pair.json) used a separate stills reading in Codex for B. Its B result is excluded here.

## Usage and technical failures

Elapsed time covers the Astra worker, including preparation and network waits. It excludes the initial user import. The two model workers can run concurrently. The video frame count is the number of distinct full frames we could verify. The stills count includes repeats across the three requests. These counts measure different things. A video read is a tool call within the same response.

| Film | Video reads | Full frames | Video time | Video estimate | Stills pictures | Stills time | Stills estimate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 4 | 59 | 42.89 s | $0.183720 | 60 | 25.58 s | $0.254048 |
| B | 3 | 52 | 36.50 s | $0.165368 | 60 | 19.81 s | $0.248728 |
| C | 4 | 80 | 52.52 s | $0.223104 | 60 | 17.27 s | $0.248008 |
| D | 4 | 76 | 44.11 s | $0.213080 | 60 | 15.95 s | $0.241688 |
| Total | 15 | 267 | 176.02 s | **$0.785272** | 240 | 78.61 s | **$0.992472** |

The eight completed reports used 16 metered responses and have a combined estimate of **$1.777744 before credits**. OpenAI confirmed deletion of each of the four successful video uploads. Estimates depend on the usage returned and the prices in the code at the time. They are not an invoice or a cap for future clips.

**Four earlier video submissions did not produce usable reports.** The first did not yield a confirmed response. Other integration failures involved an oversized streamed image payload, unexpected video metadata and an interrupted stream. Their individual charges are unknown. Those submissions are outside the result and cost tables. We changed the client to handle streaming, discard inline media early, parse tool metadata and ask for a smaller overview. The results here use the first completed version 2 video report for each film.

## Checks outside this table

- Four independent Astra sessions in Codex used a video tool on the same normalized files. They each used eight reads under a different page limit. Each identified the main outcome. The D touch was again early. These are qualitative checks with separately recorded view times. No hosted API receipts were inferred from them.
- The [short](encounter-labels.md) and [longer](encounter-selection.md) MERL Shopping studies used 20 disjoint clips from 12 people at one overhead camera. The second study reuses eight people. Both used pictures in Codex. MERL labels can test reaching times. They cannot establish which product was picked up or bought.
- The [four camera recordings](encounter-local.md) have no measured eye targets. A [separate native video follow-up](encounter-native-reach.md) scored reach timing on eight MERL Shopping clips. That dataset has no labels for which products left the shelf. The product outcomes above come from generated scenes only.

### Reproduce the arithmetic

From the project root, with the project environment installed, run the following. The checks use only packaged inputs.

```sh
python -B -m scripts.encounter_video
python -B -m pytest -q tests/test_encounter_video.py tests/test_encounter_cycles.py
```

The [readings](../demo/encounters/video-study.json) contain the accepted estimates, actions, evidence times, versions and usage summaries. The [scorer](../scripts/encounter_video.py) verifies the media digests, validates the reports and checks the published [metrics](encounter-video.json). Use `--write` only to deliberately regenerate the metrics. See the [3D scene](encounter-scene.md) and [repeated reach builder](encounter-cycles.md) for the source poses and scripts.

**Run this video** starts from the original render every time. A and B start at 24 fps. C and D start at 12 fps. The normal upload process creates the silent 12 fps model input once, even when the original has the same frame rate. Check the source and encoded hashes for all four with `python -B -m scripts.verify_encounter_local --media-only --require-match`. The [local reproduction check](encounter-local.md#repeat-the-four-saved-runs) also compares predictions and reopens the reports.

### Further reading

[TempCompass](https://aclanthology.org/2024.findings-acl.517/) uses contrasting videos to investigate temporal understanding. [Hong and colleagues](https://www.ecva.net/papers/eccv_2022/papers_ECCV/papers/136950033.pdf) study precise event spotting. These motivate separating the action from its timing. Their scores are not directly comparable with this protocol. An independent evaluation of retail product changes should include many examples of each class and fresh camera positions. [RetailAction](https://openaccess.thecvf.com/content/ICCV2025W/RetailVision/papers/Mazzini_RetailAction_Dataset_for_Multi-View_Spatio-Temporal_Localization_of_Human-Object_Interactions_in_ICCVW_2025_paper.pdf) supplies take, put and touch labels, with a heavy class imbalance and preselected frames.
