# Local HTTP API

The installed React client calls FastAPI at `http://127.0.0.1:8765` by default. This is an internal interface for a trusted local operator. The [client](../ui/api.ts) and [server](../sightline/app.py) evolve together. The standalone and hosted previews resolve packaged reads in the browser and have no writable API.

## First request

Start the [installed app](../README.md#run-locally). These requests only read data.

```sh
curl http://127.0.0.1:8765/api/health
curl http://127.0.0.1:8765/api/catalog
curl http://127.0.0.1:8765/api/studies/demo
```

The health response is `{"application":"sightline","schema":1}`. The catalog lists studies and the local availability of photo examples, gaze estimation, the detector and Astra. The demo response contains the grid, media metadata, reference revision, time windows and runs. For the 20-second example, expect 40 windows beginning with `[0,500]`. Check [the generated OpenAPI schema](http://127.0.0.1:8765/openapi.json) for the request models in your running version. Interactive Swagger and ReDoc pages are disabled.

## Request rules

- Paths below include `/api`. Use the same local origin as the application. Cross-site requests are blocked. Writes require `X-Sightline: 1`, including `DELETE`. This header does not authenticate a user.
- Use JSON unless the endpoint takes a file. `POST` and `PUT` require a content length. The default request limit is 128 KiB. Photo operations allow 4 MiB, cue requests 24 KiB and multipart uploads 81 MiB including the envelope. The video itself must fit 80 MiB.
- Use IDs returned by the service. Treat dates stored as `created` as Unix milliseconds. Media positions are milliseconds from the beginning of the normalized clip. Image coordinates are fractions with the origin at the top left.

## Example write and retry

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
| `GET /api/media/{mid}/{asset}` | Fetch `video.mp4` or `frame.webp`. Selected examples also offer `empty.webp`. |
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
- `astra` requires a configured server and explicit `consent: true`. It can send media externally and incur charges. See [Astra](astra.md).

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
