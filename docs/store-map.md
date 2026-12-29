# Place a photo survey on a measured shelf

**The product moved. Which count goes with it now?** Open **Map a product → Place survey counts**. Blood orange moved from A2 to A1. Select **June 1 · Original**. Gaze-LLE assigned two of eight photos to A2. Choose **June 2 · Moved** and it assigned one to A1. Switch to **Astra · Codex**. Its June 2 result for A1 is zero with seven unresolved photos. The count belongs to a region. It cannot establish which product someone looked at, whether they touched it or what they bought.

The [two surveys](visits.json) contain actual recorded responses to synthetic photos. The [two plans](fixture-plans.json), product coordinates, store and dates are examples. This 2 × 3 grid is separate from the opening two-row replay. Neither the dates nor the responses establish a merchandising effect.

## Catch yesterday’s plan

With **June 2 · Old plan**, the dates, layout and expected label conflict. Sightline shows all three reasons and withholds the map and 3D file. **Use the June 2 plan** restores the matching setup. Select other cells and return to the product. **Trace the photo counts** opens the source comparison.

For an offline file test, expand **Reproduce this with files**. Save **Example plan** and **Example counts** for both days. In **Your survey**, open the example plan, check the simulated setup against its declaration and open the corresponding report. Then change only the report to the other day. Unchecking the declaration or replacing the report clears the previous map.

## Use a separate survey

1. Record the front surface, measured dimensions, active revision and [product position](domain.md). Confirm a physical off-plane point independent of the four corners. The navigation stop is optional and excluded from the plan.
2. Set up a fixed-view photo survey. Export **Grid JSON**. Save counts with the comparison setup, including the fixed view, layout and store-local start and end. Use only permitted images. Keep the original camera position and the exact grid file.
3. In **Your survey**, open **Location JSON** and **Grid JSON**, or enter from a successful imported location. Declare the expected fixed view, product layout, validity window and label in the product’s cell from your separate reference. Choose **Use this plan** and **Save plan**. A plan contains one product and no robot stop. It can be reused via **Open fixture plan**.
4. Confirm the physical display, grid and active plan belong together. Open **Counts JSON**. The [matcher](../ui/storePlan.ts) validates totals and checks the view, layout, time containment, photo dimensions, grid shape, exact camera corners and target cell label. No screen space coordinates are interpreted as store metres.

**Trust boundary.** Counts do not carry an independently verified fixture, domain or revision. The operator supplies that association. Two similar bays can share every field checked here. A copied plan or moved camera can still pass. All imported files stay in the tab. Reloading **Your survey** clears the files and leaves an empty setup. The example remembers its layout and reader in the link. The app does not contact a store, verify the active plan or command a robot.

## Inspect the output

| Download | Contents and purpose |
| --- | --- |
| Map JSON | Domain, fixture, revision, coordinate basis, grid dimensions, cell centres and clockwise corners, selected lookup cell and zone counts. Includes unknown and off-shelf totals. |
| Placed GLB | A metre-scale 3D panel with a domain transform. The scene stores aggregate counts and each cell stores ID, count and share of all processed photos. The labels use cell IDs. |
| Surface probes JSON | One offline test ray per cell, originating 24 cm in front of the measured face. Includes domain, fixture, revision and expected centre. No attention data. |

The [GLB](../ui/placedGlb.ts) uses a column-major parent transform with axes right, up, into the aisle and translation from the lower left. The [Spatial Computer check](../tools/spatialcheck/README.md) uses row-major matrices with local +Z pointing **at** the shelf. All six rays hit the intended synthetic cell at 24 cm using the pinned Auki handler locally. Transposing the matrix caused a miss. With an obstruction, the expected cell appeared only as the second hit. The viewer and exports do not require network access.

These three outputs omit source photos, camera marks, timestamps, product codes and product names. Domain and fixture identifiers, small counts and coordinates may still be sensitive. The input plan and report carry more detail. Keep them local unless sharing is appropriate. No customer identity is needed.

Run the [browser tests](../e2e/store-map.spec.ts), [file checks](../ui/storePlan.test.ts) and [ray replay](../tools/spatialcheck/check.mjs) using the [development setup](reproduction.md).

```sh
pnpm exec vitest run --dir ui storePlan
pnpm exec playwright test e2e/store-map.spec.ts
node tools/spatialcheck/check.mjs
```
