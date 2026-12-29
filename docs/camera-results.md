# Same lower-row count, different pictures

**Use a camera check before acting on a shelf total.** In a fresh group of 78 staged [GOO-Real](https://arxiv.org/abs/2105.10793) photographs, both methods placed 13 looks on the lower shelf. The instructions specified 17. Astra matched 11 of those targets. Gaze-LLE matched eight. On camera 0 alone both methods chose the lower shelf four times. Three of the four local estimates came from targets outside the marked bay.

Open **Check 78 retail photos** below the eight-picture example and select **Camera 0**. Switch to **Camera 1**. The apparent advantage on the lower shelf disappears. The earlier [synthetic batch](batch.md) had zero lower assignments. Neither model produced that zero here.

## Can the complete workflow find the instructed target?

The [protocol](camera-protocol.md) fixed the selection, two-row grid, head acceptance rule and scoring before we looked at the targets or ran either model. The 20 participant numbers are disjoint from our earlier development and test groups. These people still appear in the same staged scene, under the same two cameras. We cannot assess overlap with model training data.

| View | Method | Right / selected | Wrong | Withheld | Skipped | False shelf / outside |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Both | Astra in Codex | 53/78 | 6 | 15 | 4 | 3/38 |
| Both | Gaze-LLE | 43/78 | 14 | 17 | 4 | 7/38 |
| Camera 0 | Astra in Codex | 26/40 | 4 | 10 | 0 | 1/20 |
| Camera 0 | Gaze-LLE | 23/40 | 10 | 7 | 0 | 6/20 |
| Camera 1 | Astra in Codex | 27/38 | 2 | 5 | 4 | 2/18 |
| Camera 1 | Gaze-LLE | 20/38 | 4 | 10 | 4 | 1/18 |

A right answer selects the intended row or correctly identifies an outside target. A false shelf assignment puts an outside target on either row. Outside includes products elsewhere in the image. It does not imply a lack of interest in the store.

The app's partial check shows both denominators and exports the selected and missing target counts in **Coverage JSON**. On Camera 1, Astra has two recorded false shelf calls among 16 completed outside photos and 18 selected outside photos. Gaze-LLE has one. The ordinary **Check JSON** continues to describe completed answers and the overall number still missing.

Astra got 67.9% right and Gaze-LLE got 55.1% right. The difference of **+12.8 percentage points** has a wide 95% participant bootstrap interval, **−3.75 to +30.0 points**. Nine participants had more correct assignments with Astra, six with Gaze-LLE and five tied. These observations do not establish a winner. Six of the ten additional correct calls came from identifying targets outside the bay. One came from the upper row and three from the lower row.

## Inspect missed and misplaced calls

Each row shows the target. The five numeric columns account for every selection, including failed head placement. The right answers are in bold.

| Camera | Reader | Intended | Upper | Lower | Outside | Withheld | Skipped |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 0 | Astra | Upper | **9** | 0 | 1 | 3 | 0 |
| 0 | Astra | Lower | 2 | **4** | 0 | 1 | 0 |
| 0 | Astra | Outside | 1 | 0 | **13** | 6 | 0 |
| 0 | Gaze-LLE | Upper | **11** | 0 | 1 | 1 | 0 |
| 0 | Gaze-LLE | Lower | 3 | **1** | 0 | 3 | 0 |
| 0 | Gaze-LLE | Outside | 3 | 3 | **11** | 3 | 0 |
| 1 | Astra | Upper | **6** | 0 | 0 | 2 | 2 |
| 1 | Astra | Lower | 0 | **7** | 0 | 3 | 0 |
| 1 | Astra | Outside | 0 | 2 | **14** | 0 | 2 |
| 1 | Gaze-LLE | Upper | **3** | 1 | 1 | 3 | 2 |
| 1 | Gaze-LLE | Lower | 0 | **7** | 1 | 2 | 0 |
| 1 | Gaze-LLE | Outside | 0 | 1 | **10** | 5 | 2 |

Of seven lower targets on camera 0, Astra matched four and Gaze-LLE matched one. On camera 1, each assigned nine and matched seven of ten targets. There, Astra made more false shelf calls than Gaze-LLE even though it made fewer overall. Do not pick a camera placement or a model from this small split.

## Who should see the uncertain photos?

Choose **All 78 → Replay Astra on unknowns**. Consulting the saved Astra read on just the 17 Gaze-LLE abstentions adds 13 correct answers. All 14 existing errors remain. In the combined output 17 lower-row assignments equal the target total exactly, yet only 12 hit their targets. The [paired replay](camera-fallback.md) is exploratory. A separate six-cell replay added 43 new errors.

## What ran

1. We took two photographs per observed participant and camera pair from the [pinned validation shard](https://huggingface.co/datasets/markytools/goorealv3/tree/ac7a9a5369490e6a7106797c4de25967b176a978). One pair was absent. The existing shelf corners map the indicated object to upper, lower or outside. We kept the selected order and locked the key in each browser run before obtaining estimates.
2. Chrome normalized the photos through the installed app. The local detector returned one usable box on 40/40 and 34/38 photos. Four camera 1 photos had multiple candidates and were left pending. Of the 74 unedited suggestions, 73 exceeded 0.50 intersection over union with the annotated head. The poorer match remained in both runs.
3. Gaze-LLE ran on the Intel GPU. Each marked guide went to one new GPT-6.3 Astra reader in Codex, with no shared conversation history or target in its instructions. We kept the first answer. All 74 parsed. These are procedure notes. The app correctly reports **Manual import (unverified)**. Neither the JSON nor the study digests authenticate a provider. No paid API was evaluated.
4. The installed app matched replies received last to first under identical filenames within each camera. The [scorer](../scripts/field_score.py) checked all four downloaded reports against a separate calculation from the per-photo outcomes. The three passes agreed on every head. No survey or shelf report entered the library.
5. **Check JSON** scores completed results only. Camera 1 had 16 completed outside targets and two pending, so the browser shows 2/16 and 1/16. The table above retains all 18, as planned. The two other skips were upper targets. An unknown answer counts as withheld. A skipped photo never reached a reader.

The [study record](camera-results.json) contains the matrices, version and input digests, and sorted anonymous triples of selected photos, Astra hits and local hits per participant. To recompute the interval, draw 20 triples with replacement 10,000 times using NumPy default_rng(51209). Subtract total local hits from total Astra hits and divide by total sampled photos for each draw. Use the 2.5th and 97.5th percentiles. This preserves the pairing and the number of photos per participant. It cannot measure reader variation, new stores or actual fixation. The [reproduction guide](reproduction.md#repeat-the-78-photo-camera-check) explains both the public checks and the separate private run.

The [earlier 60 photos](rows-results.md) used reference boxes and a different group of people. Comparing their percentages directly would conflate the sample with the change in head placement. For a new shelf, test upper, lower and outside targets separately with consenting volunteers and keep each view separate. Decide how many false shelf assignments are acceptable before testing. Keep human confirmation of head choice enabled.
