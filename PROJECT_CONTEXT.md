# Sightline · What happens after a look?

## Project direction

Start with the [shopper video dashboard](docs/encounters.md). A short video becomes an attention heatmap, a timeline and a record of what happened to each visible product. Gaze-LLE supplies an independent local estimate of apparent attention. With permission, Astra examines the silent video in parallel. Switching models makes the scope of each prediction visible. Saved reports keep a local copy for replay until deletion.

The critical test is a product that ends up back where it started. In [films C and D](docs/encounter-results.md), the same two short reaches precede a third grip. In one visit the shopper takes the can out and puts it back. In the other it stays on the shelf. The final shelf state alone misses that difference.

### The original question

Follow one visit at a known shelf. Which row did the shopper appear to look at first? Did a hand go to that row or another? Did the product move out and back? Keep the answers together long enough to count that combination, then let the reviewer close the clip. A report has no need for a shopper profile.

The [interactive comparison](docs/customer.md) starts with two pairs of seven-second visits. Each row gets a look and a reach in each pair. Only the link changes. Both reaches follow the first look in one pair. Neither does in the other. Even a perfectly accurate heatmap cannot tell them apart. That's a reason to test the extra observation before spending time trying to localize attention more precisely.

Cristian’s original question was whether Astra could estimate a target from a photograph and turn a collection of those estimates into an interactive shelf report. The photo and video workspaces still answer that question. A still can support an apparent direction. A sequence can show which visible action followed. Neither exposes a shopper’s intention.

## Where this fits at Auki

Auki's [18 September demonstration](https://www.auki.com/community/news/auki-community-update-recap-sep-18-2026) used cameras, body pose and head orientation to project estimated attention onto shelves in a digital twin. Its [25 September follow-up](https://www.auki.com/community/news/auki-community-update-recap-sep-25-2026) described a lab setup that retained shelf observations without shopper profiles. Its public [VLM Node](https://github.com/aukilabs/vlm-node#usage) also uses images to time retail tasks.

This prototype assumes the shelf is known. It asks which shopper observations are worth adding to a shelf record. For example, two displays might attract equal numbers of looks, while one has more reaches that end with the item back in place. Before acting, a retailer could check whether both displays had stock throughout, whether the camera could see both rows equally well and whether the difference repeats. An observed return alone gives no reason to restock or infer a lost sale.

