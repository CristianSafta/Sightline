# Checking marker poses against a robot

**A single tag appeared to turn 78.8° when the robot measured 10.0°.** The largest gap between a detected corner and its fitted location was about 0.22 px. Four known tag centres gave 10.4°. We selected this failure to show why a close fit in the image alone is insufficient to accept a shelf pose.

## What the robot can check

For the interactive reanalysis using the browser’s Auki solver on the same inputs, see [How far did the robot turn?](robot.md). The tables on this page use IPPE.

In [METRIC](https://doi.org/10.5281/zenodo.7976757), a robot stops at a series of poses holding a printed ChArUco board. A fixed camera photographs it. The robot's encoders record the end-effector pose independently of the printed markers. This gives a useful check on the [simulated shelf experiment](domain.md). We can ask how much the target turned between two exposures, even without knowing exactly how the board attaches to the robot.

The [paper, sections 3.2 and 4](https://www.mdpi.com/2078-2489/14/6/314) distinguishes the encoder readings from camera extrinsics derived using a separate AprilTag. Here only the encoder rotations serve as the reference. Two constant mount rotations cancel in the trace of the relative rotation. The [protocol](metric-protocol.md) gives the calculation. A wrong axis, constant bias or bad translation can go undetected. These angles cannot certify a shelf's location in millimetres.

Each pair uses two photos from the same fixed sensor. All three [estimates](../tools/metric/geometry.py) use four correspondences and the first solution of the same [OpenCV IPPE solver](https://docs.opencv.org/4.x/d5/d1f/calib3d_solvePnP.html).

* **Single** uses four corners of the largest detected tag.
* **Fixed** uses four tag centres spanning a known 200 × 100 mm rectangle.
* **Spread** uses the widest available convex quadrilateral by area on the board.

For each centre we intersect undistorted diagonals. Four centres combine information from sixteen corners and span more of the image. The comparison bundles those two advantages together. All the marks lie on one plane. The real study uses ArUco detection, a moving target and a fixed camera. The synthetic shelf test uses QR Lab, different geometry and a different outcome. Neither set of counts can be added to the other.

## What the scheduled test found

The [first protocol](metric-protocol.md) selected exposures by file number, without checking which side of the board was visible. Each of three camera families contributed 100 small-workcell photos. Each photo appears in exactly one of 150 pairs. The table counts every attempt. Angular error means the absolute difference between the visual and encoder estimates of how far the board turned.

| Rule | Usable photos out of 300 | Pairs within 5° | Over 5° through 10° | Over 10° | Missing pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single | 61 | 3 | 1 | 3 | 143 |
| Fixed | 31 | 1 | 0 | 0 | 149 |
| Spread | 40 | 5 | 0 | 0 | 145 |

The primary comparison of fixed against single yielded only one common pair, L515 photos 0009 and 0157. The fixed estimate missed by 1.063° and the single-tag estimate by 62.847°. On the five pairs shared by spread and single, spread brought two additional pairs within 5° and kept the other three within tolerance. All seven single-tag estimates passed the 1 px check, including the three errors above 10°.

The larger workcell contributed another 72 photos. Only nine supported single-tag estimation, one supported fixed and five supported spread. None of the 36 scheduled pairs had a pose at both endpoints. Some views show the back of the board or miss it entirely. The study does not distinguish target absence from detector failures. A missing pose does not, by itself, imply that a visible marker was overlooked. These small common counts cannot establish a reliable advantage in the field.

## A second test on 216 new photos

The [follow-up plan](../tools/metric/visibility.md) used segments of the robot's route where earlier images had shown readable tags. We fixed the file numbers and pairings before looking at the new photos. All 588 photos across both tests have distinct file hashes. The apparatus and many nearby positions recur. These results describe a deliberately selected part of one laboratory route. Each panel has 36 attempted pairs, 12 per sensor family. The median includes estimates only.

| Workcell and camera | Rule | Within 5° | Over 5° through 10° | Over 10° | Missing | Median error |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Small 1 | Single | 15 | 1 | 12 | 8 | 4.146° |
| Small 1 | Fixed | 10 | 0 | 0 | 26 | 0.759° |
| Small 1 | Spread | 22 | 0 | 0 | 14 | 0.803° |
| Small 2 | Single | 13 | 2 | 9 | 12 | 4.195° |
| Small 2 | Fixed | 12 | 0 | 0 | 24 | 0.498° |
| Small 2 | Spread | 17 | 0 | 0 | 19 | 0.421° |
| Large 2 | Single | 4 | 3 | 9 | 20 | 14.151° |
| Large 2 | Fixed | 2 | 0 | 0 | 34 | 0.899° |
| Large 2 | Spread | 8 | 0 | 0 | 28 | 1.842° |

**The primary fixed rule lost on total useful results.** On small camera 1 it brought two additional pairs within 5° among the ten it shared with single, but missed seven pairs that single got right. Spread was the secondary rule. Among its 22 comparable pairs, single got 13 within 5° and spread got all 22. Spread missed two other pairs single got right. Every single-tag result in all three panels passed the 1 px check. That screen would have caught none of the large angular errors.

The [per-sensor scores and paired transitions](../tools/metric/visible-results.json) show why a readout needs to expose missing information. On small camera 1, spread returned estimates for 12 of 12 L515 pairs, 9 of 12 Kinect pairs and only 1 of 12 D455 pairs. A useful next field test would survey several landmarks around a shelf and choose a wide visible subset. It would need independent shelf measurements and a check on position as well as orientation.

## What went wrong on two readable images

After checking visibility in the first camera run, we [defined a diagnostic](../tools/metric/diagnostic.md) before calculating visual rotation scores. Within each camera, take every pair of photos where both methods returned a pose. Repeated use of the same images makes the pairs dependent.

| Fixed and single both available | Photos | Overlapping pairs | Median error, single | Median error, fixed | Errors over 10°, single / fixed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Kinect V2 camera 1 | 16 | 120 | 1.756° | 0.751° | 15 / 0 |
| L515 camera 1 | 15 | 105 | 5.535° | 0.751° | 42 / 0 |

The D455 in the small setup and all three cameras in the larger setup contributed no fixed-centre pairs. On the L515, even restricting single to the same tag ID at both ends left 13 errors over 10° in 34 overlapping pairs. The [full results](metric-results.json) include the corresponding spread calculations and errors conditional on passing the residual check.

The opening example is the largest single discrepancy with all three rules available and a maximum single residual at most 1 px. It uses L515 camera 1 photos 0012 and 0157. The single rule chose marker 0 in both photos. The encoder gave 10.015°, single gave 78.801°, fixed gave 10.380° and spread gave 10.656°. This example shares an endpoint with the one scheduled fixed pair.

We [inspected both IPPE solutions](../tools/metric/diagnosis.py) afterward. In 0157 their worst residuals were 0.104 and 0.110 px, yet their orientations differed by 71.177°. Keeping the first photo's solution and changing the second would give 10.684°. Choosing a branch because it agrees with the robot would leak the reference. The solver's [authors explain this ambiguity](https://github.com/tobycollins/IPPE/blob/3304dfa40c7cbd046ba0d540b8b1143283c83f4e/README.md#L67-L80) for small or distant planar targets. Record additional widely spaced landmarks when feasible and seek an independent check before using the pose for product placement.

## Source and reuse

Davide Allegro, Matteo Terreran and Stefano Ghidoni released [METRIC – Multi-Eye To Robot Indoor Calibration Dataset](https://doi.org/10.5281/zenodo.7976757) on Zenodo under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [initial](../tools/metric/observations.json) and [follow-up](../tools/metric/visible-observations.json) records select real ChArUco photos, extract camera parameters, retain encoder rotation matrices to 12 decimals and add rounded ArUco corner detections. The records contain no images. The selected numerical data and derived results carry the same attribution and licence.

Camera files provide focal lengths, principal point and OpenCV-order distortion coefficients k1, k2, p1, p2, k3, k4, k5, k6. Use the native dimensions shared by each image and its calibration. The D455 files here are 1280 × 720, while section 4 of the paper says 1280 × 800. File numbers come directly from matching names under `image` and `pose`. Camera 1's small-workcell folders contain a file 0251 beyond the 250 positions described in the paper. The locked schedule ends at 0249.

For comparison, Auki's [QR Lab benchmark](https://github.com/aukilabs/qr-lab/blob/c99d6ca46657c0995b3a323138794f56db549a9e/crates/qr-lab-bench/src/main.rs#L454) reports timing and decodes for real frames. Its [published fixture scores](https://github.com/aukilabs/qr-lab/blob/c99d6ca46657c0995b3a323138794f56db549a9e/docs/qr-lab/benchmarks.md) use generated images. PnP Lab's [reference generator](https://github.com/aukilabs/pnp-lab/blob/f9b27235d6a39ff8232ffb79d0bbf179f8e39085/tests/generate_reference.py) uses OpenCV and its [square test](https://github.com/aukilabs/pnp-lab/blob/f9b27235d6a39ff8232ffb79d0bbf179f8e39085/crates/pnp-core/tests/square_pose.rs) constructs rays. The robot provides a separate check on planar geometry. Neither Auki library is scored here.

## Replay offline

Use the [locked Python environment](reproduction.md) from the repository root. The first two commands refit the three rules from detections, check the protocol and source-record hashes, and compare the aggregate reports. Add `--pairs` to either command for one JSON line per scheduled comparison. The diagnosis gives the angular separation of the two candidate poses in each photo and all four possible rotation magnitudes. The tests include tilted-camera controls and a bounded range reader.

```sh
uv run --no-sync python -m tools.metric.challenge
uv run --no-sync python -m tools.metric.challenge --visible
uv run --no-sync python -m tools.metric.diagnosis
uv run --no-sync python -m pytest -q tools/metric
```

### Optional redetection

The [range reader](../tools/metric/source.py) requests 809,213,529 bytes in 271 ranges from the 25,944,578,404-byte archive. The follow-up requests 479,875,038 bytes in 205 ranges on its own. Together the two studies use 1,282,800,515 unique bytes, reusing the directory and shared camera files. The tool caches them under `.local/marker-field`, checks the pinned ZIP64 directory and verifies each selected member's CRC. The publisher's whole-archive MD5 is recorded as metadata. A partial download cannot validate that full checksum. The [detector](../tools/metric/detect.py) rechecks the 750 original and 441 follow-up source members against their records, including each file's SHA-256. Platform differences in subpixel refinement can affect exact equality.

```sh
uv run --no-sync python -m tools.metric.source --download
uv run --no-sync python -m tools.metric.detect
uv run --no-sync python -m tools.metric.source --download --visible
uv run --no-sync python -m tools.metric.detect --visible
```
