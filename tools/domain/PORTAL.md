# How much does the position depend on seeing the corners?

## Protocol

Fixed on 26 December 2026 before testing the isolated label. The [first check](SOURCES.md) supplied ideal portal corners. Its worst error on the five synthetic points was 0.60164 mm when the **shelf** used the recorded QR corners. Keep that shelf camera estimate throughout. Replace only the **portal** observations.

1. Use the same camera, intrinsics, 1280 × 720 pixel image, upright square and domain transform as the [geometry proof](../../docs/domain-proof.json). The primary condition is a 160 mm ink square centred at (0.35, 0.55, 0.04) shelf metres, aligned with the shelf axes, with no sampling shift.
2. Render the existing [SL1:TL pattern](../../scripts/markers.py) on an evenly lit white card with the four-module quiet zone. The square size is the 21-module data region, excluding white margins. The remaining background is an even grey level of 128. Project by inverse pinhole mapping with 8 × 8 uniform subpixel samples per pixel and round the mean to the nearest integer. No synthetic noise, optical blur, distortion or compression. The label is a local stand-in with no Auki location identity.
3. Read the entire luminance image with the [shipped QR Lab WASM wrapper](../../ui/markerGeometry.ts), once, at native resolution. Require only the single TL payload and no duplicate. Use the measured quadrilateral in returned order, including the wrapper’s half-pixel conversion to image-edge coordinates. Reject a missing, ambiguous, out-of-bounds or misordered square. This single-label experiment bypasses the four-card shelf acceptance step. No artificial enlargement or guessed corners.
4. Give those four measurements to the same OpenCV IPPE Square calculation used in the [Auki Python method](https://github.com/aukilabs/auki_robotics_domain_calibrator/blob/a38b91f1764a08ba1ec43fd01fd6a73043af4645/python/domain_calibrator/marker_calibrator.py#L82-L106). Reject a failed solve or a point behind the camera. Use the known portal centre, orientation and size. Compose the two camera estimates as before. Score the largest 3D discrepancy across the five previously specified points. Also record corner error against the projected square for diagnosis. The detector and pose selection receive no true image coordinates or expected 3D answers.
5. Repeat for ink sides 80, 126, 160 and 240 mm. At each size use the sixteen combinations of horizontal and vertical sensor offsets 0, 0.25, 0.50 and 0.75 pixels. Shift the known principal point consistently in rendering and solving. The nominal trial counts once. These are 64 raster variants of one geometry. Report failures separately and the minimum, median and maximum of the per-image worst errors for the valid solves. Add blank, wrong-label and duplicate-label controls at the nominal phase. Do not replace missed observations.

## Results

**The largest error rose from 0.602 mm with ideal corners to 1.793 mm with measured corners** in the primary 160 mm image. The largest corner displacement was 0.079 px. Shifting ideal corners with the principal point reproduced the 0.602 mm baseline at all 16 offsets.

Every label decoded and yielded a pose. The blank, wrong label and repeated TL were each rejected. The table reports the worst of five 3D point errors per image, then summarizes those 16 values for each side length.

| Ink side | Solves | Minimum | Median | Maximum |
| ---: | ---: | ---: | ---: | ---: |
| 80 mm | 16/16 | 2.730 mm | 5.898 mm | 1004.668 mm |
| 126 mm | 16/16 | 0.704 mm | 1.689 mm | 3.912 mm |
| 160 mm | 16/16 | 0.771 mm | 1.611 mm | 2.371 mm |
| 240 mm | 16/16 | 0.543 mm | 1.041 mm | 1020.108 mm |

### Why two estimates missed by over a metre

After scoring, we examined the two images whose worst error exceeded one metre. [OpenCV IPPE Square](https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html) can return two poses for four corners on a plane. The primary solve picked the pose with smaller image residual in each case. Both poses put all four corners in front of the camera. RMS here is the square root of the mean squared **2D distance** between the four measured and reprojected corners.

| Ink side and (x, y) shift in pixels | Largest measured corner error | Selected RMS | Selected worst 3D error | Other RMS | Other worst 3D error |
| --- | ---: | ---: | ---: | ---: | ---: |
| 80 mm (0.75, 0.25) | 0.889 px | 0.205 px | 1004.7 mm | 0.240 px | 34.8 mm |
| 240 mm (0.25, 0.50) | 7.489 px | 0.593 px | 1020.1 mm | 2.256 px | 115.7 mm |

For the 80 mm label the measured A1 domain point maps back to (0.423, 0.505, −0.346) shelf metres. Its true shelf coordinates are (0.720, 0.570, 0). That would put the product 35 cm behind the shelf face. The smaller image residual hid a large tilt error. The alternative pose is a diagnostic chosen with hindsight. All scores retain the original selection.

A decode and a small image residual alone give too little evidence for product placement. Check independent measured points across the shelf and away from its face. Withhold a row assignment if the registration is ambiguous. This experiment uses one noiseless pinhole view, one label pattern and known dimensions. It gives no field error rate, optimum print size or validation of a physical Auki portal. No live domain or customer footage was used.

### Reproduce the experiment

Run from the project root in the [project environment](../../docs/reproduction.md) with Node 24.

```sh
python -m tools.domain.portal
python -m tools.domain.portal --rerun
python -m pytest -q tools/domain/portal_test.py
```

The first command verifies the [record](../../docs/domain-scan.json) and recomputes the geometry. The second renders all 67 images and runs the [same scanner](../../spatial/markers/src/lib.rs) with [Auki QR Lab](https://github.com/aukilabs/qr-lab/blob/c99d6ca46657c0995b3a323138794f56db549a9e/crates/qr-lab-qr/src/refine.rs) through the [Node reader](portal.mjs). Tests include that rerun. A separate offline comparison with the pinned Auki Python `Calibrator.camera_pose` above reproduced all 320 point errors to the recorded precision. We supplied the measured corners directly, skipping its pyzbar decoder and SciPy averaging.

`scan.rows` lists increasing size, then increasing vertical shift with horizontal shift varying fastest, then the three controls in protocol order. Corners run clockwise from top left. The [Python replay](portal.py) checks separate digests for the protocol, the first report and the expanded report with post-hoc diagnostics. In each pose, `domain_points_m` maps the known shelf points forward and `shelf_points_m` maps the known domain points back. Both arrays follow the [proof order](../../docs/domain-proof.json) of A1, B1, left, right and aisle. Each 4 × 4 matrix multiplies a column vector.
