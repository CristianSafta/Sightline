# Engineering decisions

## A video report that can be checked

The main product is the [shopper report](encounters.md). We want the person reviewing a visit to be able to pause at a claim and decide whether the pictures support it. Several design choices follow from that goal.

- **One playback clock.** The local service decodes and normalizes the upload once. Gaze-LLE and Astra use the same silent 12 fps source and the same 12 scheduled gaze times. The [player](../ui/encounters/Player.tsx) uses the frame actually returned by the video reader. A paused point disappears on play or when the viewer scrubs away. The heatmap combines the whole visit.
- **Two independent jobs.** A [worker](../sightline/encounters/service.py) can save an action reading even when gaze fails. A partial report says which task was unavailable. A reviewed view with obscured eyes differs from a view that the model never received. The [repository](../sightline/encounters/repository.py) persists the report without an API key or raw provider response.
- **Verifiable claims.** The [video reader](../sightline/encounters/native_protocol.py) checks full-frame timestamps. An item held at the end needs evidence from the final frame. A short reach needs an extension and withdrawal. Overlapping, contradictory claims for the same product are withheld. These checks validate the reported evidence and cannot establish that a prediction is true.
- **A controlled comparison.** [Four scripted films](encounter-results.md) pair alternative outcomes. The same film is reviewed both as video and as selected pictures. The [scorer](../scripts/encounter_video.py) separates the product outcome from the time of the action. The scripts are withheld from both models. The viewer can inspect the eight reports without repeating a paid call.

## Earlier studies

The work below explores specific pieces of the pipeline. The original **Shopper** tool stores aggregate counts. The current **History** view instead retains the local silent video and structured readings for replay and deletion.

The question behind the app is whether a model’s output remains useful when it is aggregated into a shelf report. A short clip has three distinct layers of evidence. The camera records pixels, an estimator suggests a direction, and a reference records a separately assigned target. Each layer is stored and inspected separately.

## A visit that can be corrected before it is saved

**Shopper** keeps the association between a first apparent look, the subsequent reach and the item outcome in one three-field count. The [draft](../ui/visitReport.ts) has a second, temporary index. It binds each counted file to its two packet checks, the selected times, marks or example selection, and the counted answer. After a visit is counted, the draft needs no copy of the recording or the pictures. An allowlist keeps these checks and all individual answers out of report JSON and the SQLite payload.

For a [recheck](../ui/VisitRecheck.tsx), reopen the same file, verify the contents, decode five frames again and rebuild both packet checks. The [opening packet](../ui/visitReview.ts) uses a fresh code for the new judgment. The prior answer and the later observations are held back until comparison. A check code prevents an accidental mix-up but cannot authenticate a reader. On explicit confirmation the old cell loses one visit and the new cell gains one. The reached row, item, reader mode and total remain fixed. A stale draft reference prevents the same edit from being applied twice.

The first save attempt closes editing before the network write. A lost reply could otherwise let the browser revise a report that SQLite has already committed. Retrying uses the same ID and counts. The app compares both the write result and a fresh read with the draft. [Browser tests](../e2e/visit-recheck.spec.ts) exercise incorrect files, reused replies, revised counts and a dropped confirmation. The independent [14-visit replay](../scripts/shopper_story.py) reopens the table after a restart. No restoration of individual clips is possible from that table.

[Count sensitivity](../ui/lookReview.ts) computes attainable margins without touching the draft or simulating new model outputs. [Time selection](hand-timing.md) affects pictures 2–4. It leaves the opening and ending fixed. Both tools can be used offline.

## How much can a corrected observation change a comparison?

A return rate can change in two places. An unclear ending resolved as held out adds a lift to the denominator. If the item returns it also adds a yes. An ending resolved as no lift adds neither. The [comparison calculation](compare-reports.md) preserves this distinction. It never compares percentages by removing all unclear answers. A known absence stays separate from missing evidence.

Each unresolved combination produces a set of allowed answers. The [TypeScript calculation](../ui/visitCompare.ts) computes attainable extremes without expanding up to 2,000 visits. It works on seven nonempty subsets of yes, no and outside the group. The comparison tries every split of the correction allowance and keeps both witness fractions. Exact integer arithmetic selects the endpoints. A change in how the app rounds percentages cannot reverse the verdict.

