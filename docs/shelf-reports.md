# Shelf reports

A shelf report answers how much time the selected analyses assigned to each zone, away from the shelf, or to an unknown target. It can cover one clip or up to 100 distinct recordings of the same fixed view. Building the report uses completed results on this computer and makes no model requests.

## Make a report

1. Start the installed app with **Start Sightline.cmd** on Windows. In a prepared source checkout with the web UI built, run `python -m sightline --open` in the project environment.
2. Choose a completed analysis in **Workspace → Export → Shelf report**. The first preview covers just that run. The synthetic samples are useful for trying the report without uploading anything. Each synthetic sample stays separate.
3. To include another recording, use **New analysis → Reuse shelf grid** during setup. Keep the camera, shelf and zone assignments unchanged. Mark the head in the new clip separately and run the same estimator with the same settings.
4. Return to the shelf report and select the recordings to include. Check the footage for overlapping time periods and changes to the view before confirming the selection. Identical normalized files are excluded automatically. Different encodings, edits or overlapping excerpts can still represent the same event.
5. Choose **Totals JSON** for a file containing the summary, or enter a short name and choose **Save report** for a local snapshot. Reopen it under **Library → Saved shelf reports**. The portable demo supports viewing and downloading its precomputed totals.

If a label edit in another tab changes the totals before saving, choose **Refresh totals**, check the new scores and reconfirm any combined clips. If a connection drops during saving, keep this dialog open and try again with the same name and clips. The app checks whether that save already succeeded. Opening a new dialog starts a separate save, so check the Library first if you closed the original.

## How to read the numbers

Each observation contributes the actual length of its window, including a shorter final window. For example, a 1.25-second clip with two zone assignments followed by an off-shelf assignment contributes one second on the shelf and 0.25 seconds away. A longer clip contributes more time. Shares use the combined duration, including unknown time.

- Zone durations sum to `on_shelf_ms`. Adding `off_ms` and `unknown_ms` gives `duration_ms`. Unknown time stays unassigned.
- A zone's clip count includes each recording with any time assigned there once. One recording may contribute to multiple zones. These counts cannot establish how many different people appeared or what they intended to buy.
- Review counts use samples. A zone or an explicit off-shelf reference counts as `scored`. Missing and unknown references are excluded. An estimate other than unknown on a scored sample counts as `answered`. An exact match counts as `correct`. Coverage is answered divided by scored. Accuracy is correct divided by answered. A zero denominator leaves the corresponding measure undefined.
- `scorable_ms` measures the time with a clear reference. A zone's `scored_ms` counts time assigned to that zone during scorable windows, including wrong assignments. `unscored_shelf_ms` is shelf time assigned during all other windows. It equals `on_shelf_ms` minus the sum of the zone `scored_ms` values. A perfect score can still leave some of the full-clip heatmap unchecked. An older snapshot may lack this breakdown.
- Pasted JSON has the source `manual`. Its provider and frame coverage are unverified, even when the file was prepared using the supplied prompt. Only bundled frame or video reviews with the matching provenance markers carry the source `codex`.

## Could the ranking change?

When time is unresolved and at least one zone received a look, expand the ranking below the summary. Each solid bar represents a current total. The striped segment gives **all unknown time to one other zone**. Select a zone to test it. The heading always describes the strongest challenge to the current lead.

In the *Chilled drinks* video review A2 leads with 5.5 seconds. B2 could rise from 3.5 to 7.5 if it received all four unknown seconds. A1 would still trail at 5.0. Existing assignments, including off-shelf time, stay fixed. This is a worst case for missing evidence. An incorrect accepted estimate could also change the leader. No reassignment enters playback, saved reports or downloads.

## Matching and retention

The picker shows the latest compatible completed run for each other normalized clip. It matches the source, model, version and recorded estimator settings, including local weights, inference backend, device, sampling interval, rejection threshold and resolved hosted model when available. It also checks the grid dimensions, exact normalized shelf corners and zone names. Names ignore case, repeated whitespace and Unicode composition differences. The selected run supplies the displayed spelling. The frame aspect check allows two pixels of rounding at the smaller frame size.

Save recalculates totals from the current studies and review labels in a single database transaction. The installed app includes a random save ID and the preview revision supplied by the server. A first save must match that preview. A matching retry returns the committed snapshot, even after label edits or removal of a source study. Older local clients that omit both fields still request a fresh snapshot on every submission.

The stored row contains a report ID, save time, title and summary. The summary includes estimator identity, grid dimensions, zone IDs and names, the synthetic flag and totals. It excludes source IDs and titles, filenames, hashes, camera geometry, head boxes, interval evidence, individual labels and provider request details. Use report and zone names without personal information. Small groups, especially one clip, can still reveal individual behavior.

Saving leaves the source studies and media in place. Review any evidence you need before removing studies separately. A shared clip remains in the library until its last study is removed. **Delete report** removes that saved snapshot alone. Downloaded files remain wherever you saved them.

## Verify offline

With the development dependencies installed, run `python -m pytest -q tests/test_shelf_reports.py` from the project root. The tests use disposable local libraries, including manual imports, duplicate files, mismatched grids, synthetic samples, review changes and a restart after deleting a test study.
