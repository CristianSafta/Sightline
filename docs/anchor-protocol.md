# Does a second known point protect a shelf assignment?

Frozen on 26 December 2026 before generating any of the images below. This is a follow-up to [two errors over a metre](../tools/domain/PORTAL.md) on one earlier view. We already explored normal agreement, an ambiguity ratio and a known mount offset on those 64 old observations. None of those images enters this test. All methods and tolerances below are experimental.

## Question and decision

A staff member has a shelf survey and a camera that can see a known square marker. Is it worth surveying and observing one more marker to place the shelf in store coordinates? Compare the number of **useful** results, the number of **silent misses**, and the cost in withheld results. A useful result has worst 3D error at most 15 mm across the [same five check points](domain-proof.json) used previously. A silent miss is any accepted registration above 15 mm. Also count misses above 50 mm and 1 m. The 15 mm budget matches the demo's declared measurement margin. It is neither a field tolerance recommendation nor a calibrated confidence bound.

The primary comparison is eight corners against four with 0.5 px RMS screening on both. Test a directional prediction. The eight-corner solution should increase the count of useful registrations and decrease the count above 50 mm. A method proposed for another field trial should recover at least 80% of **all** cases within 15 mm and release no case over 50 mm. Count camera poses with any miss over 50 mm as well. Report unexpected failures even if the averages look good.

## Measurements

- Use [the same metric shelf](../tools/domain/audit.py) of width 1.44 m and height 0.76 m, same axes, domain transform, optics and resolution. Use 30 new camera positions given by the full product of x in −0.78, 0.35, 0.72, 1.09, 2.22 m, y in 0.42, 1.08 m and z in 2.85, 3.35, 4.1 m. Aim at (0.72, 0.38, 0) m. Roll about the local back axis by −4°, 0°, +4° respectively with increasing z.
- At each position use three principal point shifts (0, 0), (0.375, 0.625), (0.75, 0.25) px. Use 80, 160 and 240 mm ink squares for the first marker. Count all 270 cases. These are repeated sensitivity trials, not independent shoppers, stores or random samples.
- First render the four 120 mm shelf labels centred on the four shelf corners, in their own exposure. Separately render a pair of fully visible upright parallel squares at A = (0.35, 0.55, 0.04) and B = (1.08, 0.23, 0.26) m. Label them SL1:TL and SL1:BR, using a fixed 160 mm ink square for B. Keep intrinsics and camera fixed between exposures and count any clipped or missed labels. Rasterize as in the [first test](../tools/domain/PORTAL.md), 8 × 8 samples per pixel and one QR Lab WASM pass per frame. The two synthetic exposures let us reuse the same four label names without confusing one corner with another. This assumes a fixed camera and a static scene.
- Require a valid four-corner shelf, then estimate its pose with the [shipped Auki PnP Lab wrapper](../ui/pose.ts). Withhold for every method if that fails or if its RMS exceeds 0.5 px. Treat duplicate or unexpected identities as invalid. For single-marker methods require only A, regardless of a miss on B. All methods require finite, front-facing, positive-depth solutions with ordered image corners. Evaluate in metres. No method sees any of the five check points when fitting or screening a solution.

## Fixed methods

RMS is the root mean squared two-dimensional distance per image point. The position and orientation of each known square in the domain are supplied by an assumed survey. The relative location of the shelf itself remains unknown.

1. **Single.** Take the first OpenCV IPPE Square answer for A as in [Auki's camera pose calculation](https://github.com/aukilabs/auki_robotics_domain_calibrator/blob/a38b91f1764a08ba1ec43fd01fd6a73043af4645/python/domain_calibrator/marker_calibrator.py#L82-L106). Keep this unscreened reference even if its RMS is high.
2. **Residual.** Accept that answer only at RMS ≤ 0.5 px. This is the primary four-corner baseline.
3. **Ratio.** Additionally require two valid solutions and a best to other RMS ratio ≤ 0.2 with nonzero denominator. Inspired by [PhotonVision's AprilTag guidance](https://docs.photonvision.org/en/v2025.3.2/docs/apriltag-pipelines/3D-tracking.html#ambiguity).
4. **Parallel.** Apply the residual check and require the measured normal of A to agree within 5° of the independently measured shelf normal. Assumes a parallel installation. [IPPE background](https://github.com/tobycollins/IPPE/blob/3304dfa40c7cbd046ba0d540b8b1143283c83f4e/README.md#L67-L80).
5. **Point check.** Apply the residual check, project the independently surveyed centre of B and require it to fall within 2 px of the intersection of the observed B diagonals. Do not refit the primary answer.
6. **Pair.** Fit all eight observed corners against the known geometry of A and B with OpenCV SQPnP and Levenberg–Marquardt refinement, then accept at RMS ≤ 0.5 px across all eight corners.
7. **Fixed mount.** Assume A is physically parallel to the shelf at a separately measured 40 mm standoff. Intersect its four observed rays with that plane in shelf coordinates. Fit translation and a proper 2D rotation to the intersections by least squares with no scale adjustment. Accept at RMS ≤ 0.5 px on A. This method has extra physical information unavailable for a free-standing marker.

Replay the accepted methods with two deliberate errors in the supplied survey, without changing the images or true scores. First move only B's surveyed centre by 80 mm toward the aisle. Then translate **both** surveyed centres by the same 80 mm. For the mount method separately test an assumed 80 mm standoff instead of 40 mm. Report which checks can expose conflicting reference data and which need an independent survey.

Save every decoded observation and replay scores offline. The score for a camera is the largest Euclidean displacement in domain space over A1, B1, left, right and an off-plane point. Include every rejection in coverage, medians and maxima over accepted trials only. Freeze the code and results used for the comparison. A laboratory pass would motivate a measured physical trial. It would not justify assigning customer attention, trusting a live map, or issuing a task automatically.
