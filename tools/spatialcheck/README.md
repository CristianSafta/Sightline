# Do the rays hit the right shelf cells?

**All six synthetic rays hit the intended cell first, 24 cm from the origin.** The [recorded responses](responses.json) came from a local run of Auki’s [Domain Spatial Computer raycast handler](https://github.com/aukilabs/domain-spatial-computer/blob/74c061f5bfca685e8b8372bfff70dae57d3340f0/src/routes/spatial/raycast.ts#L32-L112). The test supplied an invented domain and [shelf mesh](shelf.obj) in memory. It used no account, live domain, shopper data or upload.

## Replay offline

With Node 24 and the [project dependencies](../../docs/reproduction.md#verify-the-app-and-saved-evidence) installed, run these checks from the repository root.

```sh
node tools/spatialcheck/check.mjs
pnpm exec vitest run --dir ui ui/storePlan.test.ts
```

The [check](check.mjs) recomputes each centre from the [example’s four corners](../../docs/domain-example.json), dividing each of its two rows into three columns. It verifies the [probe matrices](probes.json), parses the mesh with Three.js OBJLoader and casts rays directly from the origin and direction columns. It compares all twelve hits with the recorded JSON, including object names, triangle indices, normals, coordinates and distances. The [application test](../../ui/storePlan.test.ts) checks that the survey export produces the same probes.

| Test at A1 | Nearest surface | Second surface |
| --- | --- | --- |
| Backing listed first in the file | A1:0 at 24 cm | backing:0 at 36 cm |
| Matrix transposed | Miss | — |
| Ray pointed into the aisle | Miss | — |
| Backing moved in front | backing:0 at 12 cm | A1:0 at 24 cm |

The last control shows why finding a matching name anywhere in the list can hide a nearer obstruction. The names A1:0 through B3:0 belong to this fixture. A real occlusion mesh may represent the whole bay with one shape. Agreement here checks coordinate and file conventions. It cannot establish physical alignment, shelf identity or attention accuracy.

## Coordinate and file conventions

- The [reconstruction mesh convention](https://github.com/aukilabs/reconstruction-server/blob/2df2a62dc4718cbac5b1cd2806a35f930ce09a5b/reconstruction/pipeline/topology/mesh.py#L9-L16) is right-handed with +Y up. In this example, moving right along the shelf decreases domain Z. Walking into the aisle increases domain X. A1 is at `[8, 1.61, 5.76]` metres.
- The [ray handler](https://github.com/aukilabs/domain-spatial-computer/blob/74c061f5bfca685e8b8372bfff70dae57d3340f0/src/routes/spatial/raycast.ts#L54-L74) rotates local +Z. The probe starts 24 cm toward the aisle and looks back at the shelf. Its basis columns are negative shelf right, shelf up and negative aisle normal. The **row-major** array puts translation at zero-based indices 3, 7 and 11. The [placed GLB](../../docs/glb.md#optional-placement-in-a-store) uses column-major storage and points +Z toward the aisle.
- Auki’s [viewer selects domain OBJ files](https://github.com/aukilabs/domain-viewer/blob/e0770411617cfe44e7b8001712c115dac4e6311f/services/domainService.ts#L529-L546) and [rebuilds the occlusion surfaces](https://github.com/aukilabs/domain-viewer/blob/e0770411617cfe44e7b8001712c115dac4e6311f/components/3d/renderers/OcclusionMeshRenderer.tsx#L22-L56) without copying the object names. Read names from the OBJ or raycast results. Its [refined point cloud](https://github.com/aukilabs/domain-viewer/blob/e0770411617cfe44e7b8001712c115dac4e6311f/components/3d/renderers/PointCloudRenderer.tsx#L28-L32) has a separate alignment transform. Leave the already placed shelf and domain OBJ in domain coordinates.
- Auki’s [OBJ parser](https://github.com/aukilabs/domain-spatial-computer/blob/74c061f5bfca685e8b8372bfff70dae57d3340f0/src/utils/parse/objParser.ts#L28-L54) reads each object’s contiguous vertices and converts global one-based face indices to local 16-bit indices. The fixture uses triangles facing the aisle. Each centre lies inside a triangle to avoid two hits on a diagonal. The [route returns `name`](https://github.com/aukilabs/domain-spatial-computer/blob/74c061f5bfca685e8b8372bfff70dae57d3340f0/src/routes/spatial/raycast.ts#L92-L112) where the [published schema lists `object`](https://github.com/aukilabs/domain-spatial-computer/blob/74c061f5bfca685e8b8372bfff70dae57d3340f0/swagger.yaml#L148-L158).

## Optional verification with Auki’s code

Use a fresh scratch directory. The first four commands fetch public source and [locked dependencies](https://github.com/aukilabs/domain-spatial-computer/blob/74c061f5bfca685e8b8372bfff70dae57d3340f0/deno.lock#L19-L27). The final command runs offline and also works with an existing local copy.

```sh
git init .local/auki-raycast
git -C .local/auki-raycast fetch --depth 1 https://github.com/aukilabs/domain-spatial-computer.git 74c061f5bfca685e8b8372bfff70dae57d3340f0
git -C .local/auki-raycast checkout FETCH_HEAD -- LICENSE deno.lock src/utils/parse/objParser.ts src/utils/math/geometry.ts src/routes/spatial/raycast.ts
pnpm --dir .local/auki-raycast add --ignore-scripts --save-exact three@0.171.0 obj-file-parser@0.6.2
node tools/spatialcheck/check.mjs --upstream .local/auki-raycast
```

The [harness](upstream.mjs) checks SHA-256 digests of the three TypeScript files and two npm entry points. It transpiles the pinned parser, [mesh builder](https://github.com/aukilabs/domain-spatial-computer/blob/74c061f5bfca685e8b8372bfff70dae57d3340f0/src/utils/math/geometry.ts#L5-L15) and handler. In-memory substitutes supply the request, domain entry, mesh lookup and response. The replay uses Sightline’s installed Three.js 0.188.0. The optional run also exercises Auki’s pinned Three.js 0.171.0. The two paths produced identical JSON after serialization, including the small Float32 rounding of the backing position.
