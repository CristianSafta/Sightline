# Would the difference survive another reading?

Open **Shopper → Counts → Compare reports**. Every comparison uses both complete reports. Filters in the underlying visit explorer stay separate.

## Two examples

**Same heatmap** starts with two pairs of scripted visits. Each pair has one first look and one reach per row. In Pair 1 both reaches go to the row of the first look. In Pair 2 neither does. With the original records, B minus A is −100 percentage points. Allow one visit to change and it can be as small a lead as 50 points. Allow two and the lead can disappear. The group can also become empty. Choose **Item out and back** and both pairs start at 100%.

**Same visits** compares two ways to read the same 14 animations. Separate readings show four returns among four visible lifts. Reading five pictures together leaves one clear return and three unclear endings. Ten visits in each report show no lift. The combined reading could give 1/4 if each unclear ending was held out, or 4/4 if each came back. A clip with no visible lift drops out of this question. Both reports can give 100%, so the readings do not establish a lower return rate.

Use **Open counts** to choose a Counts JSON on each side. In the installed app, **Saved reports** also works. Starting from a file or saved report puts it in A. **Swap reports** reverses the sign. Changing reports or questions resets the correction allowance.

## Which visits count?

| Question | Eligible visits | Yes |
| --- | --- | --- |
| Reach follows the first look | Both observations name a row | The rows match |
| Return after a visible lift | Item held out or returned | Returned |
| Return after an upper-row lift | Visible lift and reach to upper row | Returned |
| Return after a lower-row lift | Visible lift and reach to lower row | Returned |
| Visible lift | All visits | Item held out or returned |
| Item out and back | All visits | Returned |
| Upper row got the first look | First look names a row | Upper |
| Upper row got the reach | Reach names a row | Upper |

An upper-row reach and a lift in one visit do not prove which object was lifted. Use clips with one relevant action. **Held out** describes the end of the observation. A later return may be off camera. A visible lift gives no purchase information.

**Outside** means a visit cannot qualify. **Open** means a missing field could change eligibility or the answer. An unclear look has no effect on the lift question. An unclear reach with a definite return can contribute a yes or fall outside the upper-row group. It cannot become a no without a correction.

Each card shows the share before corrections. The slider changes the difference below the cards. The endpoint table shows the numerator, denominator and changes for one way to reach each end. Endpoints are attainable. With whole visits, some intermediate values can be impossible. For example 1/3 and 2/3 can fall on opposite sides of 1/2 without permitting equality.

## How the limits work

The general idea of retaining all answers consistent with incomplete observations is described by [Charles Manski](https://www.sciencedirect.com/science/article/pii/S0888613X04001124). The visit definitions and correction rule here are specific to Sightline.

1. [The browser](../ui/visitCompare.ts) expands each unclear field into all three named outcomes. It maps each complete visit to yes, no or outside. Keep every possible category for that visit. A known field stays fixed.
2. For the largest share, accept every possible yes and retain only the unavoidable no answers. A correction lets one visit take any complete assignment. Converting an unavoidable no to a yes improves the share at least as much as dropping it or adding one more yes from outside. The smallest share follows by reversing yes and no. If only optional inclusions remain, require one eligible visit to quote a share.
3. Divide the shared allowance between A and B in every feasible way. At each split take the largest B minus the smallest A, and the smallest B minus the largest A. Compare exact fractions. Report the extreme differences over all splits. A search finds the first allowance at which a clear lead could disappear with both rates defined.
4. Report a possible empty group separately. If either group could already be empty, the app will not claim an unconditional lead. A dash means a rate is unavailable. Zero means eligible visits exist and none answer yes.

The limits describe the recorded counts under those choices. They provide no sampling confidence level or probability of error. The calculation treats entries independently. If one recording appears twice, an error or a correction could affect both readings. Reports cannot reveal overlap or recover missing clips. Check windows, camera view, visit selection and reading procedure before comparing. There is no causal or population claim.

## Check a download

**Comparison JSON** includes both count tables, their source and reader categories, the definition, the allowance, the totals, both pairs of endpoints and the thresholds. It omits file names, timestamps, saved IDs, pictures and individual rows of footage. Small counts can still be revealing. Keep the file local when necessary.

From the project root, with Python 3.12, replace the last argument with the download path.

```sh
python -B -S -m scripts.visit_comparison "Sightline-comparison.json"
```

[The independent checker](../scripts/visit_comparison.py) reconstructs the categories using patterns over the 27 complete visits. For a proposed total in each category, it computes the largest shortfall relative to required or permitted counts. With three destinations every subset other than the empty and full sets is one category or its complement. The matching deficit gives the smallest number of visits that must change. It tries each possible positive denominator and recomputes the differences as exact fractions. It also checks the correction threshold and the previous allowance. This verifies the calculation. It cannot authenticate who made the report or whether the observations were true.

[The Python tests](../tests/test_visit_comparison.py) try every assignment on every collection of up to five category sets. [The browser tests](../e2e/visit-comparison.spec.ts) send actual downloads through the checker. With the project dependencies installed, `node scripts/check-reports.mjs` also replays 1,929 seeded exports across the eight questions, including 1,000 visits per side.
