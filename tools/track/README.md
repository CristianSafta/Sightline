# Would the label tracker keep the right point in view?

**Give a reviewer the pictures without a marker first.** On 210 tracks with large visible motion, five pictures selected using the tracker showed a near-peak position 132 times. In only 45 did a selected near-peak view also contain an accurate marker. Even spacing captured 121. A useful picture can survive a tracking error. Keep the full recording available and let the reviewer check the proposed position.

We tested the [same TypeScript matcher](../../ui/productTrack.ts) used in Sightline against two simple alternatives on 24 real tabletop manipulation clips. The [plan](../../docs/track-protocol.md) was frozen before we looked at individual coordinates, footage or outcomes. There were no changes to thresholds and no dropped queries. See the [per-clip tables and timing measurements](../../docs/track-results.json).

Contains information from [RoboTrack-Bench by Ai2 and the University of Washington](https://huggingface.co/datasets/allenai/RoboTrack-Bench), available under the [Open Data Commons Attribution License 1.0](https://opendatacommons.org/licenses/by/1-0/). [Shao et al., RoboTrack, 2026](https://arxiv.org/abs/2611.35306) used [MolmoAct2 Bimanual YAM](https://huggingface.co/datasets/allenai/MolmoAct2-BimanualYAM-Dataset) source videos under [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0). No footage or individual tracks are redistributed here.

## What counted

Each query supplied a point on its first visible frame. The worker took a 12 × 12 pixel patch around it in a 320 × 180 image. We decoded 7,188 frames at 30 Hz and evaluated every second frame **after** the query, giving 38,310 observations at 15 Hz across 263 points. The worker received RGB pixels, initial coordinates and starting indices. It had no later labels or visibility flags. All counts use human-reviewed, motion-assisted reference tracks.

A correct position had to be visible and strictly less than 8 analysis pixels from the reference. A gap includes any time the tracker withheld a position. Withheld samples stay in the denominator of the primary measure.

| Method | Correct among 28,833 visible | Misplaced while visible | Withheld while visible | Reported while hidden, out of 9,477 | Tracks with any false report |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original label matcher | 12,601 (43.7%) | 860 | 15,372 | 527 (5.6%) | 111/263 |
| Fixed starting point | 11,440 (39.7%) | 17,393 | 0 | 9,477 (100%) | 248/263 |
| Pyramidal Lucas–Kanade | 16,603 (57.6%) | 1,366 | 10,864 | 1,802 (19.0%) | 105/263 |

A conditional score hides much of the difficulty. Among 13,988 positions the matcher did report, 12,601 were correct (90.1%). It only returned a point on 46.7% of the visible samples. Eight initial patches lacked texture and 23 were ambiguous. Across visible and hidden intervals, 1,192 samples were withheld for lack of texture, 7,178 for ambiguity and 15,952 because no candidate passed the similarity threshold. Every method made at least one false report in each clip.

The optical-flow reference advances a point from one frame to the next and checks the reverse step. It retires points that fail. That helped it cover more visible motion, at the cost of more reports during occlusion. A frame labelled hidden provides no valid reference location at which to score a point.

## Does motion make the difference?

| Which visible observations? | Count | Matcher | Fixed | Optical flow |
| --- | ---: | ---: | ---: | ---: |
| On the 210 tracks reaching at least 16 pixels from their starts | 22,473 | 37.5% | 26.5% | 54.5% |
| On the other 53 tracks | 6,360 | 65.6% | 86.2% | 68.6% |
| Only when displacement reached at least 16 pixels | 14,021 | 19.3% | 0% | 38.8% |

The last row is a subset of the first. A track can spend much of its time near the start and still travel a long distance once. Every track had later visible samples.

Averaging the primary rate equally over the 24 clips gave 42.0% for the matcher, 38.6% for the fixed point and 55.1% for optical flow. The matcher beat the fixed point in 15 clips. The mean paired difference was +3.38 percentage points with a descriptive 95% interval of −2.51 to +9.00. It beat optical flow in six clips. That difference was −13.13 points (−20.57 to −5.90). Both intervals use the frozen 20,000 paired resamples of whole clips. Some share settings.

For the five-image test, a near-peak view is a visible point at least 80% as far from its start as its maximum visible displacement. Of 210 eligible tracks, both selectors succeeded on 107, only the tracker on 25, only even spacing on 14 and neither on 64. The tracker examined every sampled frame before choosing five. A picture containing a displaced point is a viewing opportunity. No Astra reader saw these images, and these counts say nothing about product removal or return.

These are deliberately challenging points on manipulators and objects. The [paper, Table 2](https://arxiv.org/html/2611.35306v1) lists 23 external views and one egocentric view. The clips include rotation, occlusion and changes of viewpoint. The released files have no point-category field, so these results mix robot and object motion. They cannot stand in for shopper accuracy. Our sampling and distance metric differ from the full RoboTrack leaderboard.

## Reproduce

Run commands from the repository root. The first check needs only Python. It checks the tracker, protocol, source manifest and evidence digests, validates counts and recomputes paired statistics. Raw recordings are unnecessary for this check.

```sh
python -B -m tools.track.summary
```

For a fresh measurement install the project dependencies and Node 24. Use the `--fetch` command to retrieve the pinned metadata, 24 original clips and their labels, about 30 MB. Everything generated remains under `.local/yam/`. There is no account or model key. Only the explicit `--fetch` option requests missing files. The [input manifest](sources.json) lists the required SHA-256 hashes. The runner processes one clip at a time on CPU.

```sh
python -B -m pytest -q -p no:cacheprovider tools/track
python -B -m tools.track.yam --fetch
python -B -m tools.track.yam --repeat
python -B -m tools.track.yam --score-only
```

The first run keeps the initial timing measurements, worker observations and a reproducible summary in `.local/yam/results.json`. The default resumes after a partial run. The repeat command decodes the recordings again and rejects differing observations or input hashes. Scoring alone uses the stored observations and original labels. Compare `summary` to the published JSON. The full file hash will differ between machines because timings are recorded. FFmpeg conversion and OpenCV optical flow may also vary by build.

The recorded versions were Python 3.12.14, PyAV 19.1.0, NumPy 2.5.5, OpenCV 4.14.0 and Node 24.22.3. The original loop spent 6.19 s decoding and resizing, 0.90 s initializing the matcher and 111.62 s in post-query matcher calls. Per-call median and 95th percentile were 3.18 and 4.69 ms, including immediate abstentions. The flow loop used 0.25 s for greyscale conversion and 3.12 s for tracking, including cheap skips after failures. This excludes network, process startup, transport, scoring and rendering. These are local CPU measurements.

A second decode matched every recorded input and output digest. An independent vectorized calculation also reproduced every clip subtotal and the two paired intervals.
