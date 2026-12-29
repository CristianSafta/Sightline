# A shelf you can place in a 3D scene

The [GLB exporter](../ui/glb.ts) turns a photo survey or video run into a labelled panel at the measured size of the shelf. Open the file in a local [glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html) viewer. Face the panel from the aisle. Each zone is a separate mesh that a viewer can select by its ID.

## Read the map

**Photo counts.** Each panel shows the number of photos assigned to its zone. Bars and percentages divide by **all analyzed photos**, including outside and unknown answers. A skipped file never enters the denominator. In the [eight-picture batch](batch.md) four upper-row assignments produce a 50% bar. The lower row has zero assignments. One photo was outside the bay and three were unresolved. A count of four can include four pictures of the same person.

**Video time.** The large number is the time assigned to that zone. The bar and percentage use **the entire clip** as the denominator, including looks away and unknown intervals.

Colour is relative to the largest zone share in each file. Use the printed values to compare different runs. Two equally bright cells from different files can represent different shares.

If every result is unknown, the face is striped and labelled **Unresolved**. Clear looks away can leave every cell at zero. A zero records no assignments and cannot establish that the shopper ignored that product.

## Coordinate system and contents

### Shelf-local exports

The origin is the lower left corner of the front face. In metres, +X goes right as you face the display, +Y goes up and +Z points toward the aisle. Zone surfaces lie at Z = 0. The thin backing extends behind the panel and is for display only. Row A is at the top and column 1 is on the left. The synthetic bay is 1.44 m wide and 0.76 m high. Align this surface to a known shelf before using the model in another coordinate system. Exporting it does not register it to a store or an Auki domain.

Read `scenes[0].extras.schema` before using a number. Both formats provide measured dimensions, axes, grid size, method, synthetic flag, colour scale and unresolved flag. A node’s `extras` contains its zone ID and full zone name. The units and totals depend on the schema.

| Schema | Scene totals | Zone values |
| --- | --- | --- |
| `sightline-photo-shelf/1` | `unit` is `photos`. The analyzed total `photos` equals `on_shelf` + `off` + `unknown`. When the original selection is known, `selected` equals `photos` + `skipped`. | Integer `count` and `share_of_photos` from 0 to 1 |
| `sightline-shelf/1` | Milliseconds. The clip total `duration_ms` equals `on_shelf_ms` + `off_ms` + `unknown_ms`. | Integer `duration_ms` and `share_of_clip` from 0 to 1 |

The [photo converter](../ui/photoShelf.ts) marks the bundled example and practice photo with `synthetic: true`. Other surveys and opened files have `synthetic: null`, since the app cannot tell what produced a picture. Opened files carry an unverified method label. Renaming a model in a file cannot give it the provenance of a bundled result.

An embedded PNG contains the labels, bars and cell colours drawn locally. Long names may be shortened on the face. [Unlit materials](https://github.com/KhronosGroup/glTF/blob/main/extensions/2.0/Khronos/KHR_materials_unlit/README.md) preserve label contrast in supporting viewers.

The file contains no shopper image, camera, study identifier, calibration points, observation period, timeline or individual decisions. Zone names are visible and stored as text. Keep personal details out of them. Totals from a small sample can still disclose individual behaviour.

The browser’s projected preview and the file share one label renderer. For very thin rectangles the exporter extends the cell colours at each end, keeping the text in a central strip. The preview applies the same mapping before projection. Small text may require zooming in a viewer.

### Optional placement in a store

Choose **Placed GLB** after matching a fixture plan to a photo report. The [exporter](../ui/placedGlb.ts) sets `scenes[0].extras.schema` to `sightline-placed-shelf/1`. It keeps the photo totals, denominator, grid, local axes and dimensions described above. It removes custom zone names before drawing the PNG and omits the method label. Each zone has only `id`, `count` and `share_of_photos` in its `extras`. The scene’s `synthetic` flag is `true` for a declared synthetic example and `null` for unknown provenance.

Check the layout before overlaying this file on another model. The single scene root, `domain_from_shelf`, carries `domain_id`, `fixture`, `revision` and `verification: "caller-declared"` in its `extras`. Keep these IDs non-personal. Anyone with the file can read them and recover the shelf’s position. The exporter checks the supplied transform mathematically. The caller remains responsible for matching the store, layout revision and physical measurements.

The root’s `matrix` transforms local shelf coordinates into the supplied right-handed store frame in metres. Its four columns are the right, up and aisle unit vectors followed by the lower-left front corner. The last row is `[0, 0, 0, 1]`. This follows [glTF 2.0 §§3.4, 3.5.3 and 5.25.4](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html). The root’s children are the zones in row order followed by the backing. A glTF loader applies the placement to all of them. Applying the matrix again would move the shelf twice.

For the [synthetic fixture plans](fixture-plans.json), the corner is at `[8, 1.04, 6]`. Walking right along the 1.44 m panel decreases store Z to 4.56. Stepping 0.24 m into the aisle increases store X to 8.24.

The [placement tests](../ui/placedGlb.test.ts) run the Khronos validator and import the files in Three.js to check zone centres, face normals and the back of the panel after rotation. For the [four saved surveys](visits.json), they also cast the six rays from each **Surface probes JSON** into the corresponding GLB. The first surface each ray hits must agree with **Map JSON** on the zone ID, centre, four corners and photo count. Run `pnpm exec vitest run --dir ui ui/placedGlb.test.ts` to repeat the checks.

## Verify the file

Run `pnpm exec vitest run --dir ui ui/glb.test.ts` after installing the app dependencies. The [tests](../ui/glb.test.ts) inspect the binary layout, front faces and winding, extreme proportions, unknowns, rounding, field selection and error handling.

The [independent check](../scripts/check-glb.mjs) also needs Chrome with WebGL support. The two verification tools are locked development dependencies. Neither enters the application bundle. Run the full `pnpm verify` suite or just the GLB test.

```sh
pnpm install --frozen-lockfile
node scripts/check-glb.mjs
```

The check builds six video panels and two photo panels in network-disabled Chromium and runs the [Khronos validator](https://github.com/KhronosGroup/glTF-Validator) locally. Three.js independently imports each file and checks dimensions and zone order. For photos it also checks the scene totals and each zone’s count and share. The check samples colours on the standard grids and saves front and angled previews. The narrowest test boards measure 0.10 m × 20 m and 20 m × 0.10 m. Label textures are browser generated, so encoded bytes may vary.

### Does the exported panel line up with the bay?

The check solves two camera poses with [Auki PnP Lab](../ui/pose.ts). It compares projections of the imported mesh vertices with the original [Blender camera](../tools/scene/design.py). It also tests which zone a ray through each reference centre hits. Both renders use the empty synthetic bay as a separate background.

| Input to the solver | Centre rays hitting the correct zone | Maximum vertex displacement | Camera position error | Preview in `.local/glb/` |
| --- | ---: | ---: | ---: | --- |
| Original video, exact synthetic corners | 6/6 | 0.00049 px | 0.0050 mm | `registered.png` |
| Eight photos, [QR corners](batch-results.json) and [reopened counts](batch-replay.json) | 2/2 | 0.33800 px | 2.5623 mm | `photos-registered.png` |

The printed values come from this build. The QR row uses the corners recorded by the installed browser in that batch. [Separate scanner checks](markers.md) cover detection and resizing. Both rows share one ideal synthetic camera and known shelf dimensions. These tests check coordinate conversion and file interoperability. They cannot establish camera precision in a store or the accuracy of the attention estimates.
