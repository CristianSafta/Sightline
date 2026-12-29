# Did a second camera earn the check?

**Two of 40 requests produced an extra lead. One looks like a sleeve.** When a reviewer can see the same shelf from two directions, what should the first camera ask the other to check? Astra, recent motion at the shelf edge and a persistent image difference selected the same two leads. Their common trigger missed a third. Neither of the two recordings showed a winner.

In Sightline choose **Actions → Shelf changes → Review a visit → Compare two cameras**. In **The dark shape** compare the green handles at 46 and 52 seconds. Now start half a second earlier. The black shape vanishes from the comparison. In **A white rim** switch cameras. The sliver of white is real evidence even though the changed area is tiny.

## What earned a lead?

The [protocol](angles-protocol.md) was fixed after looking at one development recording and the two test runs' opening frames. The [source ledger](../tools/angles/SOURCES.md) gives the recordings and geometry. The task uses people putting everyday objects onto lab shelves. The second camera is stationary. The calculation counts the cost of reviewing a row. No robot travelled, no store staff were timed and no stock record was changed.

1. **Choose.** From K1 only, every five seconds pick one of three physical supports. Recent motion, persistent difference and the fixed middle row are local rules. GPT-6.3 Astra in Codex got five shelf crops per window. Everyone spends a check at the same times if either local signal reaches 4% on any row. Save choices even at skipped times. [Freeze the choices](angles-choices.json) before opening the second camera past frame zero.
2. **Read.** Give each camera a separate reviewer. Show three samples around the start, decision and one second later. A change must be clear throughout the comparisons. Record N for a change already clear at the decision, W for a change seen only after waiting, S for steady and U for unclear. Another reader sees both cameras at five instants. None sees the requests or other answers. [Recorded first replies](angles-readings.json) include hashes of the images and prompts. All 224 fresh sessions passed model, input order, prompt, tool and single-answer checks. The private execution logs stay local.
3. **Count.** Credit a requested row only when K2 and the paired reader both marked N and the K1 reader marked S or U. One check earns at most one credit. The [scores](angles-results.json) keep every uncertain, unchanged and skipped window. A lead records a pattern of answers. **Physical changes remain unverified.** The dataset has no independent object-to-support labels. No horizontal position, product identity or previous path is inferred.