A separate [Python implementation](../scripts/visit_comparison.py) tests the downloaded records by trying every possible positive denominator. The [seeded comparison check](../scripts/check-reports.mjs) sends 1,929 synthetic exports straight from the actual TypeScript implementation to this checker. The [counts tests](../e2e/visit-counts.spec.ts) check the totals, saved reports and handling of delayed file reads.

## One clock and one coordinate system

A study fixes the four shelf corners in clockwise image order, its rows and columns, optional display names, and a first-frame head rectangle. All coordinates live in a normalized top-left image frame. The backend checks orientation, convexity, area and head dimensions. A planar homography maps a camera point into a unit square, which is divided into up to four rows and four columns. The UI draws the inverse projection and labels each cell consistently.

This design is usable with one fixed camera. Strong perspective, different depths, adjacent aisles and products protruding from shelves all weaken the approximation. Moving a camera requires a new calibration. For a measured bay, [the 3D workspace](spatial.md) treats those same four marks as correspondences in metres. It can obtain them from a separate [setup photograph](markers.md) with Auki QR Lab. Auki PnP Lab estimates a camera pose when intrinsics are available. A labelled GLB exports zone totals in the shelf frame. This step locates a flat panel. A full store integration would need registration, versioned product locations, depth, occlusion checks and a separately validated gaze model.

Uploaded media becomes one video-only H.264 track at 12 fps with a maximum long edge of 1,280 pixels. Resampling uses presentation timestamps and respects supported phone rotations. At each 12 fps tick the encoder uses the source picture on screen at the start of the tick. It commits the tick only once its midpoint is covered. The normalized duration is within half a tick of the decoded duration, with exact ties rounded down. The original file stays with the operator. Packaged animations retain their 24 fps master time base. Both local inference and the frame handoff use [the same sampler](../sightline/sampling.py). It tracks every intervening frame and matches requested sample times to the nearest displayed frame.

Each observation covers a half-open interval, normally 500 ms. The final interval may be shorter. The midpoint is a proxy for that interval, so the display can miss short glances. Never treat a smooth heatmap spot as a sub-cell fixation coordinate. The heatmap aggregates the full clip. Tracking mode shows evidence for the active sample only.

## From upload to report

| Component | Responsibility and failure boundary |
| --- | --- |
| [API and media](../sightline/app.py) | Restrict requests to the loopback application, validate upload type and size, strip source metadata and audio, attach the silent clip to a new study. |
| [Store](../sightline/storage.py) | SQLite in WAL mode. Studies share immutable media. A pending-file journal makes interrupted writes and staged deletions recoverable. An OS lock prevents another app process from invalidating running jobs in the same directory. |
| [Worker](../sightline/jobs.py) | One serial estimator, at most five unfinished jobs. A partial unique index prevents two active runs of one method on the same study. Jobs report progress and can stop between stages. After a process restart, interrupted jobs fail visibly and require a deliberate retry. |
| [Estimator contract](../sightline/contracts.py) | Require exactly one ordered observation for every window. Reject gaps, overlaps, non-finite coordinates and invalid zones. Only the video and calibration enter estimation. Reference labels remain outside the clip object. |
| [Review and scoring](../sightline/metrics.py) | Record a draft against its original revision. Reject stale saves. Compare finished runs with the current labels without rerunning inference. Detailed exports include the reference and revision used. |
| [Shelf reports](shelf-reports.md) | Combine compatible, non-overlapping clips. Save duration and sample counts in independent rows. Never copy trajectories, clip IDs or capture times into a shelf report. |
| [Standalone build](../scripts/showcase.py) | Build in a new temporary store from the three included synthetic studies and fixed single-photo examples. Embed media, results, fonts, WebAssembly and JS in an HTML file with network connections disabled. A temporary photo survey can read local files and download totals. It has no library writes or inference service. Test it offline in Chrome. |

## Method boundaries

