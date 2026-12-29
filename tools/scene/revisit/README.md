# Synthetic shelf inspections

These five Blender renders illustrate what a later shelf check **could** show. There was no store visit or observed time interval. The scenes establish no history, transaction, shopper identity or real correction. They contribute zero trials to the [original transfer study](../../../docs/can.md).

| View | A, upper | B, lower |
| --- | --- | --- |
| `front-b`, `side-b` | Empty | Berry |
| `front-a`, `side-a` | Berry | Empty |
| `blocked` | Unknown | Unknown |

Each clear pair keeps the camera fixed while changing the seated pose. The two cameras have different positions and focal lengths. The blocked view adds a physical hanging sign on the upper rail. The letters remain legible while the board hides both candidate can positions. Treat the pixels behind that board as unavailable when deciding where to inspect next.

## Reproduce

Use Python 3.12 with the project dependencies and Blender 5.2. The reference build used 5.2.1 LTS. Run from the repository root.

```sh
python -B tools/scene/revisit/run.py check
python -B tools/scene/revisit/run.py build
python -B tools/scene/revisit/run.py verify
python -B tools/scene/revisit/test_revisit.py
```

The first two commands read the 21 PNGs and one font pinned in [transfer/assets.json](../transfer/assets.json), from the [steady-head art cache](../../../docs/subtle.md) at `.local/art-subtle`. Pass `--assets` for another cache and `--blender` for a local executable. No downloads, character files, stills or trials are used. The worker creates the refrigerator, cards, lighting and can with [the original fixture](../transfer/fixture.py) and samples the final or initial seated pose from [the movement script](../transfer/motion.py). It does not create a person. Cycles produces 720 × 540 RGB WebPs directly on two CPU threads at below-normal priority.

The default build publishes only `.local/v13/revisit/output`. For an independent repeat, pass `--output .local/v13/revisit/repeat` to `build`. Compare both manifests on the same machine. CPU, denoiser or Blender changes can alter the encoded bytes. The manifest omits timestamps and host paths. Source SHA-256 values normalize CRLF to LF. Asset and output hashes cover the exact bytes.

## Check a copy

`verify --output PATH` reads a folder containing the five WebPs and `manifest.json`. It needs the scene scripts and pinned asset list, without requiring Blender or the art cache. The equivalent Python entry point is `from tools.scene.revisit.run import verify`, followed by `verify(PATH)`. With no path, verification and tests prefer the local build and fall back to [the included scenes](../../../demo/revisit/manifest.json). To check the release explicitly, run `python -B tools/scene/revisit/run.py verify --output demo/revisit`.

The worker casts rays against the evaluated meshes. Both cards and adjacent merchandise must be visible. Fifteen samples per seat must reach the can, the open tray or back, or the sign as specified. In the blocked case all eight corners of a 61 mm × 149 mm can envelope in **each** opening must also hit the sign first.

An independent pinhole projection recomputes `target_px` for the nominal can centres and `marker_px` for the printed cards. Coordinates are measured from the top left, x right and y down. A target coordinate exists even for an empty or hidden opening. Verification checks the manifest, file hashes, dimensions and decoded colour patches at those coordinates. These patch checks detect accidentally swapped fixture images. They have no measured accuracy on store images.
