# Photo surveys

A survey counts apparent looks in **1–100 distinct photos** from one fixed camera. Each analyzed photo contributes exactly one observation. An assigned zone counts toward **On shelf**. A clear look elsewhere counts as **Outside bay**. Missing or ambiguous evidence counts as **Unknown**. All three shares use the full number of analyzed photos as their denominator.

For example, 3 shelf assignments, 1 look away and 1 unclear view yield 60% on shelf, 20% outside the bay and 20% unknown. These are counts of pictures. A person may appear in several pictures. Stills cannot establish dwell time, unique visitors, fixation or purchase intent.

## Try it on the included pictures

Open the standalone file or choose **Explore 8 photos** in the installed app. The first set uses the marked guides from an [installed survey](batch.md). Four upper-row calls, one look away and three unknowns came back from eight separate Astra readers in Codex. Select picture 4. The target was lower, but the reader withheld its answer. Switch to **Astra · reference rows**. That reader called it upper. **Inspect SQLite run** gives the input hashes, replies and database checks for the first method.

To run the import yourself, choose **Replay Astra QR batch → Load saved replies → Import 8 answers**. Select **Upper row** to see all four contributing pictures. Download **Counts JSON**, choose **Done**, then **Open counts**. The downloaded file can reconstruct totals without the source photos. This exercise uses stored answers and fresh checks, with no paid call.

For research photos open **Photos**. The first view counts 512 staged GOO-Real photos. Select a cell and switch between estimates and instructed targets. The first direction shows false assignments. The second shows missed targets. Switch to **60 · Benchmark** and **60 · Photo survey** to compare readings of the same photos, then choose a camera or model. [Read the transfer results](survey-results.md). **Study matrix JSON** downloads the selected counts and error matrix for analysis. It contains neither an observation period nor a reusable grid.

Open **Photos** and choose **Try a blind read**. Make a call from a single picture before revealing the scripted target and three recorded estimates. **Watch at** opens the same moment in the video. Switch between **Head turns** and **Steady head** to see how hard a four-way choice can become when a pupil moves less than a pixel. The source is entirely synthetic. The [selection and reading protocol](stills-protocol.md) explains why the comparison is descriptive.

After revealing a photo, **Compare two rows** uses a separate recorded reading with a simpler grid. Switch between the two saved answers and choose **Show a miss**. Scroll down to see the [paired row experiment](rows-results.md) on real photographs. **See how Astra did on 60 retail photos** in the original reveal opens the six-cell app comparison. Retail photo filters, selected cell and trace direction are part of the local link. Your own pictures and their marks never enter that link.

## Practice offline in Sightline.html

These steps also work in the installed app. The installed edition can run Gaze-LLE locally on the synthetic sample when the model is available. Choose it under **Estimator** after **Mark shopper**. The practice path has no paid option, comparison setup or library save.

1. Open **Photos → New photo survey → Try a sample photo**. The synthetic picture already has a shelf grid and head box. Choose **Two rows** for a simpler question, or keep **Six cells**. Choose **Mark shopper**, inspect the marks and check the confirmation box.
2. Choose **Prepare guide → Fill example answer → Import answer**. The example uses the saved choice for that still and a fresh browser check. If you move a mark, use **Shelf corners → Restore sample marks** to make the example available again.
3. Inspect the displayed choice. With the original marks the row answer is upper and the six-cell answer is unknown. The scripted target and the saved video reading both put this moment at A3 at 00:00.25. Choose **Review counts → Counts JSON**. The export identifies the practice exercise and method. This replay makes no model call.

For your own photos, use the file picker or drop a set into the dialog. Confirm permission, mark a shelf and one head, and choose **Prepare guide**. Use **Download marked photo** and **Copy prompt**. If your browser blocks clipboard access, the text is selected so you can copy it yourself. Give both to an approved vision model only if sharing is permitted. Paste its JSON reply and choose **Import answer**. Repeat for each picture you wish to count.

The standalone HTML has no local model, cloud connection or database. The survey exists only in the open page. Download totals before closing it. Downloads, clipboard contents and copies shared elsewhere can still exist after you close the page.

Both builds use the same choices and prompt template. The browser draws marks on canvas and checks the resized JPEG, its dimensions, the grid, head and protocol version. This also applies to the practice photo. The installed server draws marks with OpenCV and checks decoded pixels. Their check values differ. Generate the guide and import the answer in the same build. Anyone can copy the check from a prompt. It catches mismatches and cannot authenticate the provider.

