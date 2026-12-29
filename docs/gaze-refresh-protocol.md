# Does a fresh eye reading help at the same head pose?

This exploratory follow-up uses the [MoGaze analysis](mogaze.md) whose 885 matches among 1,435 moves are already known. Freeze these choices before evaluating earlier eye readings or counting eligible cases. The first shuffle preserves object counts but can associate a look with a move from a different position. Here the two predictions use exactly the same current headset pose and object positions on every paired frame.

## One fixed comparison

Use the [original protocol](mogaze-protocol.md), pinned numeric tables and movement clock. The [authors](https://arxiv.org/pdf/2011.11552) describe eye tracking aligned to motion at 120 Hz and strong performance about half a second before a pick. For each named movement starting at frame `s`, compare two eye measurements per slot.

* **Current** uses the original sixty frames `t` in `[s − 90, s − 30)`.
* **Earlier** takes the raw direction in the headset camera frame at `t − 60`. These sixty frames in `[s − 150, s − 90)` immediately precede the current window. One window's length gives a fixed half-second lag with no overlap or later donor.

In both cases normalize the point from columns `2:5`, rotate by the recording's calibration then by the goggles orientation **at t**, and cast from the goggles position **at t** toward the ten candidate centres **at t**. Both retain head rotation, proximity and task context. Only the eye reading changes. Never transfer an earlier world ray, head pose or object location into the current prediction.

## Eligibility and shared samples

Start with the same 1,435 moves from six participants. Another 192 moves from participant 3 have no eye stream. Exclude in order when `s − 150` falls before the recording, before the current instruction's timestamp, or on or before the preceding named movement's inclusive end. Then exclude unstable scenes. For each of the ten centres, every one of the 120 positions must be within 2 cm in Euclidean distance of that object's coordinate-wise median over the 120 frames. Two centimetres is one quarter of the cup width in the scene file. Apply this screen to all objects independently of the label. Broken streams fail the recount.

Keep every remaining event even if gaze is missing. Use a slot only when **both** readings have finite positive-depth points and confidence from 0.6 to 1 plus the original roundoff tolerance. Give both methods the same usable slot mask. Use the original voting rule unchanged. At least 30 slots are required. One object must receive more than half of all usable slots, including uncertain votes in that denominator. A vote requires the closest centre within 6° and ahead of the runner-up by at least 2°. Resolve neither ambiguity nor missing samples by interpolation. Reveal the moved ID only to score.

## Reporting

Primary quantity is the difference in exact match rates over **all eligible moves**, with abstentions retained. Cross-tabulate each answer as match, different object or unclear. Report both directions of exclusive wins, common matches, common misses, loss counts and participant breakdowns. The table also shows how often one method answered when the other abstained. As a diagnostic, compare matches on the subset where both gave answers. Selection by both answers can favour easy cases.

Prior eye directions can compensate for head movement. Check the same comparison once more on eligible moves for which **every** corresponding pair of headset poses is within 10 cm and 10° across all 60 slots, independent of gaze validity. Use Euclidean translation and the shortest 3D rotation angle, twice the arccosine of the absolute inner product of normalized quaternions. These are descriptive thresholds chosen in advance. Report failures of either or both limits. Keep the thresholds even if this subset is small or empty.

Earlier gaze may already point to the chosen object. Replaying it under a changed pose can produce an unrealistic direction. Counts describe the value of refreshing this one signal under these conditions. They cannot apportion the original shuffle gap, establish causation, estimate the chance that a look produces a pickup, or evaluate a video model. The movements repeat within six people. No independent-event significance test, model fitting, threshold search or alternate lags.

Data courtesy of Philipp Kratzer, Simon Bihlmaier, Niteesh Balachandra Midlagajni, Rohit Prakash, Marc Toussaint and Jim Mainprice. [MoGaze: A Dataset of Full-Body Motions that Includes Workspace Geometry and Eye-Gaze](https://humans-to-robots-motion.github.io/mogaze/), IEEE Robotics and Automation Letters. Only aggregate counts leave the private analysis.