Auki [described a placement-checking app](https://www.auki.com/community/news/auki-community-update-recap-nov-14-2026) using images already captured at the shelf. It also [asked how many actions staff can afford](https://www.auki.com/community/news/auki-community-update-recap-dec-7-2026). The useful handoff for a suspected transfer is a request to check the two implicated rows together. Confirm the current product and plan before interrupting a person. An initial glance alone should never trigger a task.

Sightline also uses [QR Lab](https://github.com/aukilabs/qr-lab) and [PnP Lab](https://github.com/aukilabs/pnp-lab) to register a marked shelf in **Photos**. A precise overlay can still be wrong by centimetres. The [calibration study](docs/spatial.md) shows how that affects interpretation. No private Auki service, benchmark or store footage was available for comparison.

## What Astra adds and where it needs checking

The [movement demonstrations](docs/motion-evidence.md) suggest that a few ordered views may expose information missing from a single frame. In the [controlled shopper study](docs/customer.md), Astra could separate the first look from the reach and avoid calling a seated grip a removal. It saw clean images with deliberate timing and two repeated targets. The app also lets a reviewer try a new clip, compare sampling choices and challenge the evidence.

In [a staged visit at the AiFi Nano Store](docs/shelf-scale.md), a blue bag remains visible even after someone removes one. The middle pictures let Astra see a change that the two endpoints leave unresolved. A separate scale lost about one bag’s weight. A known shelf gives the reviewer a useful place to look. The example illustrates how the camera might add information even when no eye detail is available.

A reaching hand can also give the apparent target away. On [36 controlled pictures](docs/glance.md), a local two-box reader followed the hand on all 24 reaches, including 12 where the eyes were aimed elsewhere. Astra always chose the upper row. Supplying two labelled examples helped on the same character. In [tabletop photographs](docs/referent.md) Astra already got both targets right in 30 of 36 pairs without this calibration. In a [follow-up with different pictures](docs/referent-stress.md), Astra got both targets right in 14 of 18 pairs. Covering the eyes reduced that to zero. Reducing detail around the face left just one, even though Astra answered all 36 pictures. A camera check should include people looking away from the direction their head points.

In [a comparison of 50 people](docs/elevation.md), Astra chose the steeper instructed look in 143 of 150 close photo pairs. Measured head tilt got 122. On the 28 where tilt pointed the wrong way, Astra got 26 right and left two unclear. Covering the eyes led it to decline all 28. The steeper marker came later in 149 pairs, so time-related cues are a real concern. This is a relative comparison on a tabletop task. It does not validate a row assignment at a shelf.

I then [balanced the order across head positions](docs/turn-pairs.md). Astra found the steeper target both ways in 119 of 150 sets of four photos. Measured pitch did so in 48. Yet Astra reported a direction in 117 of 300 comparisons where the target stayed put. Even with a steady camera and nearly constant marker angle it made 32 calls on 84 pairs. I would keep the two readings available to a reviewer and require independent evidence before counting a product switch.

What if a first look was simply wrong? **Counts → Visit details → Check first looks** shows how many corrections could overturn a reported lead. **Ignore first looks** preserves the hand and product observations. An operator with access to the same footage can [recheck the opening](docs/customer.md#recheck-a-doubtful-look-before-saving) without changing the rest of the visit.

In [staged shopping footage](docs/after.md) the same final image with earlier context led to more correct distinctions between inspecting a product and inspecting a shelf. The reader still called four shelf inspections product inspections. In the [continuous trial](docs/stream.md), finding the right part of the recording proved difficult. Both studies test parts of the problem. Neither tests the full chain.

The browser can now [find motion near a shelf edge](docs/edge-browser.md) in an unmarked clip. On a replay of 64 minutes of staged footage cut into short clips, 58 of 138 eligible gestures kept an inspection, reach and withdrawal together. A [real hand and gaze replay](docs/workcell.md) shows why we preserve the lead-in. On that table the measured gaze could already be on the destination while the hand was still at the source.

Astra was more useful for [choosing what to review](docs/triage.md) than for naming the final inspection. In 18 more staged recordings I asked for one suggestion per short clip. A filter kept 50 of 51 correctly timed gestures and cut the queue from 131 to 73. Sorting by motion alone kept 37 for those 73 reviews. The complete system still caught just 50 of 268 eligible gestures. I would use it to find examples for review. To estimate a shelf-wide rate, I would also need a sample of the visits the picker skipped.

The [worked example](docs/compare-reports.md) shows how much the three unclear visits matter. Four returns in four visible lifts and one return in one visible lift both give 100%. The second result leaves three visits that could have hidden a lift.

## What would justify a field trial?

1. Record consenting volunteers at a fixed two-row display. Vary which row they initially view independently of which row they reach toward. Include no reach, a stop short, a seated grip, a pull with a return and an obstructed ending.
2. Record measured eye direction and a synchronized side view of the hand and product. Check the references independently. A cue is not proof of eye direction. Keep both reference streams and the instructions hidden from the test readers.
3. Reserve people for evaluation. Compare Astra with a simple same-row prediction and a head-direction estimate on identical clips. Count incorrect and unanswered visits, false removals on controls, misses when the item does move and exact links over all eligible visits. Report failures to find the event in continuous video separately.
4. Test whether the additional observations improve a real layout decision. Compare similar periods with independently checked stock and display conditions. Count review time and the cost of extra image reads. A useful result could be that a simpler observation is enough.

The [visit pilot kit](docs/visit-pilot.md) prepares these roles, holds back people for evaluation and keeps cases with an inconclusive reference separate. Its included rehearsal has invented answers. The [six-zone pilot](docs/pilot.md) tests a different question about timed attention. The [research review](docs/research.md) covers alternatives and explains what can be tested without a store partner.

## What the demo shows

The main demonstration uses four scripted 3D films. [The two-minute walkthrough](docs/demo.md#the-main-demonstration) starts on one 12-second visit. The remaining examples are earlier research tools accessible through **Experiments**.

The [photo workflow](docs/photos.md) accepts a marked image or a set of images from one viewpoint. The grid can be reused for a second period, with an explicit choice to compare locations or products. An operator can keep counts without keeping the pictures. On marked research photographs the dashboard lets a reviewer trace each cell in both directions. Where did these estimates come from? Which targets were missed?

The [eight-picture walkthrough](docs/batch.md) ties those pieces together. Auki QR Lab finds the shelf from a separate image. The local detector suggests head boxes. Eight isolated Astra readers in Codex return answers. The app matches their replies in reverse order, stores one report and reproduces the export after restart. The pictures are synthetic. The test demonstrates a working data path and a practical failure. No estimate landed on the lower shelf even though one scripted target was there.

Open **Auki calibration** on those pictures. The same counts line up with the shelf in the camera image and on a [metric 3D panel](docs/glb.md). A 5% error in shelf dimensions moves the estimated camera over 16 cm while barely changing the overlay. Open the panel and camera transform in a local viewer to inspect the result without passing along any photographs. Placing that panel in a store would still require a measured transform into its coordinate system.

The [moved-product test](docs/visits.md) follows Blood orange from A2 to A1. It separates a move on the earlier counts from a change of counts at the new position. Four stored surveys cover both layouts and both methods. An operator can search by shelf view, store-local time and estimator version, then compare compatible surveys by position or product.

In the video workspace, selecting a zone reveals the contributing intervals, reference labels and disagreements between methods. The steady-head animation tests what happens when eye movement is too small to resolve.

The backend stores immutable layouts, estimator settings, time intervals and aggregate measurements. A saved shelf report can outlive the detailed study. It contains zone names and aggregate counts, with no video, observation-level coordinates or clip identifiers.

## Current evidence

The [working application](README.md) includes 14 shopper visits and three separate attention studies, independent single-photo and video readings, a local target estimator, an opt-in Astra API implementation, two retail benchmarks and aggregate exports. The first [paired study](docs/findings.md) found a benefit from Astra on marked retail photographs and a large gap between bay-level and cell-level accuracy. A nearly correct total for the entire shelf hid strong column bias. The study motivates testing camera placement and reporting resolution before trusting a new store’s heatmap.

The [60-photo check](docs/survey-results.md) tested the actual survey guide and prompt through blinded Codex readings. It returned fewer errors and fewer correct answers than the original benchmark on the same subset. A [separate 78-photo run](docs/camera-results.md) used automatic head placement on a different group of people. The two methods gave the same number of lower-row estimates, yet on one view only one of the local model’s four assignments was correct. This is why the app lets an operator test a camera against known targets before starting an unlabelled survey.

Could a store limit how many pictures it sends for a second opinion? In a [replay on the same 78 photos](docs/camera-fallback.md), using Astra only where the local model withheld recovered 13 correct answers in 17 consultations. All 14 previously accepted errors survived. A pilot should audit some accepted calls too.

We tested that idea on [156 different pictures of those same people](docs/confirmation.md). Checking 66 local shelf calls against Astra withheld 34 wrong cells and 15 correct ones. Four agreements were wrong, all at B2. At bay level the same procedure withheld more correct answers than mistakes. The installed camera check lets operators replay this tradeoff and trace shared errors before deciding whether to use the camera or a coarser grid.

In [eight completed API runs](docs/encounter-results.md), native video and selected stills both got the four main outcomes right. They missed some action times. The photo workflow and generalization to real stores still need separate evaluation. The [pilot design](docs/pilot.md) specifies what to measure on consented video and how to compare it with an existing pipeline. The prototype is independent. It uses Auki’s public open-source libraries without access to private data, internal services or performance metrics.
