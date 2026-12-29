# Does a decoded square give the right change in viewing angle?

Fixed on 26 December 2026 before collecting the test photos or scoring poses. The pilot used only frame 0001 of camera 1 in the small workcell for each sensor family. It established the board layout and showed that a marker could be as small as about 13 pixels across. We also read the archive index, the three pilot calibration files and their encoder records. Exclude those photos from scoring.

## Independent measurement

Use the real ChArUco acquisitions in [METRIC](https://doi.org/10.5281/zenodo.7976757) by Davide Allegro, Matteo Terreran and Stefano Ghidoni under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Their [paper, sections 3 and 4](https://www.mdpi.com/2078-2489/14/6/314) describes stationary exposures of a robot holding a rigid board, camera intrinsics and per-image end-effector poses derived from robot encoders. Exclude synthetic images and the separate AprilTag-derived camera-to-robot extrinsics.

Compare the magnitude of rotation between two photos from the same fixed camera with that between the corresponding encoder readings. For proper rotations A and B, use degrees of acos of the clipped value (trace(AᵀB) − 1) / 2. With fixed camera and board mounts, a perfect visual estimate in photo i is C Rᵢ D where Rᵢ is the robot rotation and C and D are constant rotations. The trace cancels both unknown mount rotations. A single tag can change identity because all ten tags share the same board orientation. No camera extrinsic fit, camera distances, board-to-gripper registration, ground-truth image corners or absolute pose claims enter this test.

## Locked inputs

Use the same filenames within each `real_data/{kinectV2,LiDARL515,DepthD455}/charuco` acquisition. Read intrinsics and distortion from that camera's YAML. Use only matched PNG and CSV basenames. An unavailable or corrupt source stops the run. There are no replacement frames.

* Primary panel uses `small_workcell/camera1`. For k from 0 through 99 take file number 2 + floor(5k / 2). This gives 100 photos and 50 disjoint pairs per rig.
* Stress panel uses `large_workcell/camera2`. Take photo numbers 10, 20, …, 240, giving 24 photos and 12 disjoint pairs per rig. Report separately because both setup and camera differ.
* Within each ordered list of 2n files, pair index j with n + ((17j + 11) modulo n) for j from 0 through n − 1. Both indices start at zero. The same schedule across rigs samples related robot paths. No independence assumption or significance test.

## Visual estimates

Decode the native PNG as greyscale with locked OpenCV 4.14.0. Use `DICT_6X6_250` and default ArUco detector parameters except for `CORNER_REFINE_SUBPIX`. Keep native pixel coordinates to 0.001 px. Count detections outside IDs 0–9 separately and ignore them. Reject a frame with a repeated board ID or malformed board quadrilateral. No manual correction, second pass or encoder-based choice. Retain source checksums, calibration, encoder rotations and detections for every selected photo. Ship only numbers.

Each rule supplies four planar point correspondences. Use the following board centres in increasing ID order, in units of 50 mm from centre 0 with x right and y down. The first row has (0,0), (2,0), (4,0), the next (1,1), (3,1), the third (0,2), (2,2), (4,2) and the last (1,3), (3,3).

1. **Single** uses the corners of the detected board tag with greatest area in the source image. Break ties by lowest ID. Use a unit square in decoded order. Its scale cannot affect the angle.
2. **Fixed** uses the centres of IDs 0, 2, 5 and 7, spanning a 200 by 100 mm rectangle. Require all four. This is the primary comparison with single.
3. **Spread** uses four detected centres forming a strictly convex quadrilateral of greatest area on the printed board. Break ties by lexicographically smallest sorted ID tuple. This secondary rule tests how much coverage another arrangement of known marks might recover.

Undistort each tag's corners with the supplied camera model. Intersect the two diagonals in undistorted coordinates for each centre. Solve all three rules with the same OpenCV planar IPPE solver in normalized coordinates. Keep the solver's first solution, reject any failed or nonfinite solve and any nonpositive fitted depth. Record the worst of the four Euclidean reprojection residuals in undistorted pixel units. Do not use that residual for the primary decision.

## Outcomes

The pair error is the absolute difference between visual and encoder rotation magnitudes. The primary outcome counts pairs within 5° over **all attempted pairs**, including missing estimates in the denominator. This is a descriptive tolerance for this engineering exercise. Report missing, within 5°, above 5° through 10° and above 10° separately. Also count accepted frames, eligible pairs, sensor-wise results, and the median and 90th percentile errors among estimates. For each four-centre rule versus single, compare errors on the identical pairs where both yield poses, including paired within-5° gains and losses.

As a diagnostic, apply a maximum residual of 1 px at both endpoints. Count how many pairs survive and how many still exceed 10°. These thresholds are fixed before scoring. Neither threshold establishes deployment accuracy. The error can miss a wrong rotation axis, a common angular bias or a translation mistake. Detection, calibration, board construction, timing and encoder errors can all contribute to disagreement.
