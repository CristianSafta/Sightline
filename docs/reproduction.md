# Reproducing Sightline

Pick the checks you need. Run commands from the project root in a fresh working copy. The examples use Python 3.12, uv, Node 24, pnpm 11.25 and a desktop Chrome with H.264 support. Initial package installation requires network access. None of these commands calls the paid Astra API.

| Goal | Inputs beyond the checkout |
| --- | --- |
| [Verify the app and saved evidence](#verify-the-app-and-saved-evidence) | Locked dependencies and a browser |
| [Recheck shopper visits](#recheck-shopper-visits) | Included scripted films and public aggregates. Optional raw data for independent measurements. |
| [Exercise inference](#exercise-inference) | Verified weights, optionally a compatible Intel GPU |
| [Reopen a real survey](#reopen-a-real-survey) | Compiled UI, local estimator, browser and bundled synthetic pictures |
| [Repeat the shelf move](#repeat-the-shelf-move) | No model for arithmetic. Intel GPU, detector, Gaze-LLE and browser to replay the four surveys. |
| [Recompute photo results](#goo-real-photographs) | Two GOO-Real shards and CPU inference, or the original private prediction cache for paired scores |
| [Recompute tracking and transfer](#retail-gaze-sequences) | Retail Gaze, plus the relevant detector and gaze caches or hardware |
| [Recheck real product locations](recovery.md#reproduce) | Saved masks for offline replay. Original PNGs, poses and DINOv2 for independent remeasurement. |
| [Recheck robotic point tracks](../tools/track/README.md) | Downloaded point tracks and recordings for a full run. Pooled results are included for an offline audit. |
| [Package a reviewed build](#package-a-reviewed-build) | A current compiled UI, plus the brief and tour for the review archive |

## Verify the app and saved evidence

Use Windows x64 for the complete byte-for-byte replay. Some reader keys include the digest of a generated PNG. A different compression library can produce different file bytes from the same pixels. The GitHub Actions workflow runs the full non-browser checks on Windows and separate API and library tests on Linux. See [testing and troubleshooting](../CONTRIBUTING.md#testing) for the two verification commands.

```sh
uv sync --frozen
pnpm install --frozen-lockfile
uv run --no-sync python -m pytest -q
uv run --no-sync ruff check sightline scripts tests e2e
pnpm check
pnpm test
pnpm build
pnpm e2e
uv run --no-sync python -m scripts.audit_release
uv run --no-sync python -m scripts.recheck
uv run --no-sync python -m scripts.pilot --practice
node scripts/pose-study.mjs
```

The browser suite starts a disposable server on 127.0.0.1 port 18918. If Chrome is installed outside the usual Windows location, set `PLAYWRIGHT_CHANNEL=chrome`. The [release audit](../scripts/audit_release.py) decodes all three attention films and the 14 shopper visits, checks timestamps and input fingerprints, validates the saved reviews and twelve photos, and recalculates the clip scores. The pilot rehearsal checks the export and scoring path. The pose experiment reruns the bundled WebAssembly solver against known scene geometry.

### Check Windows shutdown

Run `uv run --no-sync python -m pytest -q tests/test_launcher.py` on Windows. The reset test serves a private library, requests the health endpoint, half-closes twelve keep-alive connections and immediately resets them. It checks that shutdown completes and the library can be locked again. The test puts a deadline on the assertion. The application waits for active requests and analysis jobs to finish before releasing the lock.

On Windows Python 3.12 an interrupted connection could leave the default transport counted as active even after Uvicorn finished its last request. That prevented the server from closing the library. The desktop launcher, site preview and embedded checks use a [socket selector](https://uvicorn.dev/concepts/event-loop/#asyncio) on Windows. [Python documents a 512-socket limit and no asyncio subprocess support](https://docs.python.org/3.12/library/asyncio-platforms.html#windows) for this loop. Sightline serves one local operator. Other platforms keep their defaults.

### Verify the estimates without images

The [small independent scorer](../scripts/recheck.py) needs only NumPy and the published JSON. It checks 15 paired comparisons and the four session-level errors. With NumPy already installed, run `python scripts/recheck.py`. The [grouped counts](paired-counts.json) have six entries per participant. Each half gives the number of shared answers and the two correct counts, first inside and then outside the bay. Rows retain the original calculation order for seeded resampling. There are no participant identifiers, camera coordinates or sequences of choices. Each draw resamples people with replacement and keeps all their counts together. A draw with no shared answers contributes no rate.

The separate session table is sorted by counts. It contains the number of labelled samples and, for each workflow, the sum of absolute differences between assigned and reference counts over six cells. Divide by six times the number of labelled samples, then average across sessions. This can be redone without reconstructing individual movements. The check verifies arithmetic conditional on the extracted counts. It cannot authenticate labels or model responses. To rebuild the count file after reproducing both research caches, run `uv run --no-sync python -m scripts.group_counts`.

Two quick checks on the recorded numbers are possible without the original photos. In [full-comparison.json](full-comparison.json), `full.joint` gives 279 Astra hits and 239 Gaze-LLE hits on 395 shared answers. In [diagnostics.json](diagnostics.json), `full.totals.column` gives Astra counts of 78, 173 and 61 against references of 110, 140 and 67. Summing the columns hides large errors in opposite directions.

## Recheck shopper visits

The full `pnpm verify` includes these archive checks. To isolate a step use the following in the project environment. These commands read included evidence and make no model calls.

| Question | Command | To repeat from source |
| --- | --- | --- |
| Do the two reports support the displayed difference? | `node scripts/check-reports.mjs` | [Check one download with Python alone](compare-reports.md#check-a-download) |
| Are the openings and endings identical across edits? | `python -m scripts.customer_check` | [Rendering and readings](../tools/customer/README.md) |
| Was it the eyes, the hand or the examples? | `python -m scripts.glance_check` | [36 renders, two late stills, 106 presentations](glance.md) |
| Did the result transfer to a real actor? | `python -m scripts.referent_check` | [Original photos and published comparison](referent.md), [supplement](referent-sensitivity.md) |
| Which parts of a face mattered? | `python -B -S -m scripts.photo_recount` | [Face detail](referent-stress.md), [protocol](referent-stress-protocol.md). Independent count of 396 saved replies using only the standard library. |
| Which photo shows a steeper downward look? | `python -B -S -m scripts.elevation_check`, `python -m tools.elevation.report`, `python -m tools.elevation.routing` | [50-person comparison](elevation.md#reproduce-the-comparison), [turns](elevation-turn.md), [second opinions](elevation-routing.md) |
| Can a reader follow both directions when the head turns? | `python -B -S -m scripts.turn_check`, `python -m tools.turn_pairs.report` | [Four comparisons](turn-pairs.md), [sensitivity of the reference](turn-calibration.md) |
| Does a blue bag stay visible after a removal? | `python -B -S -m scripts.shelf_scale_check` | [AiFi camera and scale, original files and clocks](shelf-scale.md#reproduce) |
| When do the eyes and hand reach different places? | `python -B -S -m scripts.workcell_check` | [Overhead replay, four transfers](workcell.md) |
| What changes immediately before pickup? | `python -m scripts.virtual_check` | [Timing in a virtual shop](virtual-shelf.md) |
| Which pictures did the browser select and what did the readers say? | `python -m scripts.visit_timing`, `python -m scripts.visit_replies` | [Browser timing](visit-timing.md), [blind replies](visit-replies.md) |
| How often did five pictures capture both movements? | `python -m scripts.windows_check` | [Gesture windows](visit-windows.md) |
| What if nobody marked the hand? | `python -B -S -m scripts.events_check` | [Whole recordings](shelf-events.md), [short clips in Chrome](edge-browser.md) |
| If we check just one movement, which one? | `python -B -S -m scripts.triage_check` | [Fresh recordings and three independent readings](triage.md) |
| Did a hand mark help recover the two movements? | `python -B -S -m scripts.hand_check` | [Timing simulation and browser clocks](hand-timing.md#recheck) |
| Did a reach follow an inspection and what happened after withdrawal? | `python -m scripts.chains_check`, `python -m scripts.after_check` | [MERL setup](../tools/merl/README.md#what-follows-a-reach) |
| Does the order of the estimates matter? | `python -m scripts.attention_order` | [Retail Gaze sequence check](attention-order.md) |
| When did measured eyes diverge from the head? | `python -m scripts.head_check` | [Single-person control](head-control.md) |
| Did the eyes point at the object before it moved? | `python -m scripts.mogaze_check`, `python -m scripts.gaze_refresh` | [MoGaze](mogaze.md), [timing control](gaze-refresh.md) |
| Does the same object come back to its old spot? | `python -m scripts.delayed_check` | [After pickup](delayed-check.md), [protocol](delayed-check-protocol.md) |
| Is a raised hand enough to establish a lift? | `python -m scripts.kit_lift_check` | [KIT labels and boxes](kit-lift.md) |

For a synthetic [field rehearsal](visit-pilot.md) run `python -m tools.visit_pilot rehearse .local/visit-check` in a new destination. In **Shopper → Counts → Open counts**, choose the resulting `rehearsal-counts.json`. The rehearsal represents 96 invented evaluation visits. For six-second camera inputs, the [blind packet guide](visit-packets.md) covers frame selection, private reference forms and read-only checks. The seven-second dashboard clips use separate timing.

`pnpm exec vitest run ui/visitPaths.test.ts` enumerates all possible row matches for reports of up to eight named pairs. The [browser checks](../e2e/shopper.spec.ts) follow a filter back to a recorded reply. The [review tests](../e2e/visit-review.spec.ts) try stale replies, mismatched pictures, duplicate clips, local files and storage after a reload. The [shelf replay tests](../e2e/shelf-scale.spec.ts) also check a damaged middle picture, retry, layout and the downloadable record. The app includes a licensed [workbench crop](workcell.md) and [ten shelf pictures](shelf-scale.md). It excludes the full source recordings.

## Exercise inference

```sh
uv sync --frozen --extra local --group bench
uv run --no-sync python -m scripts.setup_gaze --detector --self-test
uv run --no-sync python -m scripts.acceptance
```

Setup verifies about 404 MB of weights in `.local/models`. The numeric check compares a generated fixture with upstream reference values and checks the detector on a blank frame. The acceptance test uploads the included film to an isolated app, runs both trackers and a photo, and checks reports across deletion and restart. Save `.local/acceptance.json` separately before another run. The uploaded clip is normalized to 12 fps. The bundled film runs use 24 fps.

For the [Intel path](gaze.md#optional-intel-gpu-path), run the following commands on a supported machine.

```sh
uv sync --frozen --extra intel --group bench
uv run --no-sync python -m scripts.setup_gaze --intel-gpu --detector --self-test
```

The Intel extra includes the CPU dependencies. Set `SIGHTLINE_DEVICE=intel-gpu` for a GPU acceptance run or `cpu` for a CPU run. Use `uv run --no-sync` after the chosen sync so optional dependencies stay installed. The research scripts below select their own devices.

## Reproduce the eight-photo batch

The [recorded walkthrough](batch.md) uses the Intel detector and an offline archive of the original eight marked-photo replies. In the prepared Intel environment run the following commands.

```sh
pnpm build
uv run --no-sync python -m scripts.batch_story replay --frozen docs/batch-results.json
uv run --no-sync python -m scripts.batch_story replay --group-review --frozen docs/batch-results.json
```

The driver regenerates the 16 guide and prompt files and checks every digest. It reverses the replies in the UI, compares the saved report with SQLite, restarts the browser and server, and checks the exported bytes again. The reference run used Chrome 159.0.8154.113. Differences in image encoding or detector output can fail this strict check. Only an exact match to the [published summary](batch-replay.json) with the current `dist` can supply footage for the installed scenes.

The second run opens the review grid and confirms all eight boxes separately. The two review paths record 25 and 10 clicks respectively between estimator selection and the batch opening. Compare `guides.zip`, `counts.json` and `summary.json` in the two printed output directories. The original and group runs have separate pointers under `.local/batch-proof`.

For the no-model browser version run `node scripts/check-sample.mjs` after building the standalone file. To test the full 100-picture limit offline as well, set `SIGHTLINE_TEST_HTML=release/Sightline.html` for `pnpm exec playwright test e2e/handoff.spec.ts`. In PowerShell set `$env:SIGHTLINE_TEST_HTML='release/Sightline.html'` first and run `Remove-Item Env:SIGHTLINE_TEST_HTML` afterwards. The ordinary browser suite runs the same scenarios against the installed app.

## Repeat the shelf move

The [two layouts](visits.md) share a scripted movement. The first command decodes the films, verifies the JPEGs, scores the first replies and checks the four count files and seven search results. The second exercises the single-file demo offline after building it. The third uses the compiled installed application in a temporary library with Chrome, the verified detector and the Intel inference setup above.

```sh
uv run --no-sync python -m scripts.visit_score
node scripts/check-visits.mjs release/Sightline.html
uv run --no-sync python -m scripts.visits replay --frozen
```

The installed replay regenerates all 16 marked guides, imports the archived replies in reverse order, runs the local estimator and saves four surveys. It restarts the application, checks the SQLite records, downloads each Counts JSON again, exercises the query API and selects both pairs through the search dialog. It stops short of confirming independent events. The demo intentionally repeats events. The browser version and JPEG encoder, Intel settings, prompts and box coordinates are part of the frozen comparison. A difference calls for investigation.

For a new experiment follow the [original protocol](visits-protocol.md). Run `uv run --no-sync python -m scripts.visits prepare`. Verify both contact sheets. Give each isolated reader only its own `task.txt` and `guide.png`, and record its first reply in that folder as `answer.json`. Run `uv run --no-sync python -m scripts.visits replay PATH_TO_PREPARED_FOLDER`. Use the exact path printed by prepare. Each run creates a new folder under `.local/visits`. Keep new readings separate from the original evidence.

## Reopen a real survey

This second [browser test](../scripts/library-proof.mjs) runs a local estimator on the same eight pictures from the head-turn animation. Build the UI, install the local model as above and select a device. The recorded results used `SIGHTLINE_DEVICE=intel-gpu`.

```sh
pnpm build
uv run --no-sync python -m scripts.library_story
```

The [driver](../scripts/library_story.py) starts two fresh server processes and browser sessions in turn. It uses a temporary data directory, removes API keys from the child environment and blocks nonlocal browser requests. The first session reads the setup card image, places the shelf grid, enters product names and marks one head per photo using the synthetic references. When the head detector is available, the test checks its suggestion and exact undo on the first photo before placing the reference marks.

The browser runs Gaze-LLE eight times, downloads counts and saves one report. The recorded run assigned two photos to A2, one outside the bay and five unknown. The driver checks the database after shutdown, including the media and run counts and the lack of stored survey images. The second process reopens the same report and checks the export without new predictions. Browser captures and the UI file digests remain under `.local/library-proof/`. A new run replaces those captures.

## Repeat the 78-photo camera check

For a public recalculation, run `python scripts/recheck.py` with NumPy installed. The last line recomputes the [two-camera result](camera-results.md) using the 20 anonymous paired counts and the two target tables per method. The separate [release audit](../scripts/audit_release.py) checks the archived record against its digest and the frozen protocol. It checks the selected set, method summaries and participant interval. Neither step needs source pictures or weights.

Read the [camera protocol](camera-protocol.md) and the data handling notes below first. Use the prepared Intel environment, detector, UI build and browser from the batch test. The recorded round trip used one build throughout. Keep `dist` unchanged until scoring finishes.

```sh
uv run --no-sync python -m scripts.field_study fetch
uv run --no-sync python -m scripts.field_study extract
uv run --no-sync python -m scripts.field_study prepare PANEL
uv run --no-sync python -m scripts.field_study local PANEL
```

The fetch step verifies or downloads the original two GOO-Real shards and a separate 510 MB validation shard. Replace `PANEL` with the path printed by extract. This folder under `.local/field` contains identifiable research photos, a reference key and, after preparation, a separate `readers` directory. Give a new independent reader **only** one numbered folder with its two files. Save the first response as UTF-8 `answer.json` within it. Do not give the reader the reference key, selection plan or any other folder. An absent or malformed reply stops the replay. Preserve and report any failures without substituting a new guess.

```sh
uv run --no-sync python -m scripts.field_study replay PANEL
uv run --no-sync python -m scripts.field_study score PANEL
```

The [browser driver](../scripts/field-browser.mjs) uses the installed UI for each camera, checks inputs, reopens both ZIP groups per camera, imports the unchanged first replies in reverse order and downloads Check JSON. The [scorer](../scripts/field_score.py) checks the head boxes, replay and local exports, and produces `results.json` in the private panel folder. Keep that folder private. A separate collection can yield different model answers.

For a scored panel, run `uv run --no-sync python -m scripts.field_study compare-group PANEL`. This repeats the two methods and both cameras through the review grid in disposable libraries. The check compares each selected photo, marked box, first decision, generated guide and camera score with the original run. It hashes the private folder before and after to check that it stayed unchanged.

The [fallback analysis](camera-fallback.md) is a separate question. Run `python scripts/field_policy.py` with the standard library to recalculate it from joint counts. Adding `--panel PANEL` checks those counts against the original individual responses. A new set of responses can differ from this frozen record.

## Repeat the 156-photo shelf check

Run `uv run --no-sync python -m scripts.confirm_score` for a public recalculation of the [second-reader comparison](confirmation.md). It uses the published joint frequencies and participant counts to score cells, rows and the whole bay. No source images or weights are needed for this step.

For a new run, read the [frozen plan](confirmation-protocol.md) and data handling notes below. Use the same bench environment, detector, Intel model and production UI as for the 78-photo check. The two studies share people but no image bytes. In a separate working copy, run the following commands, substituting the new private directory printed by extract for `PANEL`.

```sh
uv run --no-sync python -m scripts.field_study fetch
uv run --no-sync python -m scripts.confirmation extract
uv run --no-sync python -m scripts.confirmation prepare PANEL
```

Preparation locks the instructed targets and records one head decision per picture. It exports marked guides only for pictures with one valid detection. Give each independent reader only one numbered `readers/pNNN` folder with `guide.png` and `task.txt`. Ask it to follow the prompt on that guide and return its answer as UTF-8 `answer.json` in the same folder. Keep the first response. The folder number gives the shuffled position. Keep the key, other responses, model predictions and original dataset out of the reader's context. The driver stops on an absent or malformed response. Report any such failure separately and preserve the attempt. All 147 first replies in the archived run parsed.

```sh
uv run --no-sync python -m scripts.confirmation paired PANEL
uv run --no-sync python -m scripts.confirmation score PANEL
uv run --no-sync python -m scripts.confirmation compare PANEL
```

`paired` reruns detection to verify the original decisions, verifies guide bytes, imports replies in reverse order and requests local estimates on the same inputs through the installed app. It saves first reports once. `score` checks the exports against the individual answers and writes a private `results.json`. `compare` repeats the browser workflow in disposable storage and checks all four reports against the originals without replacing them. Preserve the browser version for byte comparisons. New readers and different inference hardware may give different results. File checks can detect changes but cannot establish who supplied a reply. Do not distribute the panel folder.

## Before reproducing the retail studies

Use only datasets you are authorized to process. Keep the private `.local/` tree out of shared folders and distributions. It may contain identifiable people, annotations, coordinates and per-frame predictions. The published choice lists omit source identifiers but can be realigned with the original datasets.

**Scoring commands write to `docs/`.** Keep the published reports for comparison. Use a separate working copy for new measurements. The pinned downloads verify sizes and hashes. Preserve failed checks and investigate differences in inputs, versions or numeric precision. New runs can change timings and borderline decisions. The [archive checks](../scripts/archives.py) guard the recorded answer order.

## GOO-Real photographs

The [local benchmark](benchmark.md) downloads about 984 MB across two Parquet files. It uses 569 development images and 512 participant-disjoint test images. The optional 96-image development check and Intel comparison share a pilot cache. Run the comparison only after CPU development inference and Intel setup.

```sh
uv run --no-sync python -m scripts.benchmark_gaze --development --threads 3
uv run --no-sync python -m scripts.benchmark_gaze --compare-intel
```

For a fresh CPU test run, use the following command.

```sh
uv run --no-sync python -m scripts.benchmark_gaze --threads 3
```

The benchmark replaces `.local/bench/test.jsonl` and writes `.local/bench/gaze-results.json`. Compare against [gaze-results.json](gaze-results.json). Use `--output docs/gaze-results.json` on the run intended to update the app. The development and Intel pilots write `development.jsonl` and `intel.jsonl` under the same cache.

With a complete `test.jsonl`, the next three steps work offline without opening photos or running models.

```sh
uv run --no-sync python -m scripts.paired score
uv run --no-sync python -m scripts.extension score
uv run --no-sync python -m scripts.diagnostics
```

These rebuild [pilot results](paired-results.json), [extension and combined results](full-comparison.json), and [diagnostics](diagnostics.json). The [paired protocol](paired-protocol.md) uses 60 first readings and 452 complementary readings. The reverse-order repeat measures consistency only. Diagnostics checks a digest of the aligned labels and both methods’ decisions. Changed predictions belong to a separate experiment.

### Photo survey and matched groups

For the [app handoff](survey-results.md), `scripts.audit_release` checks the pinned decisions, original pilot matrices, per-camera totals, shared answers, sorted participant differences and two paired intervals. It also replays all 40,000 [matched splits](comparison-protocol.md) from aggregate transition counts and verifies the exact distribution of whole-bay gaps. No source photographs are required for those checks. A checksum detects a change from the reviewed archive. It cannot authenticate a model or a reference annotation.

With the verified test shard and `test.jsonl` from the preceding section, use a fresh working copy to regenerate results from the original references and pilot order.

```sh
uv run --no-sync python -m scripts.survey_study score
uv run --no-sync python -m scripts.comparison_control --build
```

The second command also checks distinct file and decoded-pixel hashes for all 512 pictures. It replaces `docs/comparison-control.json`. Omit `--build` for the offline check. The first rewrites `docs/survey-results.json` from the archived choices. Both outputs are compared with frozen digests. Use a separate analysis for any new responses.

To collect an independent repeat, use the [original protocol](survey-protocol.md) and confirmed rights to process the source material. This requires the browser dependencies, the Intel configuration described above and a reader authorized to see each picture. Set `SIGHTLINE_DEVICE=intel-gpu` for the local command.

```sh
uv run --no-sync python -m scripts.survey_study prepare
uv run --no-sync python -m scripts.survey_study local
```

The first command passes the images through the app's browser entry point and installed guide generator in a fresh private folder under `.local/readers/survey`. Each reader gets one `pNN/guide.png` and its `task.txt` in an isolated context. Save its first unedited response as UTF-8 `answer.json` beside those two files. Give no other reader access to that directory. Use `uv run --no-sync python -m scripts.survey_study collect` on the complete set. It validates the marks and checks, then writes a new `survey-choices.json` inside the private folder. It leaves the archived decisions alone. The browser version, JPEG encoder and installed dependencies can affect input digests.

### Two rows and head placement

The [row experiment](rows-results.md) compares a new question about two rows with grouping the six-cell responses by row. The release audit verifies the saved choices and paired results without reading any retail images. To recompute the reference assignments from the verified test data and the pinned responses, use `uv run --no-sync python -m scripts.rows_study score` in a separate copy.

For a new collection, first prepare the normalized photos using `scripts.survey_study prepare` as above. Keep that survey folder. The row command reads it and adds the twelve synthetic stills. Use the prepared Intel environment with `SIGHTLINE_DEVICE=intel-gpu`.

```sh
uv run --no-sync python -m scripts.rows_study prepare
uv run --no-sync python -m scripts.rows_study local
```

Follow the [frozen row protocol](rows-protocol.md) for 72 new first responses in the private row folders. Run `uv run --no-sync python -m scripts.rows_study collect` after all replies exist. The new choices stay in that private directory. The public scorer still reads the archived run.

The [placement study](placement.md) uses the same normalized six-cell photographs, twelve synthetic stills and a verified local detector. Run `uv run --no-sync python -m scripts.placement_study` in the Intel environment to replay the 72 comparisons. It checks all non-timing results and leaves the published records alone.

## Retail Gaze sequences

Follow the [source and alignment checks](retail-sequences.md). Preparation downloads about 784 MB and needs about 1.6 GB including extracted JPEGs. The next command uses only those local files and the original optical-flow tracker.

```sh
uv run --no-sync python -m scripts.retail_sequences --prepare
uv run --no-sync python -m scripts.retail_sequences
```

The private index `.local/retail/heads.json` excludes gaze targets. Keep the archive and source JSON files for scoring. Compare `.local/retail/retail-sequences.json` against the [recorded result](retail-sequences.json). Use `--output docs/retail-sequences.json` on the evaluation command to replace it. The optional `--audit-videos` mode downloads about 45 MB and prints the separate video alignment check. The sequence evaluation uses original JPEG order.

After CPU model setup, evaluate [detector tracking](detection.md) on the same 42 sessions.

```sh
uv run --no-sync python -m scripts.check_detector detect
uv run --no-sync python -m scripts.check_detector score
```

The detector reuses matching per-session caches in `.local/detection/`. The second command replays them and writes [detector-results.json](detector-results.json). The overlap test scores 3,880 labelled head boxes after initialization.

### Target transfer and the device check

**The recorded gaze pipeline uses Intel GPU inference throughout this section.** CPU and Intel refer to the two detector backends. With Intel setup complete, run the following steps in order. Start with the prepared sources and CPU detections above.

```sh
uv run --no-sync python -m scripts.cross_store local
uv run --no-sync python -m scripts.cross_store score
uv run --no-sync python -m scripts.detector_transfer predict
uv run --no-sync python -m scripts.detector_transfer score
uv run --no-sync python -m scripts.sequence_diagnostics
uv run --no-sync python -m scripts.check_detector intel
uv run --no-sync python -m scripts.detector_transfer intel
uv run --no-sync python -m scripts.detector_transfer compare-devices
```

| Private inputs for offline rescoring | Command after `python -m` | Public output |
| --- | --- | --- |
| `.local/transfer/local.jsonl` with flow and supplied-head control | `scripts.cross_store score` | [cross-store.json](cross-store.json) |
| Same file plus `detector.jsonl` | `scripts.detector_transfer score` | [detected-gaze.json](detected-gaze.json) |
| `detector.jsonl`, `detector-intel.jsonl` and both detector caches, including `.local/detection/intel-gpu/` | `scripts.detector_transfer compare-devices` | [detector-intel.json](detector-intel.json) |

All three scoring steps also use the prepared Retail Gaze sources and [frozen camera polygons](sequence-cameras.json). They need no GPU with complete caches. In the [sequence protocol](sequence-protocol.md), 16 positions per session give 672 samples. Keep the 93 unlabelled samples in the audit and score 579. The [follow-up](transfer-results.md) compares 402 shared answers. Detector inference can change coverage as well as accuracy.

## Inspect or repeat blind inputs

The shipped Astra choices came from isolated Codex readers. The saved decisions support repeatable scoring. A fresh reading can differ and carries no native API receipt. Recreating inputs is optional. It requires the original verified test shard or prepared sequences.

```sh
uv run --no-sync python -m scripts.paired prepare
uv run --no-sync python -m scripts.extension prepare
uv run --no-sync python -m scripts.cross_store prepare
```

Each command prints a fresh `.local/readers/<study>/inputs-…` path. Share only the designated task and marked inputs with an authorized reader. Keep responses separate. Use `scripts.cross_store opening` to inspect first-frame contact sheets locally without changing any grids.

The pilot has no collector. Keep its first pass and repeat separate. `scripts.extension collect` reads `group1/picks.json` through `group8/picks.json`, each with a `picks` array. `scripts.cross_store collect` reads seven `blockN/answers.json` files, each mapping `view1` through `view6` to arrays. Both use their study’s `latest.txt` pointer and write `new-choices.json` under that input directory. The released scorers continue to read the three archived choices in `docs/`.

## Repeat the synthetic experiments

The [first animation](scene.md), [pupil revision](revision.md), [steady-head case](subtle.md) and [single-picture selection](stills-protocol.md) have separate protocols. Use `uv run --no-sync python -m scripts.render_check` to score the saved head tracks and verify the two versions against their film hashes. Run [the QR trials](markers.md) and [spatial checks](spatial.md) independently of gaze inference.

To repeat a reading, use a separate directory. The example below creates a scratch copy from a shipped movie. Use a fresh directory each time. Follow the same steps for `demo/rotation` and `demo/subtle` with their own scratch folders. PowerShell commands are shown.

```powershell
New-Item -ItemType Directory -Path .local/repeat/demo
Copy-Item -LiteralPath demo/scene.mp4,demo/scene.json,demo/empty.webp -Destination .local/repeat/demo
uv run --no-sync python -m scripts.prepare_demo --folder .local/repeat/demo --frames .local/repeat/images --handoff .local/repeat/video
Copy-Item -LiteralPath .local/repeat/demo/scene.mp4 -Destination .local/repeat/video/clip.mp4
```

The frame reader gets only `images`, including the 4 fps JPEG archive, guide and prompt. The video reader gets only `video`. Keep them independent. Readers see the sampled times and the marked image, never the target list or previous answers. The two 20-second films each need 40 decisions and the ten-second film needs 20. Put each original answer in the corresponding `answers.json`. For a manual import use `--manual path/to/answers.json`. Reserve the named Codex flags for an actual isolated reading in the same model environment. The video reader also records `readings.json` with metadata, requested windows, resolution and the exact image timestamps returned by the plugin. [The importer](../scripts/video_review.py) verifies full 4 fps coverage, including the decision midpoints. This is a reader log and has no independent provider signature.

```sh
uv run --no-sync python -m scripts.prepare_demo --folder .local/repeat/demo --local --detector
uv run --no-sync python -m scripts.prepare_demo --folder .local/repeat/demo --codex .local/repeat/images/answers.json --codex-video .local/repeat/video/answers.json
```

The first command requires local gaze and detector weights. The second requires the fresh responses and video log. Both preserve other runs that match this exact media and layout. The release audit separately rechecks the packaged inputs against the archived replies.

For single pictures, obtain the projected head file with the [calibrated rig check](revision.md). The first command below prints a separate input directory for every picture. Give only its prompt and marked PNG to a fresh reader. Put the first reply in the same directory as `answer.json` before collection. Collection runs the local model on the unmarked JPEG. Use the original environment for a like-for-like comparison. The shipped examples can be verified without new inference using the final two commands.

```sh
uv run --no-sync python -m scripts.photo_examples prepare --root .local/repeat/demo --study demo --boxes .local/art-v2/head_truth.json
uv run --no-sync python -m scripts.photo_examples collect --root .local/repeat/demo --study demo
uv run --no-sync python -m scripts.photo_examples verify --study demo
uv run --no-sync python -m scripts.photo_examples verify --study subtle
```

## Package a reviewed build

For new media, follow the [scene](scene.md), [corrected rig](revision.md), [steady-head film](subtle.md) and [still protocol](stills-protocol.md). Keep each run attached to the exact film, layout and inputs it used. The [camera checks](spatial.md) and [independent GLB validation](glb.md#verify-the-file) cover the spatial export.

After any changes to measurements or media, repeat the release audit and rebuild the UI and standalone file.

```sh
uv run --no-sync python -m scripts.audit_release
pnpm build
uv run --no-sync python -m scripts.showcase
node scripts/check-showcase.mjs
node scripts/check-spatial.mjs
node scripts/check-portable-photos.mjs
node scripts/check-sample.mjs
node scripts/check-comparison.mjs
node scripts/check-survey.mjs
node scripts/check-glb.mjs
uv run --no-sync python -m scripts.package --only local
```

The standalone builder uses a temporary library and embeds synthetic media and research results. The browser checks open `release/Sightline.html` with network access disabled. The application archive `release/Sightline-local.zip` includes source and a fresh production UI. The packager uses the installed Node dependencies and a temporary output directory so an older `dist/` cannot supply stale study data. Keep the earlier `pnpm build` step for TypeScript checks.

The [static preview](site.md) uses the same snapshot and creates a separate ZIP for HTTPS hosting. Run `uv run --no-sync python -m scripts.site`, then `node scripts/check-site.mjs` to verify the archived site under a nested path on loopback.

The [brief builder](../scripts/brief.py) uses a separate script environment and the installed UI fonts.

```sh
uv run --no-project --script scripts/brief.py
```

To prepare the personal walkthrough for an interview, also run the two commands below. These use the original film frames and measurements. The [guide builder](../scripts/encounter_guide.py) writes an eleven-page PDF with bookmarks to `output/pdf/Sightline-walkthrough.pdf`. It includes the real reach comparison and presentation notes and stays separate from the reviewer ZIP.

```sh
uv run --no-sync python -B -m scripts.tour_frames --encounters
uv run --no-project --script scripts/encounter_guide.py
```

To record the current shopper walkthrough, build the production UI and standalone HTML first. The [recorder](../scripts/encounter-tour.mjs) drives the offline demo. It reads the script-verified films and the unconnected Analyze screenshot from the isolated browser tests. The recorder never contacts a private server. The [renderer](../scripts/tour-render.mjs) checks the HTML digest and uses the [captions](../scripts/encounter-story.mjs) and PyAV in the project environment. Set `SIGHTLINE_PYTHON` to an alternate project interpreter if needed.

```sh
node scripts/encounter-tour.mjs
node scripts/tour-render.mjs --encounters --preview
node scripts/tour-render.mjs --encounters --smoke
node scripts/tour-render.mjs --encounters
```

Inspect the stills in `.local/encounter-tour/proof` for crops and legibility. The smoke check encodes the first and last frames of each scene. The full run decodes the film and checks all presentation times. Its captions and chapter boundaries are in `.local/encounter-tour/captions.json`. Film A plays in full at 24 fps. The two final reaches play side by side at the original speed. Each of the last 72 source frames per film appears twice on the 24 fps output timeline. The video includes aggregate results from separate real recordings without including their footage.

The full render writes `release/Sightline-tour.mp4` and its timestamped transcript, `release/Sightline-tour.txt`. Once the brief, film and transcript are ready, run `uv run --no-sync python -m scripts.package`. It builds and verifies the reviewer, application and static site archives and writes checksums to `release/SHA256SUMS.txt`. Each archive has an internal file manifest.

### Try a clean installation

Run `uv run --no-sync python -m scripts.verify_package` on your own freshly generated application ZIP. This test extracts the app under a path containing spaces, removes estimator settings and keys from the child environment, installs only the locked runtime packages and starts a private test server. It uses the uv cache by default. Pass `--allow-downloads` to permit dependency downloads when running on a fresh machine.

The test runs the archive audit, rescoring and pilot rehearsal. It checks the served assets, a partial video request, benchmark data, three sample studies, an empty report library, WebAssembly and the database lock after shutdown. It uses a temporary folder, a dedicated port and an empty model folder. The Windows launcher has separate tests in the main Python suite. First-time network installation depends on the target machine and its network.

For an independent source check, add `--source`. After the runtime test this installs the locked Python development group and pnpm dependencies inside the extracted folder. It runs the same non-browser checks as `pnpm verify --no-browser` and compares every file in the new production UI with the version in the ZIP. Use the same toolchain and platform for byte comparisons. Both package caches must be populated for offline use. The full `pnpm verify` command also exercises the browser and GLB checks. It writes an isolated preview, timings, screenshots and evidence under `.local/verification` without replacing the distributed HTML.
