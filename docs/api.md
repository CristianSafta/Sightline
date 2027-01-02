# Local HTTP API

The installed React client calls FastAPI at `http://127.0.0.1:8765` by default. This is an internal interface for a trusted local operator. The [client](../ui/api.ts) and [server](../sightline/app.py) evolve together. The standalone and hosted previews resolve packaged reads in the browser and have no writable API.

## First request

Start the [installed app](../README.md#run-locally). These requests only read data.

```sh
curl http://127.0.0.1:8765/api/health
curl http://127.0.0.1:8765/api/capabilities
curl http://127.0.0.1:8765/api/catalog
curl http://127.0.0.1:8765/api/encounters/example/A/video
curl http://127.0.0.1:8765/api/studies/demo
```

The health response is `{"application":"sightline","schema":1}`. Use `GET /api/capabilities` for model and example availability. The catalog also includes study and run summaries. While an older Workspace run is active, poll `GET /api/runs/active` for just the active run IDs, statuses and progress values. Refresh the catalog and open study once when the set of IDs changes. The demo response contains the grid, media metadata, reference revision, time windows and runs. For the 20-second example, expect 40 windows beginning with `[0,500]`. Check [the generated OpenAPI schema](http://127.0.0.1:8765/openapi.json) for the request models in your running version. Interactive Swagger and ReDoc pages are disabled.

## Request rules

- Paths below include `/api`. Use the same local origin as the application. Cross-site requests are blocked. Writes require `X-Sightline: 1`, including `DELETE`. This header does not authenticate a user.
- Use JSON unless the endpoint takes a file. `POST` and `PUT` require a content length. The default request limit is 128 KiB. Photo operations allow 4 MiB, cue requests 24 KiB and multipart uploads 81 MiB including the envelope. The video itself must fit 80 MiB.
- Use IDs returned by the service. Treat dates stored as `created` as Unix milliseconds. Media positions are milliseconds from the beginning of the normalized clip. Image coordinates are fractions with the origin at the top left.

## Shopper video reports

With [ShopBench](shopbench.md) installed, the catalog includes `shopbench` set to true. The read-only route `GET /api/shopbench/{asset}` serves the viewer at `index.html`, its `gallery.js` script, `manifest.json`, `videos/<id>.mp4` and `truth/<id>.json`. These synthetic examples use no report IDs and viewing them runs no models.

The [installed dashboard](encounters.md) uses the following endpoints. The examples work with a fresh database. Replace the default port with the one printed by your launcher.

| Endpoint | Behavior |
| --- | --- |
| `GET /api/encounters/example/{case}/{mode}` | Read a recorded film A, B, C or D using `video` or `stills`. The older `GET /api/encounters/example` returns the original A stills report. These reads leave History unchanged. |
| `GET /api/encounters/example/{asset}` | Bundled movies and posters from a fixed [file list](../sightline/encounters/examples.py). Supports byte ranges. |
| `POST /api/uploads` | Send multipart field `file`. A successful `201` returns an ID and the normalized dimensions and duration. Discard unlinked media with `DELETE /api/uploads/{mid}`. |
| `POST /api/encounters` | Start one or both models. A `202` response contains the report ID. Each enabled worker can finish independently. |
| `GET /api/encounters/{rid}` | Poll the report. The `lanes` object contains only the requested models. Each has a status, progress, stage, elapsed time and either a result or a safe error when finished. |
| `GET /api/encounters` | List newest reports. The default limit is 24 and the maximum is 100. |
| `POST /api/encounters/search` | Search report titles with `search`, `offset` and `limit`. The search text stays out of the URL. |
| `POST /api/encounters/{rid}/cancel` | Stop queued or active work. Completed results remain. In-flight provider usage can still be billed. |
| `DELETE /api/encounters/{rid}` | Remove an inactive report and release its media if no references remain. |

**Starting a local analysis.** In [Start](../sightline/encounters/service.py) use the upload ID as `media_id`, a fresh lowercase 32-character hex `request_key`, a printable `title` of at most 80 characters, `local: true` and `astra: false`. Use the same request key and same parameters when recovering a lost acknowledgement. Changing the input, model selection or sampling mode with the same key conflicts. A deliberate new analysis uses a new request key.

**Local model.** The catalog reports `gaze` for Gaze-LLE, `page` for PaGE Small+ and `detector` for the shared head detector. With `local: true`, choose `local_model: "page"` or `local_model: "gazelle"` (default). The same local lane returns the chosen model, version and device. Reports saved before this field existed retain Gaze-LLE. A different choice needs a fresh request key.

**Astra sampling.** For `astra_mode: "video"`, read `astra_gaze` from the catalog. Its `rates` are gaze checks per second. Choose `astra_density` of `"standard"` (default), `"detailed"` or `"high"` for adaptive video. For every playback frame, set `astra_every_frame: true` and omit `astra_density`. The saved summary and detail expose the effective `astra_density` including `"every"`. A null or absent density indicates an older 12-check schedule or a non-video analysis. Changing density requires a fresh request key.

**Approving the count.** Calculate `frames = round(duration_ms * 12 / 1000)` from the normalized upload. Use `max(12, ceil(frames * rate / 12))` checks. Set `astra_requests` to 2 when checks exceed `astra_gaze.single_limit` (216), otherwise 1. A missing count permits a single request. The server rejects a mismatched count with HTTP 409 before scheduling. Both responses share one upload. Each may use up to eight video reads. The first assesses actions for the entire video. A second assesses only the remaining gaze times.

**Local sampling.** When the catalog advertises `local_every_frame`, set `local_every_frame: true` alongside `local: true` to request a reading for every frame of the normalized 12 fps video. The default is false for 12 samples, including older saved reports. Both the summary and detail expose the flag. Astra's schedule and consent are independent.

**Provider approval.** Connect through the installed UI. `GET /api/openai/connection` exposes a source and a revision number. The number binds approval to that server connection. With explicit approval, `astra: true` requires `consent: true` and the current `revision`. Set `astra_mode` explicitly. The UI defaults to `video` and requires `video_consent: true`. The API keeps `stills` as the default for earlier clients and forbids video consent in that mode. See the [request and evidence contracts](encounter-astra.md).

**Reading results.** All positions are normalized. For native video, `video.full_ms` lists verified full-frame times, `video.gaze_ms` maps the requested gaze schedule to confirmed playback times, and `video.remote_deleted` records upload deletion. A missing gaze frame is marked unclear. Compare `video.verified_requests` with `requests` for split runs. The lane summary marks `incomplete_video` when the second response could not be verified. An action list of `null` means unavailable. An empty array means the analysis did not find an assessable event. Clients should preserve this distinction. `cost_usd` is a pre-credit estimate where available.

### Optional shelf calibration

When the catalog includes `encounter_shelf`, a visit may include a `shelf` object. Omit it to leave mapping off. Its fields are `source` (either `frame` or `photo`), `corners` (four normalized image pairs in TL, TR, BR, BL order), integer `rows` and `cols` from 1 to 4, and an optional `camera` containing `width_m` and `height_m` (0.1–20) and `focal_px` (10–50,000). Measurements refer to the rectangle between the QR centres. The setup belongs to the request key and the report detail. It is excluded from inference and History summaries. The server checks the geometry, while the browser performs decoding and pose estimation.

The separate local export uses `sightline-shelf-observations/1`. It includes the source models, clip-relative times, normalized corners, an optional camera-to-shelf pose and separate gaze and action arrays. Unplaced points retain a null projection. Shelf UV runs right and down from the top left. Metric coordinates run right and up from the bottom left with Z fixed at zero. The camera looks down its local negative Z axis. A reported camera move disables projection. The demo shelf reference is local to the sample scene. No Auki credentials, registered domain or remote service are required.

## Example write and retry

The following example is for the earlier counts experiment. Its payload is independent of the video reports above.

Use a disposable library for this example. The following `POST /api/customer-reports` payload records one scripted visit. Send it as JSON with the application header. Generate a fresh 32-character lowercase hexadecimal ID for each new report.

```json
{
  "id": "d1b64e8e123b47df96ad887e42b403c1",
  "source": "sample",
  "reader": "operator",
  "counts": [{"look": "A", "reach": "B", "item": "R", "n": 1}]
}
```

Expect `201` with the same ID, a creation time and `total: 1`. A retry with the same ID and data returns the saved record. Changing a count and reusing the ID returns `409`. Read the result with `GET /api/customer-reports/{id}`. The [contract test](../tests/test_documentation.py) runs this example in a temporary library.

| Field | Accepted values |
| --- | --- |
| `look` | `A` upper row, `B` lower row, `X` elsewhere, `U` unclear |
| `reach` | `A` upper row, `B` lower row, `N` no approach, `U` unclear |
| `item` | `R` out and back, `H` held out, `S` no lift visible, `U` unclear |
| `source` / `reader` | `sample` or `local` / `operator` or `import` |

Each combination appears once, with a positive integer `n`. A [customer report](../sightline/customer_counts.py) accepts at most 64 cells and 1,000 observations. Look, reach and item are independent.

## Video studies and runs

| Request | Contract |
| --- | --- |
| `POST /api/uploads` | Send multipart field `file`. Returns `201` with media ID and normalized metadata. `DELETE /api/uploads/{mid}` discards an unattached upload. |
| `GET /api/media/{mid}/{asset}` | Fetch `video.mp4` or its first frame as `frame.webp`. Single byte ranges support seeking. A missing or changed recording returns `422` until you restore the original or import a new copy under a new ID. Selected examples also offer `empty.webp`. |
| `POST /api/studies` | Send `media_id`, `title` and `layout`. Returns `201` and an `id`. |
| `GET /api/studies/{sid}` | Read the study, reference, windows, run status and results. `DELETE` on this path removes an eligible study and its runs. |
| `PUT /api/studies/{sid}/reference` | Send the current `revision` and one `values` entry per window. A stale revision conflicts. Scripted labels are fixed. |
| `POST /api/studies/{sid}/reference/cues/preview` | Validate a [timed rehearsal](cues.md) before saving with `PUT /api/studies/{sid}/reference/cues`. |
| `GET /api/studies/{sid}/prompt` | Get the manual task. Sibling paths `guide.png` and `frames.zip` contain actual images. |
| `POST /api/studies/{sid}/runs` | Returns `202` and a run `id`. Read the study again and match by ID. |
| `POST /api/runs/{rid}/cancel` | Request cancellation. `DELETE /api/runs/{rid}` removes an eligible finished run. Both successful actions return `204`. |
| `GET /api/studies/{sid}/export/{rid}.{fmt}` | Download a detailed result as `csv` or `json`. |

A [layout](../sightline/contracts.py) specifies four clockwise `corners` starting at top left, a `head` box `[x1,y1,x2,y2]`, one to four `rows` and `cols`, and optional `names` keyed by zone. Rows start at A, columns at 1. Labels can be a zone, `off`, `unknown` or `null` for an unreviewed window.

[Run methods](../sightline/jobs.py) have different requirements.

- `manual` takes a JSON **string** in `answer` conforming to the study prompt. The server validates it immediately.
- `gaze` requires local weights. Optionally set `tracker` to `flow` or `detector`. The latter needs the head detector.
- `astra` requires a configured server, explicit `consent: true` and the approved connection `revision`. It can send media externally and incur charges. See [Astra](astra.md).

**Paid client migration.** Read `GET /api/openai/connection` at the point of approval. Pass that integer `revision` with Workspace runs, Astra photo predictions, and `POST /api/visit-astra/{stage}` for both `select` and `label`. Use the same revision for both stages of one approved visit. This value is separate from the study label revision. These endpoints return 409 for missing or expired approval revisions. On a connection change or a restart, discard the approval and let the operator review the input again. Never substitute the latest revision or retry automatically.

A run can be `queued`, `running` or `cancelling`. Terminal states are `done`, `cancelled` and `failed`. Never automatically repeat a paid submission after a timeout. Inspect the study and provider usage first.

## Reports and other routes

| Group | Operations |
| --- | --- |
| [Shelf reports](../sightline/shelf_reports.py) | `GET /api/studies/{sid}/summary/{rid}` or `POST /api/reports/preview` with `runs`. Send the `X-Sightline-Preview` value as `reviewed` alongside a UUIDv4 `save_id`, `title` and the same ordered `runs` to `POST /api/reports`. List with `GET /api/reports`. Read or delete at `/api/reports/{id}`. |
| [Photos](photos.md#local-http-contract) | `POST /api/photos/guide`, `/api/photos/suggest-head` and `/api/photos/predict` accept a permitted upright JPEG and layout. Save or list at `/api/photos/reports`. Delete at `/api/photos/reports/{id}`. `GET /api/photos/recent` and `POST /api/photos/history` support survey comparison. |
| [Shopper counts](customer.md#counts-after-a-restart) | Send or list at `/api/customer-reports`. List with `limit` (1–100) and `offset`. Read or delete at `/api/customer-reports/{id}`. |
| [Inspection practice](inspection.md) | `GET /api/inspections` returns saved scenarios. `POST /api/inspections/{scenario}` takes `binding`, `revision` and `action`. |
| [Bundled examples](../sightline/app.py) | Read-only endpoints include `/api/photo-study`, `/api/visit-study`, `/api/benchmark`, `/api/interactions/{file}` and `/api/pose.wasm`. See OpenAPI for the full list. |

## Errors

Application errors usually return a JSON `detail` string. Check the status before parsing the body. Successful `204` responses have no body.

| Status | What to do |
| --- | --- |
| 403 | Check request origin and application header. |
| 404 | Reload the catalog. The record or asset may no longer exist. |
| 409 | Read the detail. Refresh a stale revision, wait for a busy worker or resolve a missing configuration. Check for an existing save before retrying. |
| 411 / 413 | Send a known content length or reduce the payload. |
| 422 | Check field types, layout, sample count, media format and permissions. |