- **Local.** A Lucas-Kanade tracker follows the marked region. An [optional detector](detection.md) refreshes the head box from each frame and links it to the selected track by position and scale. Gaze-LLE predicts a target map and whether a target appears in frame. A lost track or weak estimate becomes unknown. The [local model notes](gaze.md) describe the operating point, numerical checks and optional Intel GPU execution.
- **Astra API.** The earlier [workspace](astra.md) submits a silent clip and a guide. Its archived readings came from Codex. The [shopper report](encounter-astra.md) sends the silent clip without a guide, requests strict JSON and checks video read records. The application requests expiry and deletion of the provider file even on cancellation. Four saved video API runs and four stills runs demonstrate generated scenes. The [real reach comparison](encounter-native-reach.md) uses the same video pipeline on eight independently annotated clips.
- **Video review in Codex.** An independent reader opens the silent movie and guide with Video Understanding. The archive includes the submitted choices and reader-recorded timestamps. Check the [video records](../demo/video-review.json) against the guide and movie hashes. The frame-use log and session model are self-reported.
- **Photo survey.** Every image goes through the [still workflow](photos.md). A short-lived server signature binds one estimate to a decoded photo and grid so totals cannot silently combine different layouts or count the same normalized picture twice. For each photo survey the library stores the report metadata and aggregate counts. The offline edition accepts imported answers with local image binding and keeps the working set in the tab. A separate [synthetic photo study](stills-protocol.md) preserves only generated examples and their measured answers.
- **Camera check.** The browser freezes a separate reference key, estimator and grid before estimating. The key is an ordered array indexed by the original selection. It never enters a photo object or a model request. A check uses the same guide and approval paths but cannot save a survey or enter visit comparisons. An operator can still supply incorrect instructions or selectively import answers. Show the selection, pending count and raw denominators. Keep a separate, geometry-only file for reusing the shelf.
- **Frame study.** The package records an isolated Codex reader’s decisions and the exact sampled-frame inputs used to elicit them. The session supplies the model attribution. A person pasting JSON cannot promote it to a verified API result. Large language model outputs can vary between identical inputs.
- **Reference.** A scripted animation target, a product indicated by a research protocol and an operator’s visual judgement are different forms of evidence. None is an eye tracker. The labelling screen hides model predictions. Use it before looking at any model output to reduce anchoring.

## Why two denominators matter

If a method answers only easy frames, accuracy alone rewards abstention. Sightline reports accuracy as correct answers divided by answers, and coverage as answers divided by scorable references. Both metrics exclude missing and explicitly ambiguous reference intervals. A false shelf call assigns a zone when the reference is off the marked display. Full-clip time still accounts for every interval, including unscored ones.

A method can spend the right total time on the shelf and put that time on the wrong products. The benchmark compares aggregate counts, paired exact accuracy, camera-specific errors and cell-level confusion. The shelf swap changes product appearance while holding the intended gaze and motion fixed. Any changed prediction deserves investigation. Agreement can reflect a shared error, and model randomness can also change a choice.

## Local operation and retention

A private development machine is the trust boundary. The service does not authenticate other processes running on that machine. Keep it on loopback. The application validates browser origin and a custom header on writes, serves local UI assets, and marks API responses private and non-cacheable. It has no telemetry or automatic cloud inference. Explicit external links and the approved API action can access the network.

The stored video, first frame, head tracks, labels and exported files can contain personal information. Deleting a study removes its runs and labels and retires the clip when the last linked study is gone. Unattached uploads expire after an hour, checked on startup and roughly every ten minutes. Cleanup can be deferred while another application holds the file open. Database backups, existing exports, a provider’s retention policies and recoverability on storage devices are outside this operation. No secure-erasure claim is made.

## Match a reply to the correct picture

The batch handoff uses each guide's check to join replies to the original selection, even when the filenames are identical. Only the head rectangle, digest and reservation stay with an approved image. The browser reopens the source file when building each ZIP or importing replies. It checks that the normalized picture and dimensions still match. If one file changes or the server rejects the second answer, no partial update enters the survey. A valid subset can be submitted deliberately. Charges never arise inside this manual batch path.