## Review heads together

In the installed app, prepare the [local detector](gaze.md) and select at least two photos. Confirm local analysis, check the shelf, choose **Mark shopper**, then select **Gaze-LLE · local** or **Import JSON**. For a camera check, choose the estimator before **Lock targets**.

1. Select **Review heads locally**. The app processes one picture at a time. A thumbnail shows the marked grid and a close-up. A box you already drew takes priority over another detection. Draft answers, completed photos and queued guides stay in place.
2. Confirm each picture where the grid fits and the orange box contains the intended head. Click the card or focus it and press Space. Click again to undo. Enlarge a picture to adjust the box. If the detector returns several heads, choose the intended shopper yourself or leave the picture pending.
3. Choose **Queue guides** for a manual batch or **Run locally** for Gaze-LLE. The app reopens each selected photo and checks its pixels and size against the preview. If it stops, completed work stays in the session. A retry starts with the remaining confirmations. Go back to the photos to handle exceptions individually.

![Eight synthetic pictures with enlarged head crops and three confirmations](images/review-heads.png)

Pause and resume the scan at any point. If the detector cannot read a picture, mark it manually or leave it aside. A service outage pauses the scan for a retry. During estimation, **Stop after this photo** lets the current request finish. Keep the tab open. The thumbnails and unused confirmations disappear on leaving this review. A hand correction stays available even if you uncheck the picture for later.

**View draft** shows unfinished answers even after another photo has been counted. Choose **Go to photo** to finish an import. If the picture is now a duplicate or unavailable, you can still copy the text. Partial downloads exclude drafts. Import or explicitly discard each draft before switching methods or saving the final report. No group operation can make a paid request. Downloading a guide creates a separate, identifiable copy.

The [eight-photo comparison](batch.md) counted 10 review clicks for the group path and 25 for the single-photo path. Each workflow required all eight confirmations and produced identical guide and count files.

## Review a batch without an API key

Keep the original survey tab open until you have downloaded the counts or saved the survey. A ZIP contains marked pictures. A reply file contains choices. Neither can restore the survey on its own.

1. Choose **Photos → New photo survey**. Select 2–100 approved JPEG or PNG pictures of the same view. Check permission, set up the shelf once, then choose **Mark shopper**. In the installed app choose **Import JSON**.
2. Verify the grid and head on each picture. Confirm the marks and choose **Add to batch**. The app prepares one guide and advances to the next available picture. The first approved guide or estimate fixes the shelf and method. If a head needs correction, **Remove from batch**, change the box, confirm again and replace that guide. An old reply will fail if the marks have changed.
3. Choose **Open batch**, then **Download guides ZIP**. With over 20 waiting pictures, download each group separately. Give an approved reader one folder at a time, such as `p001` with `guide.png` and `task.txt`. The ZIP omits original filenames and product labels entered in the app. Faces, surroundings and text in the picture can still be visible. Get permission for the specific way you plan to share these files.
4. Return to the same batch. **Open replies** accepts individual UTF-8 `.json` files or one `.jsonl` file with one object per line. You can also paste one object per line and choose **Check replies**. Up to 100 answers fit in one submission, with a 256 KiB combined limit and 2,048 characters per reply. Files can arrive in any order. The check inside each answer identifies the guide.
5. Review the matches and choose **Import**. A malformed, duplicate, stale or unknown reply blocks the entire submission. A valid subset can be imported while other photos wait. **Clear batch** releases the remaining guides and keeps head boxes and previously imported estimates. Resolve or remove waiting guides before saving. No batch operation contacts a paid service.
6. Under **Review counts**, select a nonzero result to inspect the pictures behind it. Return to the survey to check a specific picture. **Counts JSON** preserves aggregate results. In **Photos → Open counts** you can view a saved counts file up to 32 KiB, including one without comparison times. Treat downloaded files as unverified. They contain no pictures to reopen.

## Run a survey in the installed app

