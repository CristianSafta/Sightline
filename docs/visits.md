# The right total can come from the wrong photo

In **Photos → Compare surveys → Moved products**, watch Blood orange move from A2 to A1. In the second layout Gaze-LLE assigned it one look. The animation script also had one. **The estimate and the target came from different photos.**

| Later layout | Scripted target | Gaze-LLE | Astra in Codex |
| --- | --- | --- | --- |
| Photo 6 · 12.75 s | A2 · Raspberry | A1 · Blood orange | Unknown |
| Photo 7 · 15.25 s | A1 · Blood orange | Unknown | Unknown |

Select **Script** to highlight the intended cell, then **Estimate**. Under the product table, choose a name and follow the links to the pictures counted for it or the pictures that targeted it. Those links use the public synthetic experiment. Stored operator surveys cannot recover individual pictures.

## What moved?

The [plan](visits-protocol.md) fixed the two renders, moments, grid, checks and product before collecting new answers. Six products moved one position left within their row, wrapping at the edge. The character repeated the same movement. The product names belong to the layout. A reader selected a grid cell, outside or unknown.

Gaze-LLE gave two photos to the shelf in each layout. The table uses **all eight analyzed pictures per layout**, including unknowns, transitions and looks away. Changes are percentage points.

| Product | Positions | Earlier at old position | Earlier at destination | Later at destination | Move name on earlier counts | Change at destination | Total change |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Green apple | A1 → A3 | 0 | 0 | 0 | 0 | 0 | 0 |
| Blood orange | A2 → A1 | 2 | 0 | 1 | −25 | +12.5 | −12.5 |
| Raspberry | A3 → A2 | 0 | 2 | 1 | +25 | −12.5 | +12.5 |
| Oat milk | B1 → B3 | 0 | 0 | 0 | 0 | 0 | 0 |
| Almond milk | B2 → B1 | 0 | 0 | 0 | 0 | 0 | 0 |
| Coconut milk | B3 → B2 | 0 | 0 | 0 | 0 | 0 | 0 |

At A1, the earlier zero belonged to Green apple. Moving the name on the earlier counts costs Blood orange 2/8. Switching to the later counts at A1 gives back 1/8, entirely from the error in photo 6. The total is a drop of 1/8. Holding the later counts fixed instead gives another split. Neither split measures the effect of moving stock.

There were five unknowns per layout. If accepted choices stay fixed and unknowns could go anywhere, the change for Blood orange spans **−75 to +50 percentage points**. Errors in accepted choices are outside that calculation. The default example opens on Gaze-LLE to show the mismatch. Switch to **Astra · Codex** to inspect the second method.

## Could Astra give a more detailed answer?

On the original eight normalized pictures, the [two-row survey](batch.md) had four upper-row calls, one outside and three unknowns. We checked that the input bytes, head boxes and shelf corners matched. On the six-cell task, separate Astra readers gave **zero shelf assignments, one outside and seven unknowns** on each layout. Every product has zero assigned photos and a possible change of −87.5 to +87.5 points if only unknowns vary. The inputs changed in several ways, including the drawn grid, question and reader. There is no evidence here that people ignored these products.

| Workflow | Layout | Correct on 6 stable targets | Wrong | Unknown on stable targets | All photos outside | All photos unknown |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Astra · Codex | Original | 1 | 0 | 5 | 1 | 7 |
| Astra · Codex | Rotated | 1 | 0 | 5 | 1 | 7 |
| Gaze-LLE · Intel | Original | 3 | 0 | 3 | 1 | 5 |
| Gaze-LLE · Intel | Rotated | 2 | 1 | 3 | 1 | 5 |

All 16 local head suggestions were reviewed and kept. Overlaps with the projected head ranged from 0.683 to 0.909. Marks changed slightly between renders at all eight instants. Each workflow used the same normalized picture and head box for a given instant and layout. Gaze-LLE changed one of eight decisions. Astra changed none, largely by withholding. The two turns at photos 3 and 8 stay in the totals and outside the six stable targets. No photos were excluded.

Each Astra reader received one marked image and its prompt in a separate Codex session. All 16 first answers parsed. Each import remains unverified. No paid API was used.

## What survived a restart?

Both estimators ran through the installed app with the same QR-calibrated shelf, the local detector, eight explicit confirmations per layout and no cloud key. The browser driver verified both guide archives byte for byte and imported the first replies in reverse order. It reused the original survey grid, updated the product names and saved four aggregate reports to SQLite. The dates are **fictional store-local windows** of one minute at 09:00 on June 1 and 2, 2026.

After restarting both server and browser, the driver downloaded all four Counts JSON files unchanged. Two whole-view queries matched two reports each, two exact June 2 windows matched one each, two gap windows returned none, and a seventh query for a different shelf returned none. Searching through the installed dialog recovered both pairs. The independent-event checkbox stayed unchecked. These renders repeat the same events.

![Search returning two Gaze-LLE reports from a four-report temporary library](images/visit-search.png)

The database check found no new image, video, study or observation records. The [published synthetic evidence](visits.json) is a separate research artifact. It contains the first choices, guide and image fingerprints, four count exports and seven queries. In the example, expand **Check the saved reports and scores** to download the exports and check their SHA-256 digests.

Run `uv run --no-sync python -m scripts.visit_score` from the project root to recompute these totals without a model or browser. The [full replay](reproduction.md#repeat-the-shelf-move) also rebuilds the guides and local estimates.
