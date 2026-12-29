# From eight photos to one saved report

What would break if model answers arrived in a different order? We tried the whole round trip. We took eight synthetic photos through the installed app, sent each marked image to a fresh Astra reader in Codex, then imported the answers **last to first**. The app matched all eight. After restarting the server and browser, we downloaded exactly the same 472 bytes of counts. The new session made no prediction requests.

**Try the replay.** Open the offline file, or choose **Explore 8 photos** in the installed app. Choose **Replay Astra QR batch → Load saved replies → Import 8 answers**. Select the upper row and step through the four contributing photos. Download **Counts JSON** and choose **Done → Open counts**. Reopened totals have no photo drill-down. The synthetic pictures remain independently available in the sample study.

![Eight synthetic shelf photographs and the recorded two-row answers](images/photo-survey.png)

## Two ways to approve the same photos

We replayed this batch through [group review](photos.md#review-heads-together) with the same QR scan, local detector and eight individual confirmations. Chrome counted button and checkbox clicks after choosing the estimator and up to opening the batch. Checking pictures separately took **25 clicks**. Opening the review grid, checking each card and queuing the eight guides took **10**. This excludes setup, ZIP download and reply handling. Automated clicks measure steps in this example. They do not measure review speed or judgement.

Both paths produced the same 13,935,886-byte guide ZIP. Each fresh library received one report and exported the same 472-byte JSON before and after restart. The [reproduction commands](reproduction.md#reproduce-the-eight-photo-batch) check the files and click counts. On [78 staged retail photos](camera-results.md) four pictures were left for individual review. The remaining 74 unedited boxes, both methods' results and all four exported checks agreed with the original runs.

## What the experiment measured

Auki QR Lab read a separate setup photograph. A local detector suggested one head box in each frame. The boxes had intersection over union from 0.685 to 0.909 against the animation references. Some cropped the tied hair. Visual inspection confirmed the intended head in all eight. The operator workflow requires individual review of real pictures. The automated test accepted the eight prechecked synthetic suggestions without dragging.

We used the same eight times as the [individual photo study](stills-protocol.md). The installed app re-encoded each picture, prepared a two-row guide and gave it a check value specific to that image and geometry. Each reader saw only one marked guide and its prompt. We kept the first reply, including unknowns. The answers came from GPT-6.3 Astra in Codex. A pasted reply carries no provider receipt, so the installed report identifies **Manual import (unverified)**.

| Photo | Clip time | Script | Astra with detected marks | Import position |
| ---: | ---: | --- | --- | ---: |
| 1 | 0.25 s | Upper | Upper · eye and head | 8 |
| 2 | 2.75 s | Upper | Upper · head | 7 |
| 3 | 5.25 s | Transition | Unknown | 6 |
| 4 | 7.75 s | Lower | Unknown | 5 |
| 5 | 10.25 s | Outside | Outside | 4 |
| 6 | 12.75 s | Upper | Upper · head | 3 |
| 7 | 15.25 s | Upper | Upper · head | 2 |
| 8 | 17.75 s | Transition | Unknown | 1 |

Four upper, zero lower, one outside and three unknown. All eight contribute to the report. Six had scorable scripted targets. Five matched and one was unresolved. **Zero estimated lower-row looks hid a real lower-row target in the animation.** The evidence descriptions reflect the reader’s selected categories. The camera does not measure fixation.

The independent [reference-mark experiment](rows-results.md) called photo 4 upper, incorrectly. Its six-cell counterpart returned unknown. The examples differ in the encoded image, head and shelf geometry, prompt or reader context. They cannot isolate the effect of any one change. This small synthetic exercise tests delivery of a measurement into a report, and gives no estimate of accuracy in another store.

## What can be checked

- **In the app** choose **Inspect SQLite run** above the sample. Follow a row to its photograph. **Run record JSON** contains synthetic test geometry, response text, input hashes and the saved aggregate. This is a different file from the operator’s **Counts JSON**.
- The [predeclared checks](batch-protocol.md), [archived replies](batch-results.json) and [restart record](batch-replay.json) are included. The [offline verifier](../scripts/batch_score.py) checks the source JPEGs, order, prompt bindings, target map, answer parsing, scores and aggregate export. Run `uv run --no-sync python -m scripts.audit_release`. No model download is needed for this check.
- The browser replays the recorded choices using each build’s own fresh checks. It never reuses a receipt or sends an example to a provider. The standalone canvas and the installed guide renderer can produce different pixels. The installed [strict replay](../scripts/batch_story.py) separately requires the originally measured guide and prompt hashes, before importing the unchanged original answers.
- For operator instructions and file limits see [photo surveys](photos.md#review-a-batch-without-an-api-key). Only share marked photos with appropriate permission. The guide contains visible scene details.

## Reproduce the installed round trip

Use the [Intel GPU setup](reproduction.md#exercise-inference) including the detector and build the UI. The strict check used Chrome 159.0.8154.113, the locked Python environment and the recorded OpenVINO detector. A different browser encoder or detector can invalidate the exact guide hashes. Keep that failure visible. Use a fresh collection to evaluate different inputs.

```sh
uv run --no-sync python -m scripts.batch_story replay --frozen docs/batch-results.json
```

The driver creates a temporary library, blocks external browser requests and starts a second server process and browser after saving. It compares the downloaded counts with SQLite and verifies that the database has the original three films, three studies, twelve runs and one photo report. Its new output directory under `.local/batch-proof/` contains screenshots, an archive, a manifest and a summary. No original retail photographs enter this exercise.

To obtain new readings instead, run `uv run --no-sync python -m scripts.batch_story prepare`. It prints a separate folder. Keep each first reply as `answer.json` beside its guide and task. Use `uv run --no-sync python -m scripts.batch_story replay PATH_TO_PREPARE_FOLDER` to check that set. The published records stay unchanged.
