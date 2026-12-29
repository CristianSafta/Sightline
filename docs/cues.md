# Run a 20-second shelf trial

The [cue runner](../scripts/cues.py) gives an operator eight timed instructions on a second screen. Open the generated HTML file directly. It works offline without the Sightline server, cameras, microphones or model calls. A schedule describes intended targets. Eye fixation requires independent measurement.

## Rehearse without a volunteer

Open `Sightline-practice.html` in the review package, or run this in the repository root with Python 3.12. The generator uses the standard library and refuses to replace an existing file.

```sh
python -m scripts.cues --output .local/cues-practice.html
```

1. Open the file in Chrome. Select **Start countdown**. After three seconds, **Start · Move** marks zero. Call the large target as it appears. **Away** means the designated spot outside the bay. The smaller text previews the next call.
2. Watch eight moves of 0.5 seconds, each followed by a two-second hold. **Esc** or **Stop & discard** cancels this attempt. Hiding the tab or stalling the clock for more than 125 ms also discards the timing.
3. At **End**, simulate a missed first half-second. Choose **Held** for each row, then select the first window at **0.5 s** to mark it **Unknown**. Expect nine unknown windows including the eight moves. Confirm the rehearsal and select **Download reference**. This file carries the `practice` cohort and cannot count as volunteer evidence.

The browser keeps work in the current tab until you download it. Reloading clears the review. **Next clip** advances after a download. The three practice clips cover a free head turn, a steady head and a brief obstruction.

## Prepare the two groups

Follow the [one-bay pilot](pilot.md) before inviting anyone. Keep the development volunteers and the held-out group separate. Use one private code per adult across all three clips and keep the withdrawal key elsewhere. Freeze the recording setup, decision rules and schedule before evaluation.

```sh
python -m scripts.cues --cohort development --output .local/cues-development.html
python -m scripts.cues --cohort held-out --output .local/cues-held-out.html
```

| Group       | Codes               | Planned clips | Time on the clock |
| ----------- | ------------------- | ------------- | ----------------- |
| Development | `d01` through `d06` | 18            | 6 minutes         |
| Held out    | `p01` through `p30` | 90            | 30 minutes        |

Save the generated file and seed privately. The default seed is `261225`. Use `--seed` with an integer from 0 through 2147483647 for a different plan. The cohort and seed reproduce the ordered clips with `scripts.cues.schedule(cohort, seed)`. The HTML embeds the same plan as JSON in the `plan` element.

Each block of six people gets every ordering of the three conditions once. For each condition, every shelf zone gets six holds per block. Each person visits all six zones across their clips, with a different leading zone in each. A clip visits four or five zones and has one off-bay hold in each half. Repeated visits are separated by another target. These are planned counts. Missed instructions and exclusions change the observed balance.

## Run a consented clip

1. Map A1–A3 to the top row from left to right and B1–B3 to the bottom row. Rehearse the codes and a fixed off-bay target before recording. In the obstruction condition, agree on a short sideways step and a brief obstruction at cue four. Resume at cue five.
2. Select the assigned code and follow the numbered clips in order. Keep the screen out of the volunteer’s sight and the camera frame, including reflections. Call the targets yourself or test the optional voice, offered only when the browser reports a local English voice. Check cue delivery independently. Speech and head movement can lag the visual clock.
3. Establish a synchronization method during development. For example, a separate operator-side view can capture the timer beside the camera’s running timecode without filming the volunteer. Start the independent recording before the countdown. Confirm opt-in, the ability to withdraw, an empty aisle and the synchronization setup for each clip. Stop both the runner and the external recording on withdrawal. Log failed attempts privately.
4. Stop recording at **End**. Locate the first **Start · Move** in the synchronized timeline. Trim exactly 20 seconds from there and check alignment at both ends. Exclude a clip if timing cannot be recovered. Remove instruction audio, timing overlays and identifying metadata. Use an opaque media filename. Keep schedules, reference files, participant codes and sync material out of every model input.
5. Before inspecting predictions, review the trim in a separate player. Choose **Held** only for supported windows. Mark late, missed, obstructed or ambiguous intervals **Unknown** when adherence cannot be verified. A row action sets all four half-seconds. Select individual windows to adjust them. Changing a label resets confirmation.
6. For the preselected double-reviewed subset, secure the first download privately, then choose **New review** before handing over the screen. This clears the labels and keeps the timing. Save both independent reviews separately. A disagreement excludes that hold window from scoring.

## Import before running a model

1. In the installed app, create a fresh study with the trimmed 20-second clip and a 2 × 3 grid. Use **Review before running** in the first analysis dialog, or close it and choose **Review labels**. Timed imports are available only for a new uploaded study before its first saved label or first attempted run. The app rejects practice files and bundled films.
2. Choose **Load timed review** and select one file. For a double review, select both files at once. Use two independent reviews of one attempt. The app checks that their code, schedule, condition and recorded cue times agree. It cannot prove independence or establish which recording goes with the files.
3. Compare the preview code, clip order, condition, orientation and times against the private recording log. Inspect any disputed half-seconds using the linked times. The eight movement windows, every disagreement and every window marked unknown stay unknown. You can exclude more windows. **Undo** restores a previous choice and **Remove preview** returns to a blank manual review.
4. Confirm after the last edit and choose **Save labels**. Sightline validates the files again and checks eligibility inside the database transaction. Removing a previous run does not restore eligibility. If you later edit saved labels, the app keeps the import revision visible. The paired pilot scorer requires an unchanged held-out review.

The preview sends the two files only to the local server, with an 8 KiB limit per file in the browser. The saved record contains the 40 labels, the cohort and condition, the review count, aggregate agreement and exclusion counts, and the revision. It contains no participant code, random seed, source filenames, timer traces or unabridged schedule. A short, distinctive cue order can still disclose which trial produced it. Treat the labels and Complete JSON exports as private. Manage original review files separately.

Agreement counts only the 32 half-second hold windows. For example, agreement on 29 targets and one unknown with two disputes gives 30/32. This is raw agreement about adherence to instructions. It does not validate the eye position measurement.

## Read the local reference

The `sightline-cues/1` JSON includes the cohort, code, one-based clip order, condition, seed and 2 × 3 grid. The eight `targets` use shelf codes or `off`. The 40 `reference` entries cover 500 ms each from time zero. Every fifth entry starting at index zero is a move, always `unknown`. Each other entry is its intended target or `unknown`. Keep failed clips in the trial log even if no windows are scorable.

`cue_ms`, `hold_ms` and `end_ms` record browser updates relative to the first Start frame, rounded to milliseconds. The review shows those onsets beside the nominal windows. These values cannot verify physical screen latency, spoken timing, video identity or reviewer independence. Check the clip and code together before using the labels.

Run `python -m pytest tests/test_cues.py` to check balance and reproducibility. With the project’s Playwright dependency and Chrome installed, `node scripts/check-cues.mjs` checks the offline screens, keyboard operation, simulated interruptions and one real-time practice download under `.local/`. It creates no volunteer references.
