# Would an error in eye position change which marker is steeper?

**H5 stays steeper in all 300 marker changes**, even if the estimated eye midpoint can shift independently by up to 20 mm in each photo. The smallest remaining difference exceeds 4.42° in both world and camera coordinates. The [turn study](turn-pairs-protocol.md) also uses a much narrower 1° tolerance to describe comparisons where the marker stays put. Those counts are more sensitive to the type of error.

[Sezer et al.](https://arxiv.org/html/2605.04770v1#S3.SS1) calibrated the eye midpoint relative to a tracked headband before recording. Their [collection code](https://github.com/GazeForHRI/Gaze4HRI/blob/778d39a1eb3b0249ee8d514b9786ad292a9d8d66/data_collector.py#L293-L341) uses the current head pose to infer its position. The same offset in head coordinates reproduces all six recorded midpoints for each person. This checks consistency. The [paper’s validation in Appendix S0-A](https://arxiv.org/html/2605.04770v1) measured tracking of a robot arm. The human calibration error and actual fixation remain unknown.

## Two ways to move the midpoint

**Independent** allows a different displacement in every photo. **Shared** uses one displacement per person, fixed relative to the head. In both cases the radius limits the total three-dimensional displacement. Keep the marker, head pose and camera pose fixed at their recorded values. The radii are hypothetical.

The **margin** is a lower bound on H5 minus H2 downward elevation across all 300 changes and both coordinate systems, rounded down. A control qualifies as **close** only if its difference stays within 1° in both systems for every allowed displacement under the bound. Each of 150 blocks has two controls. The 50 people contribute three blocks each.

| Radius | Independent margin | Close / 300 | Both close / 150 | Shared margin | Close / 300 | Both close / 150 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 mm | 7.180° | 242 | 107 | 7.180° | 242 | 107 |
| 1 mm | 7.042° | 228 | 99 | 7.156° | 241 | 107 |
| 5 mm | 6.490° | 87 | 18 | 7.059° | 227 | 96 |
| 10 mm | 5.800° | 0 | 0 | 6.931° | 203 | 82 |
| 20 mm | 4.420° | 0 | 0 | 6.627° | 125 | 33 |

At 10 mm the independent bound can no longer guarantee any control stays within 1°. The shared bound still guarantees 203. A lost guarantee leaves the actual angle uncertain. These calculations leave all reader comparisons and original labels unchanged.

## How the bounds work

Let `v = (x, y, z)` point from the eye midpoint to the marker in the coordinate system under study. Use metres and radians. Write `h = hypot(x, y)`, `r = ‖v‖` and downward elevation `f = atan2(−z, h)`. The radius `e` is smaller than each horizontal range.

- **Independent.** The largest angle between the original ray and a perturbed ray is `asin(e/r)`, from the tangent to a ball of radius `e` around the ray endpoint. Elevation changes by at most this angle. Add the two bounds for a pair.
- **Shared.** Let `R` rotate head coordinates into world coordinates. Let `C` rotate camera coordinates into world coordinates, or use the identity for world elevation. A local eye shift `d` changes the ray to `v − CᵀRd`. Its elevation derivative with respect to `d` at zero is `g = RᵀC(−xz, −yz, h²) / (hr²)`. Taking the difference first lets common effects cancel.

For the second-order remainder, the Hessian of elevation in the orthonormal radial, increasing-elevation and azimuth directions has a radial/elevation block with zero diagonal and off-diagonals `−1/r²`. The azimuth entry is `−tan(f)/r²` with no other cross terms. Orthogonal rotations preserve its norm. Throughout the displacement ball that norm is bounded by

`K = max(1, (|z| + e)/(h − e)) / (r − e)²`.

Taylor’s theorem therefore bounds the error of the pair difference by `e ‖g₂ − g₁‖ + e² (K₁ + K₂)/2`. Use the smaller of this and the independent bound. Subtract the error from the signed change margin or add it to the absolute control difference. Apply the tests before rounding.

## Reproduce

Run `python -B -S -m tools.turn_pairs.calibration` to check the digest, counts and nesting of the [public summary](turn-calibration.json). Each three-entry list counts blocks with zero, one or two qualifying controls. The [calculation](../tools/turn_pairs/calibration.py) needs the original private measurements for a geometric replay. After reproducing the [original frame selections](elevation-turn-protocol.md), run `python -B -m tools.turn_pairs.calibration --replay` with the project environment. Use `--work` to specify the directory containing `scales.json` if needed.

Derived from [Gaze4HRI](https://gazeforhri.github.io/), Sezer et al., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Sightline paired the selected frames and computed the displacement bounds.
