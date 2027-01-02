# Rebuild the ShopBench videos

For [v1.2](../../../docs/shopbench-inspection.md), run `python -m scripts.shopbench_inspection_bundle` from the project root with the complete v1.1 release in place. This rebuilds answer keys from the saved tracks. No rendering or inference is needed.

For the separate [v1.1 interrupted reaches](../../../docs/shopbench-reach.md), keep the original v1 bundle in place. After exporting the rigs, run `python -m tools.scene.shopbench.build_reach` for the 42-visit development subset and then `python -m tools.scene.shopbench.build_reach --full` for the complete dataset. Use a fresh destination for each build. These commands preserve the original movies, verify each new motion and keep both releases available for matched tests.

The [dataset guide](../../../docs/shopbench.md) covers the finished movies. Only rebuilding the 3D scenes requires Blender, a graphics driver and the source art. The [runner](../../../docs/shopbench-running.md), [scorer](../../../docs/shopbench-scoring.md) and verifier read the distributed dataset directly.

## Build from the repository root

Use the project's Python 3.12 environment, uv and Blender 5.2 on PATH. The original run used Blender 5.2.1, PyAV 19.1.0 and an Intel Arc 140V on Windows. The renderer needs a desktop OpenGL context with 4× multisampling. The commands below use the project's ignored caches. The first three setup steps may require network access.

```sh
uv run --no-project --script tools/scene/subtle.py --check-rig
uv pip install --target .local/shopbench/deps moderngl==5.12.0
python tools/scene/shopbench/assets.py
blender --background --factory-startup --disable-autoexec --python-exit-code 1 -P tools/scene/shopbench/export.py
python -m tools.scene.shopbench.audit_rig
python -m tools.scene.shopbench.build --root output/fresh --jobs 2
python -m tools.scene.shopbench.verify --root output/fresh --decode
python -m scripts.shopbench_gallery --root output/fresh
```

The first line prepares the [shared artwork](../../../docs/subtle.md) in `.local/art-subtle`. The renderer compares each print with [pinned hashes](../transfer/assets.json). The downloader checks the Git blob IDs of the FBX files and diffuse maps in [assets.txt](assets.txt) against files from [Microsoft Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox/tree/0943055db6ec570bcef9f2c8b41c9e5467c808f9/Assets/Avatars/Adults). Keep the [MIT notice](../ROCKETBOX_LICENSE.txt) with redistributions. Source rigs, weights, downloads and render caches stay outside the data bundle.

For a quick visual check use `python -m tools.scene.shopbench.build --preview --jobs 2` and `python -m scripts.shopbench_gallery --root .local/shopbench/preview`. This renders 24 visits, one per actor and scenario. Only a complete build passes the dataset verifier. Use an empty output directory for a rebuild. Restart the same command to reuse completed clips whose input and output hashes agree. Choose a fresh directory after changes, including changes to the Blender exports. Re-export the bind meshes when changing the source assets or exporter.

## How a visit is made

1. [director.py](director.py) seeds each combination of shopper and scenario family with a stable hash. It chooses products, head motion, timing, camera, lights and a sequence of hand goals. Matched endings share their seed. Keep the same clips and manifest for every method in a comparison. Different graphics drivers or codec versions can change bytes even with identical seeds.
2. [export.py](export.py) extracts each bind mesh, joints, four skinning weights per vertex, blink displacement and UVs. [rig.py](rig.py) solves the two arm segments for the wrist goal, then poses the hand, fingers, neck and both eyes. The [transfer grip](../transfer/motion.py) has a separate correction for the larger hands.
3. [store.py](store.py) builds the display, stock, cart and packaging in metres. [render.py](render.py) skins the mesh and draws the scene with depth-tested shadows. [build.py](build.py) projects the current 3D targets, counts visible product pixels in the depth-tested pass, and writes a silent movie, a separate answer file and the manifest. Disabling encoder lookahead and B frames preserves the shared opening of each pair.
4. [audit_rig.py](audit_rig.py) checks arm reach, wrist positions, pupil directions and posed hand vertices against a 61 mm diameter, 163 mm tall package envelope. It writes per-rig and overall ranges to `.local/shopbench/geometry.json`. [verify.py](verify.py) works without the source art. It checks the full design and file hashes, measures product departures, grips, returns and final positions from the tracks, reprojects the coordinates, checks paired video packets and optionally decodes every frame.

The source manifest identifies the scripts used to make the videos. Model outputs belong to a separate run tied to the exact manifest. A fresh render does not inherit any recorded predictions.
