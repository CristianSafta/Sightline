# Two shelf heights, one robot stop

**A location can help a robot reach the display while still telling you nothing about which row to inspect.** The two invented positions on this display have the same X and Z. Their heights differ by 38 cm. Auki’s [Cactus search client](https://github.com/aukilabs/auki_robotics_cactus_search/blob/ada5deaa13f93bcfbe7e6c0d3dc1ed1ff1e793b3/python/cactus_search/api_client.py#L82-L156) supplies a product position by SKU. The [navigation point](https://github.com/aukilabs/auki_robotics_map_utils/blob/aeae71da614171449efa90d38caa840d9330f7f6/README.md#L93-L104) serves a different purpose. This example puts both on the same [synthetic shelf](batch.md).

## Try it in a minute

1. Choose **Map a product** on the opening photo screen. Switch to **Lower pack**. The target drops into B1 while the stop stays at (8.4, 5.28) m. Astra assigned zero of eight photos to this row. **Why zero?** takes you to a scripted lower-row look that Astra left unresolved. A row count cannot identify a particular product.
2. Choose **Reverse depth**. The four measured corners still line up. A witness 24 cm in front of the shelf would appear 155 pixels away from its expected location. The resolver withholds the row.
3. Choose **Why a marker missed by a metre**. In one example, a better fit to the measured image corners hides a worse 3D estimate. Switch to **Other pose**. Then change **As surveyed** to **Both off by 8 cm**. Even two markers can agree with one another and disagree with the store.
4. Return to **Map a product** and choose **Review a shelf visit** for a [separate example](inspection.md) of acting on a new photo. That exercise has its own fixture, plan and evidence.

Two further checks use the same tools. Open **Try real robot photos** in the marker test to [measure a robot turn](robot.md) from one and four tags. Or choose **Place survey counts** to [move a product between two layouts](store-map.md), inspect the failed join with an old plan and download the resulting 3D shelf.

## What actually runs

The [browser view](../ui/DomainCamera.tsx) checks the image bytes and runs the shipped Auki PnP Lab WebAssembly build on corners previously read by Auki QR Lab. The input photograph is from the eight-picture walkthrough. The two product points are example front-of-display coordinates. They are neither outputs of a gaze model nor an identification of the visible packaging. The [shared resolver](../ui/domain.ts) runs in the browser and in Node 24 without additional packages.

```sh
node scripts/map-product.mjs --demo top
node scripts/map-product.mjs --demo bottom
node scripts/map-product.mjs --demo partial
node scripts/map-product.mjs docs/domain-example.json
```

Exit 0 means one zone, 2 means a valid request with no defensible assignment, and 1 means a malformed or unreadable input. To use a separate raw response, set `positions` to an empty object in your copy of the [example](domain-example.json) and run `node scripts/map-product.mjs context.json positions.json`. The second file is a map keyed by SKU with numeric x, y and z. Keep real identifiers out of shared results.

In the browser choose **Example input**, edit a local copy and use **Open location JSON**. These files stay in the tab. An imported survey gets its own grid with no sample photograph or sample attention counts. Set the upper product's y to 1.435 m. Its margin just reaches the divider and the assignment is withheld. At 1.436 m it clears the divider by 16 mm and returns A1. This is a useful boundary test, not a claim to millimetre accuracy.

## What the caller must know

* Use one explicit domain ID, fixture and effective plan revision on both sides. These are caller assertions. The raw position map carries no proof of those associations. A matching planogram is insufficient to [identify a fixture](fixtures.md).
* Confirm the coordinate convention, units and meaning of the product point. Sightline requires a front-of-display point in a right-handed metric domain. The pinned public client code substituted zero for a missing axis in a [local test with mocked HTTP](../tools/domain/SOURCES.md). Inspect field presence in the raw mapping. A genuine zero is a valid coordinate. No live lookup, authentication, task, robot command or store write is included.
* Give the shelf width and height, a regular grid of one to four rows and columns, front corners clockwise from top left, and an **independently measured** point at least 10 cm in front. Shelf X runs right, Y runs up and Z points into the aisle from the lower left. The demo's domain coordinates are (8 + Z, 1.04 + Y, 6 − X) metres.
* The resolver constructs a rigid basis from three corners and checks all four. This example permits up to 10 mm corner discrepancy, 20 mm witness discrepancy and 50 mm distance from the front plane. It adds the larger measured discrepancy to the declared uncertainty margin. A margin touching an outer edge, row, column or depth boundary withholds the result. These are engineering choices for a demonstration. They do not model correlation, camera drift or uncertainty in a real survey.
* Use UTF-8 JSON under 128 KiB per file, up to 512 product entries. The [command](../scripts/map-product.mjs) and UI reject duplicate fields, unsupported metadata and nonfinite coordinates. The export is limited to the selected identifiers, coordinates, checks and decision. Do not include credentials. No reader checks whether a submitted survey is authentic.

## A clear label can still give the wrong pose

The [geometry proof](../tools/domain/SOURCES.md) composes an independently estimated shelf pose with a known marker in an invented domain. With exact marker corners and measured shelf corners, the maximum discrepancy over five known points was 0.602 mm. Omitting the OpenGL to OpenCV camera conversion left the rotation determinant intact but moved every point more than 5 m.

Then we [rendered and decoded the label](../tools/domain/PORTAL.md). In the nominal 160 mm case the worst error rose to 1.793 mm. All 64 variants of one synthetic view decoded. Two placements missed by over 1 m. On the 80 mm outlier, the solver's choice had 0.205 px image error and 1004.7 mm worst 3D error. The alternative had 0.240 px and 34.8 mm. Neither met 15 mm. That second estimate was inspected **after** scoring. [IPPE can produce two poses](https://github.com/tobycollins/IPPE/blob/3304dfa40c7cbd046ba0d540b8b1143283c83f4e/README.md#L67-L80) for a flat target. Picking whichever answer is closer to hidden reference points is unavailable in practice.

## A new test with two markers

We [fixed a follow-up protocol](anchor-protocol.md) before rendering a different set of images. A stationary pinhole camera sees four shelf markers, then separately two reference markers 22 cm apart in depth. The two exposures allow the renderer to reuse local QR labels. We repeat this at 30 positions, three sampling shifts and three sizes of the first reference square. These 270 trials are correlated variations. The earlier two metre-scale failures are absent from this set.

A registration counts as useful only if **all five** point errors are at most 15 mm. The largest column is the worst accepted 3D error. The over-50 column is a subset of the misses.

| Method | Within 15 mm | Misses | Withheld | Over 50 mm | Largest |
| --- | ---: | ---: | ---: | ---: | ---: |
| One marker, no image check | 202 | 31 | 37 | 8 | 842.44 mm |
| One marker, 0.5 px RMS | 202 | 31 | 37 | 8 | 842.44 mm |
| Also require error ratio ≤ 0.2 | 168 | 3 | 99 | 0 | 20.12 mm |
| Also check parallel normals | 202 | 23 | 45 | 1 | 60.24 mm |
| Also check one independent point | 193 | 11 | 66 | 0 | 33.82 mm |
| Fit both markers together | 233 | 0 | 37 | 0 | 5.65 mm |
| Known parallel mount and offset | 233 | 0 | 37 | 0 | 2.58 mm |

Nine of 90 shelf exposures missed a card. Eleven of 270 pair exposures missed the first reference marker. One pair miss coincided with an unavailable shelf pose. All 37 rejected combinations count against coverage. The eight large one-marker errors came from seven camera positions.

**Two methods cleared the preregistered threshold for a physical trial.** At least 80% of all placements had to be useful with no accepted miss beyond 50 mm. The joint fit and fixed mount both reached 233/270 (86.3%). The latter has extra physical information. These results depend on exact synthetic sizes, known optics, locked exposures, no motion, neutral backgrounds and accurate surveyed coordinates. The [ratio rule](https://docs.photonvision.org/en/v2025.3.2/docs/apriltag-pipelines/3D-tracking.html#ambiguity) was borrowed from AprilTag practice. It reduced errors at a substantial cost in coverage.

## When the survey itself is wrong

Move only the second entry by 80 mm toward the aisle. The joint fit now rejects 218, but all 52 released placements miss by more than 50 mm. Move both entries identically. **All 233** previously accepted joint fits still pass and all miss by more than 50 mm. The image cannot tell that their shared origin changed. Even the fixed mount accepted 95 inaccurate fits when its standoff was entered as 80 mm instead of 40 mm.

A second surveyed marker helps with ambiguous camera poses. A check measured independently from the actual fixture is still necessary. A witness derived from the same incorrect survey can agree perfectly. The app's imported-file resolver uses the explicit corner and witness measurements. It never substitutes a recorded test pose for those inputs.

## Reproduce

The [raw observations](../tools/domain/anchor-observations.json), [scores](anchor-results.json), [rasterizer](../tools/domain/exposures.py), [reader](../tools/domain/anchors.mjs) and [pose comparison](../tools/domain/anchors.py) ship in the source bundle. Use the [project environment](reproduction.md) with Node 24. The final suite includes the raster and WebAssembly reruns.

```sh
python -m tools.domain.audit --rerun
python -m tools.domain.portal --rerun
python -m tools.domain.anchors
python -m tools.domain.anchors --rerun
python -m pytest -q tools/domain
pnpm exec vitest run ui/domain.test.ts
pnpm exec playwright test e2e/domain.spec.ts
```

The [optional compatibility test](../tools/domain/SOURCES.md) uses independently obtained pinned Auki sources. It supplies in-memory HTTP responses, substitutes unused authentication, decoding and averaging dependencies, and checks Auki's actual Python parsing and camera calculations. This is independent engineering work. No field accuracy claim or Auki endorsement is implied.
