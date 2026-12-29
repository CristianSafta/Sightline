# Locating a shelf in the camera view

**A tight overlay can hide a large error in metres.** Open **Auki calibration** from the [eight photos](batch.md). Choose **Camera** and switch between **Original** and **Size +5%**. With QR-detected corners, both outlines fit the marks to 0.15 pixel RMS. The position error changes from 0.26 to 16.73 cm. Switch to **Orbit** to see the displacement. The two estimates project almost identically because a pinhole camera sees ratios of lengths.

Choose **Scan four QR cards** for an independent physical length. The [print-size check](scale.md) compares the apparent QR field along each shelf axis with the measured ink side. It catches the scale error in this example while leaving the original counts and calibration unchanged.

![The two photo counts projected through the recovered camera onto a synthetic drinks shelf](images/photo-shelf.png)

Sightline runs two of Auki Labs' public libraries in WebAssembly. Auki's [September research update](https://www.auki.com/community/news/auki-community-update-recap-sep-18-2026) describes the connection between QR markers and camera pose. The [marker experiment](markers.md) uses [QR Lab](https://github.com/aukilabs/qr-lab/tree/c99d6ca46657c0995b3a323138794f56db549a9e) to locate four labelled corners in a separate setup image. A small [Rust adapter](../spatial/src/lib.rs) calls [PnP Lab](https://github.com/aukilabs/pnp-lab/tree/f9b27235d6a39ff8232ffb79d0bbf179f8e39085) to recover the camera pose. These run on the device without an Auki account or network call.

## What this adds to an attention estimate

The visual reader chooses a region in a labelled image. That decision remains the same as you change the camera or adjust the viewing angle. The spatial tool places those counts on a physical rectangle that another viewer can import. It does not infer an eye origin, ray, depth or fixation. No pose is registered with a store, a domain or a positioning service.

For your own pictures, open **View counts in 3D** while the survey is open. The current counted photo, or the first counted photo if needed, supplies the image. The browser checks the picture against its original digest. Enter the shelf’s **measured width and height** in metres to create a [shelf GLB](glb.md). **From marks · No pose** places the map directly between the four marked corners. A saved or reopened report can rebuild the panel, but has no photo for camera calibration. In the video workspace use **3D shelf** to map elapsed time.

Select **I have calibrated lens settings** only if you have the intrinsics for that image size, field of view and crop. Check the projected corners in **Camera**, then measure an independent distance to verify scale before relying on the pose. Export **Camera JSON** separately if you need the camera transform. Both downloads are generated in the browser. The `sightline-camera/1` schema records a Boolean `synthetic` flag for examples and videos. A supplied survey picture uses `sightline-camera/2` with `synthetic: null` because the source is unknown.

Use a fixed camera, a rectilinear lens, undistorted frames and a flat, front-facing bay. Movement, stabilization, mirror flips and changed crops can invalidate the correspondence. Four coplanar marks have limited redundancy. Even with known intrinsics, an alternative planar pose may look plausible. A clean-looking result is insufficient to verify registration in a real space.

## Frames of reference

- Measure from the bottom left corner of the shelf as seen from the aisle. +X goes right, +Y goes up and +Z points out toward the aisle. The surface is at Z = 0. Top left, top right, bottom right and bottom left correspond to (0, H, 0), (W, H, 0), (W, 0, 0) and (0, 0, 0).
- The camera points along local −Z with +Y up. Its position is the optical centre in shelf metres. The quaternion uses (x, y, z, w) order and rotates camera vectors into shelf coordinates. To project a shelf point, subtract the camera centre and apply the inverse rotation. For camera coordinates (x, y, z) with z < 0, image coordinates are (cx − fx x/z, cy + fy y/z).
- Pixels are measured from the top left **edge**, right and down. Normalized marks multiply by the image width and height. The first pixel centre is at (0.5, 0.5). Use the same convention for the principal point. Resizing and cropping change the intrinsics.
- In the synthetic scene, Blender coordinates (x, y, z) become (0.72 − x, z − 1.04, y − 0.015). A 1.44 × 0.76 m shelf faces the camera at (2.04, 0.92, 2.485) m. The horizontal fit of the 46.5 mm lens and 36 mm sensor gives fx = fy = 1280 × 46.5 / 36 = 1653.333… pixels. The principal point is (640, 360) in a 1280 × 720 image.

The [browser solver](../ui/pose.ts) checks finite, ordered, convex inputs. It evaluates Iterative, SQPnP and EPnP, requires a camera on the aisle side and all shelf corners in front of the lens, and selects the lowest four-corner reprojection RMS. The ground truth is used only to report the error. A failed fit leaves the camera unavailable. The measured panel still works without it.

## How far do the estimates move?

The [experiment](../scripts/pose-study.mjs) starts with the exact shelf marks used by the video and reference rows. Against the rendered camera, the unperturbed estimate misses by 0.005 mm. That reflects the numerical precision of this fixture. The QR results above include detection error. The table uses 1,000 draws per row, reusing the same seeded offsets scaled to each bound. Each corner coordinate receives independent uniform noise. All 4,000 cases solved. The fixed illustration in the UI represents one pattern of offsets.

| Per-axis marking error | Median position error | 95th percentile | Largest error |
| --- | ---: | ---: | ---: |
| ±1 px | 0.93 cm | 1.78 cm | 2.78 cm |
| ±2 px | 1.86 cm | 3.57 cm | 5.53 cm |
| ±5 px | 4.67 cm | 9.00 cm | 13.65 cm |
| ±10 px | 9.40 cm | 17.88 cm | 26.65 cm |

Increasing both focal lengths by 5% displaces the camera by 13.32 cm with only 1.35 px RMS. Increasing both shelf dimensions by 5% leaves 0.000075 px RMS while displacing the camera by 16.72 cm. The [complete measurements](pose-results.json) include direction errors and the opposite perturbations. These simulated errors do not establish a field tolerance.

## Reproduction

The compiled modules, wrapper, revisions and third-party notices are included in [spatial](../spatial/) and [spatial/markers](../spatial/markers/). Node 24 runs the numerical check without installing Rust. After building [the offline file](reproduction.md), exercise the whole path in a browser.

```sh
node scripts/pose-study.mjs
node scripts/check-spatial.mjs release/Sightline.html .local/spatial-check
```

To rebuild from the locked Rust sources use rustc 1.94.0, a native linker, Cargo, the Rust distribution notices under `share/doc/rust` and a working Python environment. This optional step needs network access for dependencies. Both builds run the Rust tests.

```sh
rustup target add wasm32-unknown-unknown
cargo install wasm-bindgen-cli --version 0.2.131 --locked
uv run --no-sync python -m scripts.build_pose
uv run --no-sync python -m scripts.build_pose --marks
```

If the bytes change, the audit will detect that they no longer match the tested versions. Use `node scripts/pose-study.mjs --write` and repeat [the two marker trials](markers.md) with `--write` in a separate working copy. Inspect the differences before replacing any measurements. Rebuild the offline file after changing a module or its notices.