The [installed proof](batch.md) compares each downloaded prompt and guide with the server output, imports in reverse order, reads the SQLite row and compares exports before and after restart. The [browser suite](../e2e/handoff.spec.ts) also checks the 100-picture boundary, including five ZIPs, one JSONL return and a lookup of photo 99. The [camera test](../e2e/camera-check.spec.ts) deliberately makes the intended and estimated lower-row totals identical while using different pictures. It checks both traced results and rejects any target key in server requests.

The [second camera study](camera-results.md) exercised the same paths on 78 staged retail photographs. A separate Python scorer checked each browser export against the individual answers. The public [NumPy check](../scripts/recheck.py) reconstructs the selected-photo scores from the aggregate tables and resamples participants as integer weights. That permits inspection without the original pictures or machine.

One offline bottleneck was constructing a byte array from a large embedded movie one JavaScript character at a time. The [loader](../ui/portable.ts) now uses the browser's native Base64 decoder where available and a preallocated typed array elsewhere. In seven interleaved Chrome 159 trials of the earlier video-first build on the development laptop, median time to the first video's `loadeddata` event fell from 1,471 to 729 ms. Switching clips fell from 770 to 111 ms. The 36,935,812 decoded asset bytes agreed between implementations. These local timings describe that build and workload only. The current review file opens on film A's video report.

## Recover from interrupted work

An operator can lose the response after a survey has committed to SQLite. The browser reuses a random UUID on an unchanged retry. The server validates the receipts again and compares the title and aggregate within a write transaction. It returns the original row for a matching save and rejects conflicting reuse. A different survey gets a new ID. [The browser test](../e2e/photos.spec.ts) drops a successful response after commit and checks that a retry produces one row and the same exported bytes. The ID does not enter the counts export. Restarting the app expires the original receipts.

During video review a pending edit blocks in-app navigation until the reviewer decides what to do. A cancelled navigation restores the route, labels and focus. Native browser warnings protect reload and close where supported. A crash or forced shutdown still loses edits held in memory. [The navigation tests](../e2e/review-navigation.spec.ts) cover a failed save, undo and the fallback for browsers that lack the Navigation API.

A video report can become stale while it is open. The [server](../sightline/shelf_reports.py) sends a preview revision for the selected runs and their aggregate. On a new save it recomputes the report within the write transaction. A difference requires another review. For a retry it checks an existing snapshot first. The [browser test](../e2e/aggregation.spec.ts) edits a label before the first save, drops a successful response after refresh and edits the label again. Retrying yields one saved report with exactly the reviewed scores. The reports table needs no extra identifiers for the videos.

The [photo review tests](../e2e/head-review.spec.ts) protect incomplete work too. A draft may belong to a photo that has since become a duplicate. Its text stays available even when preparing another guide would be invalid. Operators can download partial counts while deciding which drafts to finish or discard.

## Three different questions for a shelf camera

The [action review](../ui/ActionLab.tsx) asks a reader to classify a visible movement at the middle of a short sequence. The browser [sampler](../ui/actionSampler.ts) requests five frames at offsets of −8, −4, 0, 4 and 8 thirtieths of a second. It reads the decoded timestamp and the pixels from the same VideoFrame. A seek completing alone cannot establish which frame was returned. The sampler rejects out-of-order timestamps, a miss over 2/30 s plus 1 ms, a missing decoder or repeated pixel buffers. An entirely still scene can also fail that last test. Five manually ordered pictures are a fallback with explicitly unverified times.

The [packet builder](../ui/actionHandoff.ts) chooses the centre, both ends or all five frames. It re-encodes pixels as numbered PNGs and omits original file names and audio. A short digest binds the input, timing, selected order, shelf side and task. The user grants permission before downloading a ZIP. Anyone with a packet can echo the digest. Imported answers therefore remain unverified. The images themselves can identify people or locations. Only use material the operator has permission to review and share.

The [stream experiment](stream-protocol.md) asks about the **last** image in a trailing window. A CPU detector proposes moments while decoding in time order. All thresholds come from development recordings. Future observations used by the middle-frame test would leak information here.

