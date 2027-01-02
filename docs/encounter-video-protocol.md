# Can Astra see more from the video?

We fixed the comparison below before the first hosted video call. The original stills run on film A had already been viewed and helped motivate this test. This is a development check on generated scenes. It has no independent test population.

## Same footage, two ways to read it

Use the [two scripted 12-second films](encounter-scene.md) at the same 12 fps and 1,280 × 720 resolution as the local model. Keep a single normalized copy of each. Give Astra no reference labels, Gaze-LLE estimates or product names. Use the first result returned by each workflow. Record incomplete reads and withhold unsupported claims. No retries for a better answer.

* **Stills** uses three separate responses, first for 12 shuffled gaze pictures, then for a selection of 10 interior views from 36 previews, then for an action assessment on those 10 plus the endpoints. Keep the previously recorded report on A. Use the same API procedure on B.
* **Video** receives the silent MP4 through a file reference in one response. Ask the model to inspect the full duration, revisit useful intervals at its discretion, include the last frame and return an action list plus 12 gaze estimates. Up to eight hosted reads. Check event timestamps against the returned full frames. Keep a gaze estimate only when a full frame is available within 125 ms of that sample. Count a final hold only at the last frame.
* **Local** uses the same 12 sampling times for Gaze-LLE. Only the eyes task applies. Report how often it places a point and its error on shared targets. Keep separate Codex video-reader checks out of hosted API scores.

## Decide what counts first

1. Can we distinguish a second pickup from a hand leaving empty? Compare accepted lift, return and final held events against the script. Film A has two lifts, one return and one final hold. B has one lift and one return. For a positive interpretation of B, check the model actually describes the green can staying on the shelf or an empty withdrawal. Silence alone cannot show that it saw this distinction. Inspect product names and visual descriptions separately for attribution errors.
2. How many of the scripted events have a matching kind and an anchor in the scripted interval? Use all labeled reach, touch, lift, inspect, return and held events. Exclude the free-text other class. Require one-to-one matches within each kind. Report exact and ±200 ms scores and unmatched predictions. This measures localization of evidence. For instance, a late picture of a resting can can support a return but fall outside the return interval.
3. How close are the gaze points to the projected target? Use Euclidean distance in 1,280 × 720 image pixels. Show the number mapped out of the scripted visible targets. Compare means on the intersection of valid times for each set of methods. The final pose in B is unscored. Coverage is separate from error.
4. Compare metered responses, verified video frames or transmitted pictures, cost estimates before credits, and elapsed time. The two workflows differ in temporal context, resolution, sampling, number of requests and separation of gaze from action. Neither image counts nor the two shared-prefix films give a causal estimate of the general advantage of video.
