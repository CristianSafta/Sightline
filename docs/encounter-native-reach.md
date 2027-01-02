# Did video help on real shopping footage?

**Yes for finding reaches in these eight clips.** The full video workflow matched 14 of 20 marked reaches. Twelve selected pictures matched nine. Twelve evenly spaced pictures matched three. The video workflow also flagged five reaches without a matching label. For a reviewer, these results make video a useful way to find moments to inspect. Counting every suggestion as a confirmed interaction would overstate what we know.

Open **Experiments → Can Astra spot a reach in real footage?** for the comparison. No new analysis is required. The [protocol](encounter-native-reach-protocol.md) records the rules fixed before the native submissions. The [video results](encounter-native-reach.json) and [earlier picture results](encounter-selection.json) contain aggregate counts only.

## What was tested

Each of eight different people appeared in one 18-second excerpt from [MERL Shopping](https://www.merl.com/research/highlights/merl-shopping-dataset). A single overhead camera recorded a staged shopping task. We reused all eight excerpts from the [picture selection study](encounter-selection.md). Selection used annotation metadata and deterministic sampling before inspecting the footage. These participants came from the dataset’s training split and appeared in earlier work here. The study is a follow-up on familiar material. Exposure during model training is unknown.

We verified that the app produced the same silent 12 fps MP4 that supplied the pictures in the earlier study. The reference intervals came from the researchers’ annotations at 30 fps. The readers received no reference times or labels.

- **Video.** The installed app sent the full MP4 to GPT-6.3 Astra. In one API response per clip, the model chose which parts to inspect and answered the usual gaze and action questions. We kept the first report from each clip.
- **Selected pictures.** A local motion check and a separate Astra selection step used 36 previews. A fresh Astra session in Codex judged actions from 12 pictures.
- **Even spacing.** A fresh Astra session in Codex judged actions from 12 pictures spread across the same clip.

All three workflows returned usable reports for all eight clips. The comparison includes differences in tools, question, image detail, number of frames and selection method. It cannot isolate the effect of the video format alone.

## Did the evidence land inside the reach?

A match requires a verified frame for a reported reach inside one unused marked interval. We score the time Sightline can show the reviewer. It need not identify the start of the movement. A pickup or touch alone earns no credit. Unmatched reports include timing errors and duplicate detections. An unmatched report is insufficient evidence to call the gesture imaginary.

| Input | Reported | Matched | Missed | Unmatched reports | Precision | Recall | Event F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Video | 19 | 14 | 6 | 5 | 73.7% | 70.0% | 0.718 |
| Selected pictures | 18 | 9 | 11 | 9 | 50.0% | 45.0% | 0.474 |
| Even spacing | 15 | 3 | 17 | 12 | 20.0% | 15.0% | 0.171 |

The primary score, pooled event F1, is twice the matches divided by the sum of reported and labeled reaches. Precision asks what fraction of reports matched. Recall asks what fraction of the 20 labels were found.

**Timing matters.** Extending each end of the interval by six source frames (0.2 seconds) raised the match counts to 16, 11 and 5 respectively. Under that rule the workflows had 3, 7 and 10 unmatched reports, with F1 of 0.821, 0.579 and 0.286.

**The same people and the same reaches matter.** Video and selected pictures both found eight reaches. Six were video only, one was pictures only and five were missed by both. Video matched more reaches for four people and tied for four. Against evenly spaced pictures, video matched more for all eight. Twenty reaches from eight people at one camera give limited evidence about other stores.

## Why video helped

We checked which movements the model had a chance to see. Coverage requires an available full frame before the interval and one or more inside it. Video covered all 20 reaches. Selected pictures covered 14 and even spacing covered 10. Requiring at least two frames inside reduced those counts to 20, 5 and 0.

Two exploratory checks followed scoring.

- Six reaches had no selected picture inside the interval. Video found four of them. The other two video-only matches occurred where a selected picture was available. Seeing the movement helps, but video still missed six reaches despite coverage.
- Astra left **all 96 gaze samples unclear** in these overhead clips. Each sample had a supporting frame. The action report remained useful even when the model could place no gaze points. The labels cannot measure gaze accuracy, product identity, pickup, return or purchase.

## Runtime and privacy

Eight metered responses used 29 video reads. The receipts recorded 631 distinct full frames across 1,728 possible frames, counting each timestamp once per clip. The video worker took a median 49.2 seconds per clip and 386 seconds in total. Its estimated usage was **$2.15 before credits** for these eight calls. Earlier integration attempts and the [controlled films](encounter-results.md) are separate. Codex sessions have no comparable API cost here. All eight remote file deletions were confirmed. The local research installation keeps the reports for inspection. Only aggregate study results ship with Sightline.

## Check or reproduce

Run `python -B -m scripts.encounter_native_reach` from the project root to check the protocol fingerprint, denominators, timing scores and paired arithmetic. This uses the packaged files offline. It cannot independently reconstruct private model replies.

For a private replication, use the dataset under its research terms and follow the [stills procedure](encounter-selection.md#reproduction) first. Keep records outside the release. A fresh trial has its own receipts and may give different results.

1. For each private survey code in sorted order, submit the original lossless cut to `POST /api/uploads`. Hash the bytes from `GET /api/media/{id}/video.mp4`. Require an 18-second duration and a SHA-256 match with the normalized survey movie before analysis.
2. With consent for metered video processing, use the installed app’s native video workflow once per clip. Record the Astra worker from `GET /api/encounters/{id}` when finished. Preserve the first outcome, including failures.
3. Save one private `receipt.json` per code in `.local/report-check/native-eight/CODE/`. Copy `status`, `elapsed_ms` and `result` from `lanes.astra`. Include `normalized_sha256` from step 1 and `protocol_sha256` from the [scorer](../scripts/encounter_native_reach.py) function `protocol_hash()`. Keep keys and connection details out of the file.
4. With the original private cache and research dependencies, run `python -B -m scripts.encounter_native_reach --private --coverage` to recheck the published scores and both exploratory checks. This command makes no model requests. It rejects different results. For a new study use the scorer’s `score()` and `opportunities()` on a separate cache and retain the new results separately.

MERL Shopping Dataset © 2016 Mitsubishi Electric Research Laboratories. Research and educational use. B. Singh, T. K. Marks, M. Jones, O. Tuzel and M. Shao, [A Multi-Stream Bi-Directional Recurrent Neural Network for Fine-Grained Action Detection](https://doi.org/10.1109/CVPR.2016.216), CVPR 2016.
