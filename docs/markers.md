# Calibrating a shelf with four temporary markers

The question is whether a setup image can reduce the burden of clicking four shelf corners. This is a fixed-camera workflow. Use a separate empty-bay picture to define the plane, take the cards down and leave the camera, stock and lens settings unchanged for the shopper study. Review the proposed grid over the study before accepting it. This cannot verify that the camera stayed in place.

After a successful scan, expand **Check shelf dimensions against the cards**. The [scale study](scale.md) uses the four printed QR fields to cross-check the measured shelf dimensions. Enter the actual ink width, excluding the white border.

## Evaluation plan

The scanner and criteria below were chosen after a development render at six samples per pixel, before evaluating the final 24-sample render. The preview decoded all four tags with Auki QR Lab. A whole-image OpenCV multi-code call did not recover all four in this preview. An independent OpenCV tile sweep did. This does not rank the libraries.

- Use the final 1280 × 720 Blender image from the same shelf and physical lens as the motion study. Place the centres of four 174 mm square paper cards on the reference corners. The encoded QR field is 126 mm wide. Use fixed labels `SL1:TL`, `SL1:TR`, `SL1:BR`, `SL1:BL` with no links or operator data.
- Run the actual compiled Auki QR Lab adapter independently on the whole image at widths 1280, 960, 640 and 480, maintaining aspect ratio. Try lossless input and JPEG at quality 90 and 60 at each width. Resize with OpenCV area filtering, then compress. Report every result. Treat the 12 inputs as variants of the **same rendered image**.
- Check for missing and duplicate markers. Blank one tag at a time, add a copy of one tag to a free region, and try a clean image containing no marks. No negative control should produce a usable calibration. An unrelated payload never supplies a corner.
- Use the robust fast single-frame preset with refinement on the source, keeping its original fallback if an edge cannot be refined. Use the intersection of the diagonals of the four detected ink corners. QR Lab uses integer pixel centres. Add half a pixel per axis before normalizing to the image-edge coordinates used by the Blender reference. Check orientation, convexity, normalized area, order and the image boundary. Reject an incomplete set. Never substitute a guessed corner.
- On accepted trials, compare the centres against the known marks at the master resolution. Run the same Auki PnPLab pose recovery as in [the spatial experiment](spatial.md). Report the maximum mark displacement and camera position error. This does not use a survey of manual clicks. The comparison available is with [simulated marking error](pose-results.json), which omits systematic measurement error, lens distortion and motion between images.

The reference coordinates enter negative-control generation and scoring only. The scanner has no access to the reference corners. Keep failures, including rejected inputs at low resolution. A printout that decodes on a computer is insufficient to qualify a camera or establish field precision.

## Follow-up plan

The [first pass](marker-results.json) found four tags on all three full-size versions and no complete sets at the three smaller sizes. Allow one additional scan after a missing-tag result. Enlarge the same luminance array with bilinear interpolation by at most 3×, capped at 1920 pixels on the long side. This re-expresses the visible edges at a scale the detector can process. It adds no optical detail.

Never rescue an explicit duplicate, invalid geometry or unsupported frame. Do not merge partial grids. Require all four markers in the second scan. Reject a previously detected centre that moves by more than three source pixels. Keep the original successes without rescanning. Report this follow-up beside the initial pass, on every input and all the negative controls. A development result on the same image needs confirmation on new captures.

## Results

The [retry](marker-retry.json) recovered six of the nine originally failed cases. It left all three successful cases unchanged. Both procedures rejected all six controls, including the duplicate even though the other three codes were readable. Here each cell covers one lossless and two compressed versions.

| Width | First pass | With retry | Largest centre error at master size | Camera position error |
| --- | ---: | ---: | ---: | ---: |
| 1280 | 3 / 3 | 3 / 3 | 0.50 px | 2.52–2.58 mm |
| 960 | 0 / 3 | 3 / 3 | 0.19 px | 0.73–0.84 mm |
| 640 | 0 / 3 | 3 / 3 | 0.30 px | 0.82–3.28 mm |
| 480 | 0 / 3 | 0 / 3 | No fit | No fit |

The full-resolution lossless setup had a 0.481 px maximum centre error and 2.56 mm camera error. These small errors rely on exact card placement and known intrinsics in a single ideal scene. A smaller file doing better in one row gives no reason to downsample a field capture. The study uses OpenCV luminance and JPEG reconstruction. The browser uses its own image decoder and integer luminance. The same scanner consumes the resulting bytes, so expect some numerical differences.

## Operator workflow

1. In any sample, open **3D shelf → Scan four QR cards**. Inspect all four outlines on the separate setup photograph. Choose **Use in 3D view** to project the resulting plane over the study.
2. For your own authorized capture use **Use QR cards** in the shelf editor. Download [the four A4 cards](../demo/registration/Sightline-cards.pdf) and print at actual size. Each label names its corner as seen in the image. Align each card centre to the intended corner and keep every margin visible. The card size affects readability. The measured distance between card centres sets the shelf scale.
3. Use a sharp setup image with the same framing as the study. The browser accepts JPEG or PNG up to 16 MiB and 26 megapixels. Its scan is capped at 1920 pixels on the longer side. It checks aspect ratio, which cannot detect a change of zoom, lens or camera position.
4. Check the proposed grid before choosing **Apply four corners**, then inspect the grid against the actual study. Redo the setup or mark by hand if anything moved. A missing or repeated mark blocks automatic placement. The setup image stays in the tab. Applying the grid uses just four coordinates.

These are local calibration labels. They carry no location, domain or shopper identifier. They are unrelated to any deployed store infrastructure.

## Reproduce the measurements

Install the [locked Python dependencies](reproduction.md) with OpenCV and Node 24. The compiled [QR Lab adapter](../spatial/markers/src/lib.rs) is included. The conversion from integer-centred pixels follows [QR Lab's edge refinement](https://github.com/aukilabs/qr-lab/blob/c99d6ca46657c0995b3a323138794f56db549a9e/crates/qr-lab-qr/src/refine.rs).

```sh
uv run --no-sync python -m scripts.markers --trials
node scripts/marker-study.mjs
node scripts/marker-study.mjs --retry
```

The two Node commands compare every row with the published JSON. Add `--write` only when deliberately creating new records. The browser check in [the spatial guide](spatial.md) scans the bundled PNG with networking disabled. The installed app test in [registration.spec.ts](../e2e/registration.spec.ts) also checks the separate setup input.

To regenerate the cards, run `uv run --no-sync python -m scripts.markers` then `uv run --no-project --script scripts/cards.py` after installing the UI fonts with pnpm. To re-render the setup, first prepare the [scene artwork](scene.md) and the cards, then run `uv run --no-sync python tools/scene/markers.py`. The result goes to `.local/marker-art/setup.png` and leaves the reviewed fixture in place. See [the solver guide](spatial.md) for rebuilding the two WebAssembly modules.