The [placement replay](can.md) asks where a visible object ended up. It keeps location, observed movement and the allowed plan separate. A change to the allowed plan must affect the recommendation without rewriting the evidence. The [field-photo study](fixtures.md) demonstrates a further constraint. Check the assigned fixture independently of the fit between two images.

The [return experiment](path-results.md) scans the whole recording to select evidence for review. Maximum label motion, maximum image change and physical clearance give three different frame numbers. The first two come from the pixels. Only the independent scene geometry supplies the last. Once we found a shortcut in the timestamps, we [tested the same evidence with and without those cues](path-control.md).

The [browser tracker](../ui/productTrack.ts) holds a fixed colour template, checks a bounded window near the last observation and can withhold on weak texture, low similarity or multiple plausible matches. This keeps a covered print out of the template. It also makes recovery difficult after a large movement. On [real point tracks](../tools/track/README.md) optical flow got more positions right and gave many more false reports through occlusion. A displayed line or marker should always be optional.

In the [real can check](recovery.md) the development tracker stopped before the product moved. A separate reader saw a fixed reference, the product description and one new picture. Keeping a full-resolution point and a mask allowed an independent [boundary and repetition check](recovery-audit.md). The operator sees a cropped WebP and can toggle each overlay. Only the current picture and reference load on the static site.

## A small demonstration with two synchronized views

Two HTML video elements can play at different times after a seek. For the [small comparison](demo.md#build-the-small-comparison) the encoder puts all four visits in one decoded frame. Two canvas views read neighboring regions. Switching the opening selects the other row at the same instant. This costs the bandwidth of all four films up front. The separate [static site](site.md) loads individual assets as needed.

The media check compares all 168 frames, four visits and three image planes against the originals after resizing. The offline browser then compares each visible canvas against its intended tile after user actions. These checks catch different problems. A correct encode can still show an old picture after rapid scrubbing. Only the source frames supplied to the original readers count as model inputs.

## How AI contributed

Codex implemented the application, research scripts, synthetic scenes, tests and packaging. Separate agents exercised the UI and challenged the results. The product question and choice of Astra came from the project owner. Independent vision readers received blinded inputs. Keeping implementation, estimation and evaluation separate makes it possible to inspect an answer without taking an agent's account of its own accuracy on trust.

| Concern | Decision and check |
| --- | --- |
| A reader could use the expected answer or another reader's output. | Give each reader one marked picture and its own prompt for the [eight-photo batch](batch.md). Keep the first answer even on a miss. Match by picture and layout, then [score independently](../scripts/field_score.py) on the two-camera study. Imported answers remain unverified. |
| A faster review could silently accept the wrong person. | Require one confirmation per photo. [Browser tests](../e2e/head-review.spec.ts) cover ambiguous heads, loss of a service, an unchecked correction, an unfinished answer on another photo and the 100-photo limit. Separate replays check that the smaller number of clicks leaves [guide bytes](batch.md) and [camera scores](camera-results.md) intact. |
| An apparently good aggregate could justify a bad product decision. | In the [fallback replay](camera-fallback.md), 17 lower calls matched 17 lower targets in total. Just 12 referred to the right photos. The UI shows errors, skips and withheld answers alongside the total. The rule stays an exploratory analysis. It never sends a customer's photo to a second model. |
| A model integration could look more complete than the evidence allows. | Local CPU and Intel inference ran on real inputs. Automated tests use simulated providers. The [video comparison](encounter-results.md) reports eight completed API runs on scripted films, estimated costs and four unsuccessful integration attempts. The earlier studies used separate Codex sessions. |
| A model upgrade or product move could be mistaken for a change in attention. | [History](../sightline/photos/history.py) retrieves whole observation windows and exact estimator versions. [Comparison](../ui/comparison.ts) checks geometry and alignment and follows normalized product names across positions. Four [saved surveys](visits.md) test the round trip and expose a matching total built from the wrong picture. |

The [reproduction guide](reproduction.md) separates checks that can be regenerated exactly from those that require new measurements. A reviewer can start by downloading the original counts under **Inspect SQLite run**, then checking the same totals against the [frozen record](batch-replay.json).