1. Choose authorized JPEG or PNG photos up to 16 MiB each. Use the same camera, crop and shelf layout. The browser rotates and resizes each picture, then encodes a fresh JPEG. Both normalized dimensions must be 96–1280 pixels and must match across the survey.
2. Mark the shelf corners and check the grid. Use non-personal zone names. The first approved batch guide or estimate fixes the shared shelf and method. Check the orange head box separately for every photo.
3. Choose one method below. Inspect each assignment. Remove an estimate to correct the head box. A new paid request requires its own approval.
4. **Next unanalysed** skips duplicates, incompatible sizes and unreadable images once those problems are known. Switching photos keeps a pasted draft in the browser. Regenerate the guide when returning to confirm that the answer still fits. Removing a counted estimate can make a previous duplicate eligible again.
5. Review counts. Unanalyzed pictures are excluded. Save the survey with a non-personal title to keep totals in the local library, or download counts as JSON. Save before closing the survey or restarting the server.

If the browser loses a save response, retry **Save survey** without changing the survey or title. The same tab can recover the original report while the server is running. After a restart check the library first. A new survey or a changed submission can create another report.

If the installed [local detector](gaze.md) is ready, **Suggest head locally** offers a starting box on the current photo. It uses the unmarked pixels and makes no cloud request. Inspect the enlarged crop. Use **Undo suggestion** to restore the old box before editing, or draw a better one. A missing, invalid or ambiguous detection leaves the box in place. Check the shelf and the shopper again after a change. On 60 staged retail photos, 57 suggestions overlapped the annotated head by more than half of their combined area, two fell short and one photo had multiple heads. [Inspect the placement study](placement.md).

![A suggested head box and crop on the first synthetic photo](images/suggested.png)

| Method | What happens |
| --- | --- |
| Gaze-LLE | The [local model](gaze.md) receives the original normalized pixels and the marked head directly. No tracking is involved. Its score combines the peak heatmap value and in-frame signal. The score is uncalibrated. Head overlap, an in-frame signal below 0.5 or a score below 0.14 gives an unknown result. |
| Import JSON | Prepare a guide and prompt locally. Share them only with an approved recipient. Paste one JSON object with the matching check and choice. Sightline labels the result unverified because anyone with the prompt can copy its check. |
| Astra API | Each approved photo sends one high-detail marked PNG and fixed instructions to OpenAI through the Responses API. The server needs `OPENAI_API_KEY`. The request sets `store=false`, requests strict JSON and uses no tools, Files API or automatic retry. A failed or interrupted request can still incur charges. Check usage before resubmitting. |

**The guide can show faces, bystanders and readable text.** Operator-entered names and titles are excluded from guides and prompts. Any downloaded guide or copy shared with a service is outside the local library. The [Astra notes](astra.md) describe provider data controls and the usage-based cost estimate.

## Check this camera

Before using a heatmap to move stock, try the proposed camera position with volunteers who know the task. Ask each person to look at specific products, including items outside the marked bay. Keep the instructions out of view. Record which target was requested in each picture, including transitions and missing labels. Use separate people for a repeat after adjusting the camera or prompt. The requested target cannot establish fixation.

**Try the report now.** In the eight-photo demo, choose **Replay Astra QR batch → Load saved replies → Import 8 answers → Check against scripted targets**. In the table, select **1** in the lower row under **Unknown**. This shows photo 4. None of the four upper assignments recovered the lower target.

Back on the dashboard, choose **Check 78 retail photos**. The [two-camera study](camera-results.md) used this workflow with detected heads and a separate group of participants. Switch between views to see how the same number of lower-row assignments can hide different mistakes.

![Camera check showing the lower shelf target that the model left unanswered](images/camera-check.png)

