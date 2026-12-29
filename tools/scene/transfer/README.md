# Two-slot transfer

Rebuild the staged Berry transfer and its Apple and Orange controls offline. Use Python 3.12 with the project dependencies and Blender 5.2. The reference run used Blender 5.2.1 LTS. The [steady-head build](../../../docs/subtle.md) supplies the art cache. Its [Rocketbox credits](../../../docs/scene.md#credits) and [license](../ROCKETBOX_LICENSE.txt) apply here.

Run from the repository root.

```sh
python -B tools/scene/transfer/test_transfer.py
python -B tools/scene/transfer/run.py assets
python -B tools/scene/transfer/run.py check
python -B tools/scene/transfer/run.py render
python -B tools/scene/transfer/run.py variants
python -B tools/scene/transfer/run.py verify
```

The entry point defaults to `.local/art-subtle` for the 28 pinned inputs and `.local/transfer-render` for ignored output. Override these with `--assets` and `--output`. Supply `--blender` or set `BLENDER` if the executable is outside the search path. The launcher uses two CPU threads at below-normal priority. Windows also requires PowerShell.

* `check` measures all 133 poses without rendering. It checks the calibrated grip against the evaluated hand surface, both pupil rays, clearance and visibility.
* `render` writes the 1280 × 720 Berry sequence under `frames/`. It reuses 14 exact holds. `variants` changes one material on the moving can and writes 13 matched stills per flavour under `variant/`.
* `all` runs the build stages. Rerun it to resume matching work. Use a fresh output folder after changing the inputs.
* `verify` checks existing measurements and available PNGs read-only. It needs no Blender process. The small motion tests need only NumPy.

Use `frame_map.json` for the four routes and `events.json` for contact intervals. Frame 132 starts at 5.5 seconds at 24 fps. The sparse variant samples retain their original timestamps. All routes reuse a single kinematic movement. Same-slot returns hold at full withdrawal while cross-slot returns move vertically.
