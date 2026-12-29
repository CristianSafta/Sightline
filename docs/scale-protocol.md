# Measuring a second length on the QR cards

## Question

Can the printed size of the four QR fields reveal a 5% mistake in the entered dimensions of the shelf? The existing calibration already uses the four card centres to set the plane. A scale test needs a physical length outside those four point correspondences. Use the measured side of the square ink field, excluding its white border. On the synthetic shelf the field is 126 mm and the card is 174 mm.

Fix this plan before measuring the edges in the existing scanner trials or rendering the additional fixtures. This is a development check in one synthetic scene. The earlier detector and pose studies used the original view. Results on these views cannot set a field tolerance.

## Measured quantities

1. Run the unmodified Auki QR Lab WebAssembly scanner, including the existing retry. Use the four diagonal intersections in TL, TR, BR, BL order. No detections are added by hand. A missing, repeated or invalid card makes a measurement unavailable.
2. Use those centres to compute the inverse planar map from the image into the shelf rectangle. Transform the four ink vertices of each identified card into millimetres, including the portions outside the rectangle. Use no camera intrinsics, camera pose or rendered vertex positions.
3. Record all sixteen edge lengths, their range and median, and the per-card medians. Also average the two opposite, consistently directed edge vectors on each axis of the card. The length of the two horizontal components together estimates the field side along shelf width. The corresponding vertical components give the height estimate. This is invariant to rotation of a square card in the shelf plane. Use the median of four estimates on each axis. For an even sample the median averages the middle two values.
4. Compare with the measured ink side. For each accepted frame evaluate the nominal 1.44 × 0.76 m dimensions, both dimensions scaled by 1.05, both scaled by 0.95, width only scaled by 1.05 and height only scaled by 1.05. Report signed percentage errors and the largest individual edge error. Keep every unavailable case. A measured discrepancy is a reason to check the setup. Do not automatically alter the input dimensions, marks or exports.

## Controls and interpretation

- Verify numerically on exact projected squares, including non-axis-aligned marks and rotation. An ideal 126 mm field should read 126 mm, 132.3 mm and 119.7 mm at the three uniform scales. Check distorted, singular and inconsistent inputs. Compare the browser calculation with an independent OpenCV implementation.
- Use the [existing twelve image variants and six negative controls](markers.md) with the same decoded bytes. The variants share a single render. None of the negative controls should produce a scale estimate.
- Use three new camera positions in the same Blender aisle. Aim at the centre (0, 0.015, 1.42) in Blender space. Use positions (0, 2.75, 1.42), (1.15, 2.65, 1.75), and (−0.90, 2.75, 2.40) in metres, full 1280 × 720 images, horizontal 36 mm sensor and 44 mm lens. Keep the rendered four fields co-planar and the original packaging and lighting. Use 24 samples per pixel. Run the original lossless images without resizing. No selection or retries based on the outcome.
- On the first camera also render three print controls with the same centres. Shrink all four ink fields uniformly to 95%, shrink only the top left to 90%, and move the whole top right card 40 mm toward the aisle while keeping the other cards flush. Use the nominal reference size first. On the all-small trial also enter the actual 119.7 mm print size. Small cards on an overstated shelf can cancel a real scale error. A median alone can hide one bad card.
- On nominal flush cards, count how often the measured **axis** discrepancies on perturbed dimensions are closer to the intended ±5% shift than to zero. The dividing line is 2.5 percentage points. For unchanged dimensions count how often the absolute discrepancy exceeds or equals 2.5%. List ambiguous ties separately. Keep size perturbations and image variants paired within each render. Do not extrapolate to other cameras or use this midpoint as an acceptance threshold in the product.

The ink corners and their centres come from the same scan. Print scaling, mounting offsets, non-planarity, distortion, pixel sampling or a changed camera can all confound the check. The test cannot recover truth about a shopper, validate lens parameters or locate a camera in a store.