1. Open **New photo survey** and select the volunteer pictures. Choose **Check this camera**, confirm permission and select **Set up check**. Keep field measurements and control photos in separate sets.
2. Place the corners and choose rows and columns. With a prepared **Grid JSON**, choose **Open grid → Apply grid**. This file contains dimensions, four corners and grid size. The normalized image dimensions must match. Applying it clears zone names. Visually check that the shelf still lines up and give each zone a non-personal name if useful.
3. Choose **Enter targets**. Enter each instruction from the separate record, or paste codes such as `A1 B1 off unknown` in the displayed file order. Use **Apply codes** before checking them. Choose **Unscored** (`unknown`) for photos without a reference. Include at least one known target. Select the estimator in the installed edition and choose **Lock targets**. The key, grid and estimator are now fixed.
4. Mark and confirm each head. In this mode the first accepted estimate stays, including an unknown answer. The [batch procedure](#review-a-batch-without-an-api-key) also works here. Entered target codes and zone names stay out of model requests and prompts. Do not show the key to the reader. A local label lock cannot prove independent labelling or authenticate imported replies.
5. Choose **Review check** or import replies. Select an intended or assigned count to trace contributing photos. A nonzero unknown count in a row means the model withheld an answer on that many known targets. Compare intended and assigned counts with **Right**, which counts their overlap.

The score includes every completed photo with a known target. Correct, wrong and unknown add to that number. A pending photo has no result. An unscored photo has a result and no usable reference. Neither enters the table. **Shelf answered** and **Outside answered** include wrong answers. **False shelf calls** divides mistaken shelf assignments by all completed photos with an outside reference, including withheld estimates. Without a completed outside reference this error is untested.

In a partial check, **Skipped or pending by target** shows the photos still missing from that calculation. For example, on Camera 1 Astra made two false shelf calls among 16 completed outside targets. The selection contained 18 outside targets. Both counts are shown. The two missing photos receive no score. **Coverage JSON** adds the total selected with known targets and selected and missing counts per target to the aggregate score. It omits names, photos, geometry and model details.

Save **Check JSON** for an aggregate error matrix with reference rows and prediction columns. It includes the estimator, grid dimensions and selection counts. It omits zone names, individual targets and pictures. This file stays separate from survey counts and cannot enter a visit comparison. The library does not save checks. Use **Grid JSON** for the exact geometry to reuse in another survey. Both files remain on disk after closing the app. A change of camera, crop, shelf, grid or estimator warrants another check.

### Compare two readers on the same photos

For a worked example, open **Check 78 retail photos → Check shelf calls on 156 photos**. Choose B2 to see how often two matching answers were wrong. Change **Cells** to **Rows** or **Whole bay** to score the same answers at broader levels. The [study notes](confirmation.md) explain which answers the four rules keep.

1. In the installed app, start **Check this camera** with the local Gaze-LLE model available. Choose **Import JSON** before **Lock targets**. Confirm the head boxes, export the guides and import the first replies. A partial batch is fine.
2. Under **Compare the same photos**, choose **Run Gaze-LLE**. The app reuses the normalized photos, confirmed boxes and locked grid. The target, imported answer and zone names stay out of this local request. No paid service is called. Check that the inputs and model version stay the same throughout.
3. **Stop after this photo** keeps completed pairs. **Cancel current photo** stops the browser waiting, although local processing may finish. Retry uses only the remaining imports. If a file is unavailable, restore the original. Additional imports can be paired in the same check.
4. Compare the number of mistakes withheld with the number of correct answers lost and the additional readings required. The third tile shows where both readers made the same shelf error. Select any nonzero tile to see the contributing photos and both predictions. Replaying the rules never changes the first estimates.

Only complete pairs with known targets enter the accuracy counts. A pair with an unscored target counts toward reader workload only. **Paired JSON** contains grid dimensions, model versions, missing counts, and the frequency of each observed combination of target, local response and imported response. Scores use the original grid even when viewing grouped results. The file leaves out individual records, filenames, names, coordinates and pictures. Small groups can still be distinctive. **Check JSON** and **Coverage JSON** continue to describe the imported results alone. Download what you need before closing the check.

## See counts on a shelf

Choose **View counts in 3D** in a photo report. Enter the measured width and height of the marked rectangle in metres. The colours reflect the busiest zone in this survey. The percentages divide by all analyzed photos, including outside and unknown results.

- With the photos still open, **Camera** shows the current counted photo or the first available counted photo. The app can fit a flat overlay to the four marks without a lens calibration. The label **From marks · No pose** identifies this case. Only use **I have calibrated lens settings** for intrinsics corresponding to the normalized image dimensions and crop.
- With saved or reopened counts, enter the measurements to use **Orbit** or **Shelf**. A saved report has no photo to inspect. The photo and lens inputs are absent from the [3D model](glb.md). Names you assigned to zones are visible in the model.
- With the eight-photo example, choose **Auki calibration → Original → Camera**. The example uses the selected dashboard method, grid and photo. The map shows the totals for all eight pictures. **Shelf GLB** downloads the measured shelf. **Camera JSON** is a separate geometry export. The [calibration study](spatial.md) explains why the test inputs disable export.

![The eight-photo aggregate projected onto the drinks shelf, with QR marks and a measured synthetic camera](images/photo-shelf.png)

## Compare visits

1. Decide when to sample, which part of the aisle to include and which shopper to mark before selecting photos. Keep that rule fixed. Record the collection window separately. Repeated pictures of one person can dominate a count.
2. Under **Review counts**, opt into **Include shelf setup and times for comparison**. Use a short non-personal view name, a product layout name and the store’s local clock. A time is a calendar minute without a time zone. Avoid ambiguous clock changes. Download **Counts JSON** or save to the installed Library.
3. On a later visit, use **Reuse a survey grid** before marking the shopper. Choose the earlier saved survey or open its Counts JSON. Check that the camera, shelf outline and crop still line up. The previous head position and observation times do not carry over. Update the individual names if products moved, rename the layout and enter new times. Use the same estimator, version and settings.
4. Open **Photos → Compare surveys → My surveys** or start from either saved report in **Library**. Choose both surveys, check the operator confirmation and inspect the earlier and later sets in time order. Comparison requires separate periods, a matching view, grid, corners, dimensions and estimator. The same layout name must retain the same zone names. Choosing **By product** requires a unique nonempty name at every position and the same set of names in both layouts. Matching ignores capitalization, Unicode canonical differences and repeated spaces.
5. Select a row. If 6 of 10 analyzed pictures were assigned to an item in the first set and 1 of 5 in the second, its share moved from 60% to 20%, a change of −40 percentage points. With one unknown in each set, assigning each to this item or elsewhere gives a range from −50 to −20 points. The range keeps all existing estimates fixed. Each row has its own extremes. Different products cannot all receive the same unknown at once.

In the installed app, **Find saved surveys** searches all dated reports. The dropdowns show up to 12 recent saves, including the current library selection. Search results show six per page, newest observation first. Choose a shelf view, an exact estimator version or a range in store-local time. Only surveys fully inside the range qualify. The two selections stay in place while changing filters or pages. Remove a selection to replace it. No new photo is required.

Choose **By product** and select a row. The middle count uses the earlier survey at the new position. Moving a name on the earlier counts and then changing surveys at that position adds up to the difference for that product. The comparison JSON includes these terms in `product_moves` as fractions of all analyzed photos. The [synthetic example](visits.md) shows why the split has no causal interpretation.

If the earlier setup no longer matches, the app pauses the next affected action. **Restore previous grid** brings back the geometry. Correct the settings or choose **Continue independently** to keep the current work as a separate survey. The app checks the returned model version after the first estimate, so a mismatch discovered at that point may already have cost one paid request. A different period must not overlap the first. Reloading a report never replays estimates.

The app reports analyzed and selected totals, including known duplicates, different sizes, unreadable files and pending pictures. These are client-supplied counts. A picture never opened can still be pending even if it is a duplicate. Earlier reports may lack the selection size. **All skipped files stay outside the shares and the unknown ranges.** The comparison cannot verify sampling, timing, camera stability, independence, the source of a downloaded report or the model behind an imported answer. The change describes these two sets. A causal claim about product placement needs a separate design.

Use **Matched example** to inspect what can go wrong with two genuinely different sets of photographs whose target counts are identical. [Check the design and results](comparison-protocol.md).

## Read a ranking

When pictures are unresolved and at least one zone has a count, expand the comparison below the totals. Select another zone. The striped bar gives that zone **every unknown photo**, keeping all other assignments fixed. The heading tells you whether the runner-up could catch the current leader. This tests the effect of unanswered photos only. Errors in accepted estimates, near-duplicates and the choice of picture times can also change a ranking. The example changes neither saved counts nor exports.

## Manual answer

Use the check supplied with this particular guide. It depends on the decoded pixels, dimensions, shelf geometry, head box and prompt version. For example, an answer for the second row and second column could look like this.

```json
{"check":"bf1244d225877936","choice":"B2.eyes"}
```

Use a valid grid ID with `.eyes` for visible eyes and head supporting one zone or `.head` for head direction alone. Use `off` for a clear look away, `unknown.lost` for a missing or ambiguous subject, `unknown.blocked` for occlusion or blur, and `unknown.unclear` when no single choice is supported. Duplicate keys, extra fields, prose and Markdown fences are rejected.

## Local HTTP contract

All writes require the local app header `X-Sightline: 1`. POST bodies are JSON. The head suggestion, guide and prediction endpoints accept up to 4 MiB per photo request. Their shared fields are `image` (raw base64 JPEG, up to 4,000,000 characters, without a data URL prefix), `layout` ([Layout](../sightline/contracts.py) with normalized coordinates) and `permission` (boolean true).

| Endpoint | Input and result |
| --- | --- |
| `POST /api/photos/suggest-head` | Shared fields. Returns `status` and `head`. A single valid detection gives `suggested` and a normalized box. For `multiple`, `missing` or `invalid` the box is null. No estimate or token is created. |
| `POST /api/photos/guide` | Shared fields. Returns `guide` as base64 PNG and `prompt` as text. |
| `POST /api/photos/predict` | Shared fields plus `method` (`gaze`, `manual` or `astra`), `consent` (true for each paid request, false otherwise), the [approved connection revision](api.md) in `revision` for Astra and `answer` (manual JSON string up to 2,048 characters, empty otherwise). Returns `token`, `zone`, `reason`, `point`, `score`, `method`, `model`, `version`, `elapsed_ms` and `cost_usd`. Elapsed time measures processing. Point, score and estimated cost are null when unavailable. |
| `POST /api/photos/reports` | `title` (1–80 characters), `layout`, `tokens` (1–100) and optional `selection` and `period`. Returns 201 and a saved report with `id`, `title`, `created` (Unix milliseconds) and `report`. |
| `GET /api/photos/reports` | Returns the saved reports, newest first. |
| `GET /api/photos/recent` | Up to 12 dated reports, newest saves first. Optional `include` is one 32-digit lowercase hexadecimal report ID to keep in that list. |
| `POST /api/photos/history` | Read-only. Send filters in a JSON body with the local header, keeping shelf names out of URLs. Optional `view` and `display` use the comparison name rules. `method`, `model` and `version` match exactly. `start` and `end` are optional inclusive bounds on the complete observation window in local `YYYY-MM-DDTHH:mm`. `offset` starts at 0. `limit` defaults to 20 and allows 1–100. Returns `dated`, `undated`, `matched`, `views`, `estimators` and a page of `items` in descending observation order. All use one SQLite read transaction. |
| `DELETE /api/photos/reports/{id}` | Returns 204. Deletion leaves independent downloads, backups and other reports intact. |

The server authenticates each temporary result using a key held only in memory. Treat tokens as private. A server restart invalidates them. Saving checks the method, resolved model and version, exact dimensions, shelf corners, grid and names. Head boxes may differ. Duplicate decoded pixels count only once per survey and cause a conflicting submission to be rejected. Re-encoded or near-duplicate views can still slip through. The operator must check framing and sampling. Separate surveys can overlap.

The local database stores the report ID, creation time, title, method, model, version, grid dimensions, photo totals, counts for shelf, outside and unknown, and each zone's ID, name and count. The current browser also supplies `selection` with five integers from 0 to 100. The server checks that `selected` equals counted photos plus `pending`, `duplicate`, `different_size` and `unreadable`. Only counted photos have result receipts.

Opting into comparison supplies `period` with `view` and `display` (1–60 characters each), `start` and `end` (YYYY-MM-DDTHH:mm). The server adds normalized `width`, `height` and the four `corners` from the checked layout. The standalone browser builds the same fields locally. Anyone with a copy can see that setup and the visit times. No saved photo report contains images, guides, digests, head boxes, gaze points, prompts, answers, tokens or observation rows. A comparison export omits the corners, includes both sets' aggregate counts, and records how the differences were grouped.

Invalid images, consent, answers or tokens return 422. Conflicting results, duplicate photos, missing setup or a busy inference worker return 409. A missing report returns 404. Requests over the body limit return 413. Hosted failures return a short diagnostic without provider text or keys.

Run `python -m pytest -q tests/test_photos.py` for synthetic image, storage, mock model and mock HTTP checks. Run `pnpm test` to check the browser parser and picture binding. After building the offline HTML, run `node scripts/check-portable-photos.mjs` to exercise the practice workflow and a batch of synthetic files in an offline browser. These tests establish the request and response contract. They do not measure accuracy or demonstrate live API access.