This comparison asks about **incremental evidence**. It adapts the distinction between uncertainty and benefit in [Jitkrittum et al., NeurIPS 2023](https://proceedings.neurips.cc/paper_files/paper/2023/file/1f09e1ee5035a4c3fe38a5681cae5815-Paper-Conference.pdf). A difficult first image may remain difficult after a second check.

## The common trigger

| Run and method | Extra leads | Per 10 | K1 already N / W | K2 and paired N | All steady | Other or unclear¹ | Large K2 change² |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| P07_P08 · Astra | 1/19 | 0.53 | 11 / 2 | 11 | 4 | 4 | 14 |
| Edge motion | 1/19 | 0.53 | 10 / 2 | 10 | 4 | 5 | 14 |
| Persistent difference | 1/19 | 0.53 | 12 / 2 | 12 | 3 | 4 | 14 |
| Middle | 0/19 | 0 | 4 / 0 | 3 | 14 | 2 | 4 |
| P17_P18 · Astra | 1/21 | 0.48 | 7 / 6 | 7 | 5 | 9 | 10 |
| Edge motion | 1/21 | 0.48 | 8 / 4 | 7 | 6 | 8 | 11 |
| Persistent difference | 1/21 | 0.48 | 7 / 5 | 6 | 6 | 9 | 11 |
| Middle | 0/21 | 0 | 1 / 3 | 1 | 16 | 4 | 5 |

¹ K2 and paired N, all three S, and the remaining comparisons partition checks. K1 and extra-lead columns overlap those counts. No replies were invalid.

² At least 10% persistent K2 pixel change across all three timing offsets. The nominal-only counts are identical except for the fixed row in P17_P18, which rises to six. This numerical test can respond to sleeves and shadows. [Higa and Iwamoto](https://www.mdpi.com/1424-8220/19/12/2722) explicitly separate moving foreground from shelf changes.

- **Row choice.** Astra and motion agreed 18/19 and 19/21 times. The three adaptive rules agreed 17/19 and 15/21 times. Each hit the only qualifying requested window in each run. No rule won a request alone. Middle missed the opportunity in both. A uniform random row at those times gives one third of a lead in expectation in each run. Examining all three rows for the same cost still gives only one in each.
- **Timing.** Across all 27 and 29 windows there were respectively one and two qualifying rows, each in its own window. All three adaptive rules chose each qualifying row even when skipped. Uniformly choosing the same number of times with their own row choices gives 19/27 = 0.70 and 42/29 = 1.45 expected leads. The fixed row gives zero. The second run exposes how the shared trigger can lose a lead even with the right row. Seeing all three rows when triggered cannot recover it.
- **Ten checks per run.** In the separate retrospective ranking, Astra earned 0 then 1, motion 1 then 1, difference 1 then 0 and a regularly sampled middle row 0 then 0. No resolution of cutoff ties changes these counts. Motion ranked the sleeve high. It would be misleading to select a winner on that basis.

## Where the readers disagreed

Over all 168 comparisons K1 produced 20 N, 10 W, 131 S and 7 U. K2 produced 21 N, 5 W, 131 S and 11 U. They agreed exactly 150 times, including 127 steady comparisons. They shared 16 of the 25 rows where either marked N. Two of the five other K2 changes were visible after waiting on K1. One of the four other K1 changes was visible after waiting on K2.

The paired reader marked 33 N, 3 W, 131 S and 1 U. **It accepted every N from either single-angle reader** and added eight more where neither marked N. The same model family read overlapping pictures. Shared mistakes are plausible. The paired request was less strict about time offsets and included intermediate views.

### A later audit of all six one-sided leads

After scoring, we examined shelf crops from two seconds before each interval to two seconds after the decision. A separate fresh session received only the six masked pairs of time grids, the rows and a request to look for conflicting explanations. It had access to individual samples at 0.1-second intervals. This qualitative review used more context after seeing disagreements. It leaves the original labels and scores intact.

| Extra view | Run · decision · row | What a longer look shows |
| --- | --- | --- |
| K2 | P07 · 51 s · 3 | Bright dots track a dark sleeve that withdraws within 0.6 s of the start. Another reach crosses the boundary of the mask. The visible shelf was already clear just before the window. There is no compelling evidence of removal. |
| K2 | P17 · 36 s · 1 | A white cylinder moves beyond K1. A curved white base remains visible at K2's upper edge after the sleeve withdraws. There is too little detail for a product name. |
| K2 | P17 · 146 s · 3 | A dark detail remains along the left edge of a green stack. A small rearrangement is plausible. Neither view establishes a new item. The trigger stayed quiet. |
| K1 | P07 · 16 s · 1 | The orange pot is clearly visible on the patterned tray in both later pictures. K2's stricter strip read was uncertain. A single-camera miss can occur even with a clear final view. |
| K1 | P17 · 16 s · 3 | A previously visible ball rolls a little and moves again around the wait. There is no clear new item. |
| K1 | P17 · 66 s · 1 | A flat white item settles early. A large brown box is still being adjusted at the decision and settles later. A single row label collapses both events. |

In a **post-hoc sensitivity check**, we moved only the K2 starting reference 15 frames earlier in all 56 windows. The [numerical comparison](angles-media.json) still requires the same pixels to differ from that start at both later times, through all three offsets. The sleeve case fell from 11.30% to 0.20%. The pot case moved from 17.84% to 16.33%. The white base moved from 1.34% to 1.15%. Requiring both starting references reduces the number clearing 10% from 33 to 29. These thresholds miss the white base. An earlier picture is a useful review control. It would be premature to make it a new automatic filter.

## Limits and replay

K2 has about 2.95 times the selected pixels and a different sightline. Local rules have more temporal samples and operate on full-frame downsampling within fixed polygons. The shelf-only outer masks cut a few of those edge pixels from reader views. In K1, 205 of 15,022 row-two polygon pixels and 192 of 11,553 row-three pixels fall outside that mask. These are system comparisons with different inputs.

The [authors' method](https://alapkshirsagar.github.io/assets/paper-pdfs/2022-08-01-phd-dissertation.pdf#page=206) aligns separate recording computers with an initial pose. The presentation times passed 30 fps checks on all 4,162 and 4,546 frames per camera. Across successive thirds, peak correlation of the smoothed whole-frame motion traces put K2 at −3, −2, −2 frames and +2, 0, −1 frames relative to K1. These are weak alignment cues. They fit inside the ±8-frame margin without proving exact timing. The two runs are separate. Adjacent windows share boundary pictures.

With the [project environment](reproduction.md), the first three commands run entirely offline from source. The last four optionally retrieve the pinned public recordings if needed, then reproduce image hashes, scores, the gallery and the six extra context checks. Use `--write` on the context command to save private masked grids. The first two seconds of each grid precede the scored window.

```sh
python -m tools.angles.score
python -m tools.angles.gallery
python -m pytest -q tools/angles
python -m tools.angles.source
python -m tools.angles.readings replay
python -m tools.angles.gallery --local
python -m tools.angles.context
```

The 28 example stills are adapted from Alap Kshirsagar, Raphael Fortuna, Zhiming Xie and Guy Hoffman, [Multi-sensor Dataset of Multiple Sequential Human-to-Human Object Handovers in Shelving and Un-shelving Tasks](https://doi.org/10.5281/zenodo.7895500), Zenodo 2023, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Sightline masks the background, extracts individual frames, encodes lossless WebP and shows optional detail crops. Analysis and interpretations are ours. No endorsement is implied.
