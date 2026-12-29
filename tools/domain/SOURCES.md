# Mapping a shelf into a synthetic domain

**A single floor destination can serve two different shelf heights.** In this check a mock product lookup returns the upper point at (8, 1.61, 5.28) m and the lower at (8, 1.23, 5.28) m. Both requests for a place to stand return (8.4, 0, 5.28) m. Projecting that destination back into the shelf places it 1.04 m below the bottom edge, 0.4 m into the aisle.

These numbers describe an invented placement of the [synthetic bay](../../docs/spatial.md). No store data, physical portal, robot or live Cactus service was used.

## Reproduce the check

Use the [project environment](../../docs/reproduction.md) from the repository root.

```sh
python -m tools.domain.audit
python -m tools.domain.audit --rerun
python -m pytest -q tools/domain
```

The first command verifies the [record](../../docs/domain-proof.json), recomputes the OpenCV geometry and checks both sets of stored camera estimates against the original corner observations. The second also uses Node 24 to rerun the [application solver](../../ui/pose.ts) with the installed WebAssembly module. It needs no browser or network. The tests include the rerun. The pinned file digest covers the entire record. The numerical replay allows small floating-point differences across hosts.

## Two ways to locate the camera

1. **Known shelf.** The shelf uses the [GLB convention](../../docs/glb.md). From its lower left, X increases to the viewer’s right, Y increases upwards and Z points toward the aisle. Give [Auki PnP Lab](https://github.com/aukilabs/pnp-lab/blob/f9b27235d6a39ff8232ffb79d0bbf179f8e39085/crates/pnp-core/src/solve.rs#L106-L125) the measured size and either the original synthetic corners or the [QR-derived corners of photo 1](../../docs/batch-results.json). The result maps an OpenGL camera into shelf space. The four shelf QR cards are local references.
2. **Known portal.** Use a separate upright square of side 0.16 m, parallel to the fixture and centred at (0.35, 0.55, 0.04) in shelf metres. Form ideal corner pixels from the [Blender reference camera](../../tools/scene/design.py). Follow the [Auki Domain Calibrator calculation](https://github.com/aukilabs/auki_robotics_domain_calibrator/blob/a38b91f1764a08ba1ec43fd01fd6a73043af4645/python/domain_calibrator/marker_calibrator.py#L82-L106) using OpenCV IPPE Square and the known pose of this square in the synthetic domain. This estimates the OpenCV camera in that domain. The square was never drawn into the pictures. Its ideal corners isolate the transform calculation from detection error.

The two solves share one pinhole camera, intrinsics and frame. The reported transform matrices multiply column vectors. Each name gives the destination first. Use [Auki’s change of camera basis](https://github.com/aukilabs/pnp-lab/blob/f9b27235d6a39ff8232ffb79d0bbf179f8e39085/crates/pnp-core/src/pose_tools.rs#L8-L40) exactly once.

```text
domain_from_shelf = domain_from_cv × diag(1, −1, −1, 1) × inverse(shelf_from_gl)
known_domain_point = (8 + shelf_z, 1.04 + shelf_y, 6 − shelf_x) metres
```

The known mapping is a test fixture. It cannot register a different shelf. A real system needs a measured transform and evidence that the fixture, domain, time, axes and units match. [Auki's domain viewer](https://github.com/aukilabs/domain-viewer/blob/e0770411617cfe44e7b8001712c115dac4e6311f/utils/three-utils.ts#L20-L26) consumes portal position and XYZW orientation. The [portal size conversion](https://github.com/aukilabs/domain-viewer/blob/e0770411617cfe44e7b8001712c115dac4e6311f/components/3d/renderers/PortalRenderer.tsx#L38-L45) applies to the reported side length. A Cactus product record alone leaves its coordinate units, handedness and exact physical reference point unspecified. A [Unity scene](https://docs.unity3d.com/6000.0/Documentation/Manual/QuaternionAndEulerRotationsInUnity.html) uses a left-handed convention. This example uses a right-handed domain in metres throughout.

## Controls that catch plausible errors

Five independently specified correspondences cover the two row centres, two lateral points and one point 24 cm in front. OpenCV projects the domain points using the known camera. The browser implementation projects the shelf points using the estimated camera. Compare the two results in pixels and the mapped coordinates in millimetres.

| Shelf corners | Largest image difference | Largest domain error | Smallest error with camera conversion omitted |
| --- | ---: | ---: | ---: |
| Ideal | 0.00034 px | 0.00104 mm | 5.156 m |
| Recorded QR | 0.28695 px | 0.60164 mm | 5.156 m |

Omitting the camera conversion preserves a rotation determinant of +1 and still misses by metres. In a different control, reversing shelf depth leaves all four points on the face unchanged while shifting the aisle point by 155.019 pixels. Check an independent point away from the shelf plane before trusting the result. These are synthetic consistency tests. They give no estimate of physical store accuracy.

## Optional comparison with the pinned Python sources

The package includes a [test harness](test_audit.py) and excludes third-party Python sources. To repeat the separate upstream check, give it the two local directories containing the exact files at the linked commits.

* [Cactus Python client](https://github.com/aukilabs/auki_robotics_cactus_search/tree/ada5deaa13f93bcfbe7e6c0d3dc1ed1ff1e793b3/python/cactus_search) — `__init__.py`, `api_client.py`, `infinite_search.py`, `models.py`.
* [Domain Calibrator](https://github.com/aukilabs/auki_robotics_domain_calibrator/tree/a38b91f1764a08ba1ec43fd01fd6a73043af4645/python/domain_calibrator) — `marker_calibrator.py`.

```sh
python -m tools.domain.test_audit path/to/python/cactus_search path/to/python/domain_calibrator
```

The harness checks the pinned source hashes, imports only the selected files and disables network access. It substitutes configuration, authentication, unused marker decoding and pose averaging imports. HTTPX supplies five in-memory responses. The actual [search wrapper](https://github.com/aukilabs/auki_robotics_cactus_search/blob/ada5deaa13f93bcfbe7e6c0d3dc1ed1ff1e793b3/python/cactus_search/__init__.py#L93-L145) reads names and SKUs and then obtains product coordinates. The [position reader](https://github.com/aukilabs/auki_robotics_cactus_search/blob/ada5deaa13f93bcfbe7e6c0d3dc1ed1ff1e793b3/python/cactus_search/api_client.py#L120-L156) and [model parser](https://github.com/aukilabs/auki_robotics_cactus_search/blob/ada5deaa13f93bcfbe7e6c0d3dc1ed1ff1e793b3/python/cactus_search/models.py#L37-L60) both filled a missing height with zero. An absent SKU yielded no position. Preserve axis presence before invoking those defaults. A true measured zero is valid.

The [navigation method](https://github.com/aukilabs/auki_robotics_cactus_search/blob/ada5deaa13f93bcfbe7e6c0d3dc1ed1ff1e793b3/python/cactus_search/api_client.py#L198-L209) sent the same floor target for both heights. [Auki’s map utilities](https://github.com/aukilabs/auki_robotics_map_utils/blob/aeae71da614171449efa90d38caa840d9330f7f6/README.md#L93-L104) explain why the walkable point is separate from the item. Finally, the published `Calibrator.camera_pose` returned an identical matrix to the local OpenCV calculation for the same ordered corners. The check exercises the code paths on controlled inputs. It cannot establish service availability, permissions, real-world positioning or physical clearance.
