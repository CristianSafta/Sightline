# Sightline field guide

For the short customer demonstration, start with [What happens after a look?](customer.md). The checks below cover complementary questions about photos, video, calibration and products.

## Start with a doubtful look

1. In **Shopper → Counts → Pair 1**, try **Check first looks → Change one look**. One changed reading could remove the lead. **Ignore first looks** keeps every visit in the hand and item table. Trying an alternative leaves the report untouched.
2. In **Astra readings → Gaze change**, choose **When head tilt disagrees**, then **Always disagrees**. The second filter keeps cases where taking a slightly earlier or later picture still puts the head in conflict with the instructed target. [Compare the readers](elevation.md). For the [local model](elevation-turn.md), try marking a change only at two degrees and then vary the head instruction.
3. In **Try a clip**, leave room for an opening, a hand movement and an ending. Try **Mark a reach**. If the hand stays there, use both [hand marks](hand-timing.md). Check the actual item before counting a lift.
4. Before saving, [reopen the original clip](customer.md#recheck-a-doubtful-look-before-saving). **Recheck first look** shows picture 1. **Recheck hand** shows pictures 2–5 and lets you correct the reach and item state together. Each replacement keeps the number of visits fixed. A library report cannot reopen individual visits.

## Check a shelf when the product looks unchanged

Choose **Shopper → Evidence → Shelf scale**. A blue bag is visible in the first and last picture. Open **Show the middle pictures**. Go to pictures 3, 4 and 5 to see one leave while another stays in the slot. **Earlier interval** uses the same camera and spacing. Expand **Check the measurements** to see how the twelve plates changed. The [scale and picture comparison](shelf-scale.md) uses separate clocks and one selected visit.

## Count a visit at a known shelf

1. In **Shopper → Try a clip → Choose local clip**, open a permitted recording of one shopper and one gesture. Mark A on the upper opening and B on the lower one. Choose **Review five pictures** and open each picture.
2. Choose **Mark by hand** or **Import replies**. Judge the opening look separately from the later reach. Under **Which pictures show it?**, select **Out** for an item clearly away from its spot. For **Out and back**, also select **Back** under a later, different picture showing it back in place. Enlarge a thumbnail to check. The app checks order. You judge the movement.
3. A seated grip fits **No lift visible**. If the view is blocked, use **Unclear**. If an imported lift lacks support, get a revised hand reply or skip the clip. [Check the evidence](customer.md#which-pictures-support-a-lift) before choosing **Count this visit**.
4. **Add another visit** starts each local clip with the marks from visit 1. Adjust them if needed and confirm the same two openings. Use a new report for a different shelf. Download **Counts JSON** or choose **Finish and save counts** in the installed app. Rechecks end at the first save attempt.

## Compare two sets of visits

Open **Shopper → Counts → Compare reports**. Choose a **Counts JSON** for each side. The installed app also reads saved counts from the local library. Check the times and camera coverage separately. Without those checks a difference may simply reflect which visits were easy to record. **Return after a visible lift** uses a different denominator from **Item out and back**. Try changing one visit and inspect the two endpoint counts. See [the worked example](compare-reports.md).

## Find the movement before asking Astra

Choose **Shopper → Try a clip**. Start with the seven-second example. For your own footage, use a permitted clip from a still camera with a shelf edge roughly parallel to one side of the picture.

1. Open **Find shelf motion**. Choose the side where the products sit and move the line to the edge of the shelf. **Check this line** looks for opposite movements in the same area.
2. Drag along the graph to inspect the hand. A person walking by, the camera moving, or a bright reflection can all create peaks. Check the picture on each side of the motion. A green or gold peak does not mean a product moved.
3. If you see several suggestions, check whether they belong to one visit. The **Strongest pair** can be the return. A moment with the hand already holding the product can hide how it got there. For a sustained hold, use the two manual hand marks.
4. **Keep my opening and ending** preserves the first and last pictures if the new movement fits. Otherwise check the replacements. Choose **Use these pictures** and inspect the actual five before asking for readings. If the opening comes too late, mark a better one or leave the first look unclear.

On a [browser replay](edge-browser.md), 58 of 138 eligible gestures had a shelf inspection, a reach and its withdrawal in the five suggested pictures. That score gives credit for **timing**. It does not require that the hand held anything. For a tighter budget, try **Evidence → Find motion → Filter with Astra**. In [18 other recordings](triage.md), it kept 50 useful sets in 73 reviews. Motion ranking alone kept 37. Even the better queue covered only 50 of 268 eligible gestures. For store totals, sample complete visits independently, including times when the line never triggered.

To see the timing problem directly, open **Evidence → Real replay**. Pause at frame 85. The green eye-tracker cursor has reached the plate. The blue estimate of the hand is still at the tray. Then open **Astra readings → Gaze change → Turn the head**. Compare reaching a verdict on a known change with deciding whether there was a switch at all.

## Follow an estimate into the database

In **Sightline.html** or the installed app choose **Photos** and open the sample with eight photos. The dashboard shows four upper-row looks and zero lower. Select **Why zero? See photo 4**. The animated shopper was scripted to look at the lower shelf. Astra withheld its answer. Choose **Compare reference marks** to see how a separate reading put the same target on the upper shelf.

Choose **Replay Astra QR batch → Load saved replies → Import 8 answers**. Select the upper row to inspect the four contributing pictures. In the [recorded run](batch.md) the installed app matched the replies last to first and wrote one report to SQLite. After a server and browser restart the downloaded counts matched all 472 original bytes. **Inspect SQLite run → Original counts JSON** downloads that report. No account or live model is needed to replay it.

Then open **Check 78 retail photos → Camera 0**. Both methods assigned four photos to the lower row. Astra got four of those right. The local method got one. Switch to **All 78 → Replay Astra on unknowns** to see what happens if only uncertain local readings go to Astra. That [exploratory rule](camera-fallback.md) recovered 13 correct answers and retained all 14 local mistakes.

**Follow a moved product** takes you to [two layouts of the same shelf](visits.md). Gaze-LLE counted one look at Blood orange after it moved. The count matched the script, but the model credited photo 6 and missed photo 7. Switch to **Astra · Codex** to see how many of the four original row estimates survived a more detailed question. In the installed app, **Compare surveys → My surveys → Find saved surveys** retrieves your own counts by shelf, local observation time and model version.

**Test the physical scale in 30 seconds.** Choose **Auki calibration → Scan four QR cards**. A five percent error in the shelf dimensions moves the camera estimate by about 17 cm while the corner fit still reads 0.15 px. Switch between **Measured shelf** and **Preview +5%**. [The QR test](scale.md) checks the entered dimensions against a second length and shows how a printer setting can hide the error.

**Try a different question.** Hold the shopper’s eyes fixed and move the hand in [Look & reach](reach.md). In [Movement](action-test.md), two frames resolved the direction of all 30 selected reaches and withdrawals on 15 new participants, with three false direction calls elsewhere. Across all 87 selected moments the score was 62 correct. The [research brief](research.md) explores when these extra signals might justify an inspection. **Actions → Try a clip** samples a video locally and can export a review packet with one, two or five frames. The reviewer chooses whether to share it.

![Sightline showing one of eight synthetic pictures, its scripted target and the counts from saved Astra replies](images/photo-survey.png)

[Why Auki](../PROJECT_CONTEXT.md) · [Walkthrough](demo.md) · [Photo survey](photos.md) · [Measured findings](findings.md) · [Moving shoppers](transfer-results.md) · [Engineering decisions](engineering.md) · [Camera calibration](spatial.md) · [Pilot design](pilot.md)

## One finding that changes how the dashboard should be read

On 512 staged [GOO-Real](https://arxiv.org/abs/2105.10793) photographs, Astra assigned **312 looks to the marked bay**. The reference had 317. That near match hid 32 too few assignments to the left column and 33 too many to the middle. Inspect **Benchmark → Shelf bias** to see which errors contributed to each total.

| Same photos answered by both methods | Astra in Codex | Gaze-LLE |
| --- | ---: | ---: |
| In this bay or elsewhere | 351/395 · 88.9% | 316/395 · 80.0% |
| Exact cell or outside the bay | 279/395 · 70.6% | 239/395 · 60.5% |
| Exact cell when the target was on this bay | 130/226 · 57.5% | 104/226 · 46.0% |

Across all 512 images, Astra answered 511 (99.8%) and Gaze-LLE answered 396 (77.3%). Their on-bay scores on each method’s own answers were 183/316 and 104/227 respectively. Restricting the comparison to shared answers gives the denominators in the table.

For exact cell or off-bay, the paired difference was +10.1 percentage points for Astra. A 95% participant bootstrap interval ran from +4.4 to +15.9 points. Both workflows received an annotated head location. Astra saw a marked grid. Gaze-LLE's output point was mapped into that grid. The model names, prompts, repeatability check, study limits and sampling plan are documented in the [paired protocol](paired-protocol.md).

The retail results use blinded reads in Codex. **The paid photo and video API paths have been tested with simulated provider responses only.** The synthetic videos test controlled changes. Neither source establishes real shopper fixation, intent, seconds spent looking at a product or performance in another store.

### What changed in the actual photo workflow?

Open **Photos → 60 · Benchmark**, then **60 · Photo survey**. We ran the same pictures through the installed app’s normalization, guide and prompt, with one fresh Astra reader per photo. The original got 45 right and 15 wrong. The app got **35 right, 7 wrong and 18 unknown**. Conditional accuracy rose to 83.3% as ten correct answers disappeared. [Check the paired results](survey-results.md).

If you only need upper row, lower row or outside, should you ask for less detail? Grouping those six-cell responses by row got 39 right. Asking directly got **45 right**, but also raised false shelf assignments from one to three. On the second camera, three of the five lower-row calls were actually outside. [Inspect the row experiment](rows-results.md).

Then choose **Compare surveys**. Two groups of 95 pictures each have 57 shelf targets, matched on participant, camera and zone. The original Astra benchmark assigned 64 to the bay in one group and 50 in the other. This was an unusual split. Only 0.26% of possible pair swaps produce a gap at least that large. Try reshuffling the same pairs. [How the control works](comparison-protocol.md).

### When shoppers moved

A second study used [Retail Gaze](https://www.kaggle.com/datasets/dulanim/retailgaze/versions/1). Across 1,935 labelled frames in the second halves of the sequences, the first tracker matched only 78 head boxes (4.0%). A local detector and spatial matching raised that to 1,371 (70.9%). On 579 target-labelled moments sampled from those same sequences, the updated pipeline returned 292 more answers overall, with 117 more correct estimates and 175 more errors.

On the 402 moments answered by both Astra and the updated pipeline, Astra got 223 right and Gaze-LLE got 170 right. The detector was introduced after observing failures on the same dataset. Read the [second study](transfer-results.md) for the original comparison, missing labels and uncertainty. In **Benchmark → Moving shoppers → Outside bay**, the ranking reverses. In an exploratory split of 51 shared answers outside the marked bay, Astra made 24 false shelf calls and the local pipeline made 13. Only seven people contributed to that split.

The table weights each shared answer equally. Giving each participant equal weight changes the GOO-Real advantage from 10.1 to 9.1 points overall. On the bay alone, the equal-person interval includes zero. One of seven people accounted for six of the eleven extra outside-bay errors. [Check participant influence and missing labels](robustness.md).

## One photo, a set of photos or a clip

Choose **Photos → New photo survey** for 1–100 JPEG or PNG images from a fixed viewpoint. Set one grid and mark one head per photo. Save a heatmap of counts without storing the images. Each analyzed picture contributes one observation. For a repeat visit, opt into storing the shelf setup and times, reuse that grid and compare by position or product. [Photo surveys](photos.md) covers how the app checks duplicates, skipped pictures and comparable periods.

With the optional detector, choose **Mark shopper → Review heads locally** to [check a group](photos.md#review-heads-together). Each photo needs a separate confirmation. Enlarge a crop to adjust the box or mark a shopper by hand. On 60 staged retail photos, the detector made 59 suggestions and two had poor overlap. [Placement results](placement.md) · [Repeat the save and restart test](reproduction.md#reopen-a-real-survey)

For manual review, confirm each picture and choose **Add to batch**. Download up to 20 guides per ZIP and give each approved reader one guide and its own prompt. The app can check and import up to 100 replies in one step. [Run a batch without an API key](photos.md#review-a-batch-without-an-api-key).

Choose **Video clip** for tracking and estimated time. Mark one head in the opening frame. The app keeps the normalized clip and per-sample estimates for review until you remove the study. The two workflows keep their units separate.

![Video workspace showing a synthetic shopper, calibrated shelf, attention totals and timeline](images/workspace.png)

### Check camera placement

With volunteer photos and recorded instructions, use **New photo survey → Check this camera**. Lock the targets before reading the pictures. The [camera check](photos.md#check-this-camera) separates unknown answers, missed targets and false shelf calls from unprocessed photos. In the sample batch, choose **Check against scripted targets** after importing the replies. Use **Grid JSON** to carry the shelf geometry into a fresh set.

We tried the [full two-row workflow](camera-results.md) with 20 new participants from GOO-Real. Astra got 53 of 78 right and local Gaze-LLE got 43. Four ambiguous head detections counted against both methods. The participant interval for the difference (−3.75 to +30.0 percentage points) includes zero. The sample does not establish which method will work better at another shelf.

Select **Check shelf calls on 156 photos** in that report. In [different images of the same people](confirmation.md), requiring a second reader to agree on shelf cells would have withheld 34 mistakes and 15 correct answers for 66 extra readings. Click B2 to see where both readers went wrong. Switch to **Whole bay** and the tradeoff reverses. You can [test this on your camera](photos.md#compare-two-readers-on-the-same-photos) without changing a survey.

Select **Auki calibration** beside the eight photos. The 3D view uses the current counts and starts with both shelf dimensions 5% too large. The QR overlay still looks correct while the camera is 16.73 cm out of place. Choose **Original** and the error falls to 0.26 cm. The browser runs [Auki QR Lab and PnP Lab](spatial.md) locally. Download the [shelf GLB](glb.md) and camera transform separately. For your own survey, choose **View counts in 3D** and enter the measured dimensions.

### Choose an estimator

| Option | Setup and evidence |
| --- | --- |
| **Gaze-LLE on CPU** | Run `uv sync --frozen --extra local`, then `uv run --no-sync python -m scripts.setup_gaze --detector --self-test`. This verifies about 404 MB of weights. Omit `--detector` for optical flow only. Restart the server. Inference stays on this computer. |
| **Intel GPU** | Run `uv sync --frozen --extra intel` and `uv run --no-sync python -m scripts.setup_gaze --intel-gpu --detector --self-test`. Set `SIGHTLINE_DEVICE=intel-gpu` for the process. On Windows the launcher selects a prepared graph automatically unless the variable is set. Use `cpu` to override it. See [backend checks](gaze.md). |
| **Astra API** | Configure `OPENAI_API_KEY` in the server environment and restart. An authorized operator must approve each upload and billing action. Paid requests are never retried automatically. See [request limits, cleanup and costs](astra.md). |
| **Import JSON** | Use marked pictures and prompts for stills. For video, take the silent clip, guide and prompt or a 4 fps frame archive. Bring back the answers for validation. The app cannot authenticate imported replies. No credentials are needed. |

Use `uv run --no-sync` after your chosen sync command to keep the installed extras. Run `pnpm build` again after UI edits. For live editing, run `pnpm dev` while the API is running on its default port. Open the local Vite address on port 5173.

## See a decision change

Open `Sightline.html` and choose **Actions → Shelf changes**. Play the A → B transfer and change the permitted slot to B. The track stays the same. The suggested action changes. Choose **Hide the middle** to see why two matching endpoints can leave the journey unknown. [The experiment](can.md) compares Astra and a calibrated local tracker on rendered cans. Neither result establishes a sale.

Next try **Find a real can**. In picture 39 switch from **Astra** to **DINOv2**, then turn on **Mask**. The local reader selected a different tin. Astra located the soup in 47 of 47 scorable pictures and withheld in 48 pictures from scenes without it. The [tabletop test](recovery.md) covers one distinctive product across ten recordings. Try **Label turned away** to see what happens when its print disappears.

Then choose **Location**. One photograph matches all 44 labelled slots in the reference. Reveal the equipment markings to see why combining the two views would be risky. [The field-photo check](fixtures.md) explains why an assigned fixture key matters.

Choose **Shelf changes → Follow the can**. All three reaches start and end with the same shelf. On **Even spacing**, Astra cannot tell whether the can came out. Switch to **Track the label**. Picture 4 shows the can clear of its opening. **Swap in a grip** replaces just that picture. The saved answer changes. [The experiment](path-results.md) grew out of [Astra’s moving-pen demonstrations](motion-evidence.md).

In **Alerts**, two pictures cut false alarms from 72 to 15 at the cost of six additional missed reaches across twelve minutes of staged footage. The [continuous test](stream.md) missed its recall target. You can compare all the rules in the app.
