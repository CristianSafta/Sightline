# Architecture

Sightline runs on one operator’s computer. The browser owns interactive review. A single Python process owns the installed library and optional inference. A reviewer can also open a self-contained build without that process.

```mermaid
flowchart LR
    U["React UI"] -->|"Installed mode"| A["FastAPI on loopback"]
    U -->|"Review mode"| P["Read-only snapshot and demo assets"]
    U -->|"Explicit download"| X["Reports or reader packets"]
    A --> S["SQLite and local media"]
    A --> W["Video report coordinator"]
    W --> L["Local queue"]
    W --> V["Astra queue"]
    L --> G["Head detection + Gaze-LLE or PaGE + OpenCV"]
    V -->|"Approved movie or stills"| O["OpenAI"]
    G --> R["Validate each result independently"]
    O --> R
    R --> S
    D["Bundled media and saved readings"] --> P
    D --> A
```

The diagram describes application data. Installing packages, optional weights and opening links are separate network operations. See [data handling](../SECURITY.md) before importing recordings.

## Follow a change through the code

| Responsibility | Entry points | What to check |
| --- | --- | --- |
| Navigation and UI state | [main.tsx](../ui/main.tsx), [Analyze](../ui/encounters/Analyze.tsx), [report](../ui/encounters/Report.tsx), [history](../ui/encounters/History.tsx) | Approval resets, progress, playback, model switching and portable mode |
| Shopper video jobs | [service](../sightline/encounters/service.py), [repository](../sightline/encounters/repository.py), [contracts](../sightline/encounters/models.py) | Separate workers, idempotent creation, cancellation, evidence checks, partial reports |
| Browser transport | [api.ts](../ui/api.ts), [portable.ts](../ui/portable.ts) | Header handling, error messages, read-only data and asset URLs |
| Startup and routing | [launcher](../sightline/__main__.py), [app factory](../sightline/app.py), [file lock](../sightline/files.py) | Port reservation, ownership of the data directory and shutdown |
| Video pipeline | [media](../sightline/media.py), [sampling](../sightline/sampling.py), [geometry](../sightline/geometry.py), [contracts](../sightline/contracts.py) | Timestamps, camera coordinates and complete coverage of the clip |
| Inference | [worker](../sightline/jobs.py), [local model](../sightline/gaze), [Astra adapter](../sightline/astra) | Queue capacity, cancellation, provider evidence and cleanup |
| Persistence and scoring | [store](../sightline/storage.py), [metrics](../sightline/metrics.py), [shelf reports](../sightline/shelf_reports.py) | Revisions, transaction boundaries and denominators |
| Calibration | [marker worker](../ui/markerWorker.ts), [pose solver](../ui/pose.ts), [Rust adapters](../spatial) | Image coordinates, physical units, module versions and notices |
| Research and distribution | [tools](../tools), [release audit](../scripts/audit_release.py), [packager](../scripts/package.py) | Protocols, reproducible inputs, asset integrity and packaged links |

## From one import to two readings

The [Analyze page](encounters.md) prepares a single silent movie. After the operator chooses the models, a transaction creates one row in `encounters` and one `encounter_results` row for each selected model. The report name, media ID, selected providers, input mode and sampling settings must match on a repeated request key. Recovering a lost response therefore does not schedule another metered job.

Up to four visits may be in progress. The local and Astra queues can each run one task at a time. The local queue shares the existing compute worker with the older tools. The coordinator reserves a local slot before starting a combined report. A full worker rejects the request before either task starts. A queued task releases its slot as soon as cancellation succeeds. A running task keeps its slot through cleanup. The Astra queue checks the current connection before each submission. A slow response cannot monopolize the GPU.

The local worker and each video provider check a bounded in-memory copy against the stored import digest. [Selected stills](../sightline/encounters/cloud.py) derives gaze, selection and action frames from the same verified bytes. The older Astra Workspace run generates its guide and upload from one verified copy too. [Playback](../sightline/playback.py) serves video ranges and decodes previews from verified bytes. Two concurrent transfers bound memory use. Frame exports use one snapshot for the guide, prompt and every JPEG. If someone replaces a movie outside Sightline, the report stays available and the service refuses to show different evidence under its ID.

The [local worker](../sightline/encounters/local.py) runs Gaze-LLE or PaGE on 12 evenly spaced frames by default. With `local_every_frame`, it checks every frame of the silent 12 fps copy. Selected stills also uses 12 gaze samples. Native video has its own [gaze schedule](../sightline/encounters/models.py) based on the normalized duration and the chosen density. The server validates each schedule before saving the results.

The [coordinator](../sightline/encounters/service.py) checks the approved request count before work enters the queue. For [native video](../sightline/encounters/native.py), one upload supports one or two streamed responses. Above 216 gaze checks, the first response reviews actions across the whole clip and gaze for the first interval. The second covers gaze for the remaining interval. Each response must supply its own frame evidence. If the second cannot be verified, the report keeps the first result and marks the missing checks unclear. See [sampling and output limits](encounter-astra.md#native-video).

The report keeps model outputs distinct. Confirmed video frames support both the player and the timeline. The database can retain a completed local result if Astra fails. Startup marks interrupted work without replaying a paid request. The media survives as long as any analysis or study uses it. The [recorded replays](../sightline/encounters/examples.py) use audited files from the repository and never read the operator’s database.

## Earlier research workflows

### Shopper

The [browser review](../ui/visitReview.ts) selects five pictures. A reviewer labels the opening look, reach and product outcome separately. The [draft](../ui/visitReport.ts) supports corrections until the first save attempt. Local media stays in the tab. The [customer report endpoint](../sightline/customer_counts.py) receives only counts, the reader and source categories, and a save ID.

A retry with the same ID and counts returns the existing record. A changed payload with the same ID conflicts. This matters if SQLite commits a save but the browser loses the response. Saved counts cannot reconstruct the pictures. See [the draft lifecycle](engineering.md#a-visit-that-can-be-corrected-before-it-is-saved).

### Photos

The installed [photo API](../sightline/photos/__init__.py) checks the JPEG and layout, then prepares a guide or returns a prediction. A per-process secret binds [result receipts](../sightline/photos/reports.py) to the photo, calibration, dimensions, method and outcome. Only consistent, distinct photos can contribute to one saved report. Restarting the server invalidates unsaved receipts. Saved summaries remain available through [history](../sightline/photos/history.py).

The [browser-only path](../ui/browserPhoto.ts) supports manual exercises without a library. [Photo surveys](photos.md) explains which features require the installed application.

### Video workspace

1. The server normalizes a recording to silent H.264 at 12 fps with a maximum long edge of 1,280 pixels. Bundled films keep their original time base.
2. A study binds the media to a fixed shelf grid and initial head box. Multiple studies can share one media record. A reference label edit increments the study revision.
3. Each run uses ordered 500 ms windows. The last window can be shorter. A 1,250 ms clip has midpoints at 250, 750 and 1,125 ms. The [result validator](../sightline/contracts.py) rejects missing windows and invalid zones.
4. The worker executes one estimate at a time. At most five jobs can occupy the worker and queue together. A photo estimate needs an idle worker. A manual video answer is parsed during the request. SQLite prevents two active runs of the same method on one study.
5. The study view scores completed results against the current reference. A [saved shelf report](shelf-reports.md) captures a separate snapshot. Deleting the final study releases the imported video. Saved reports have independent deletion controls.

**Scoring example.** A reference of `[A1, off, unknown, B1]` and predictions of `[A1, unknown, A2, B2]` give three scorable windows, two answers and one correct answer. Coverage is 2/3 and accuracy is 1/2. A missing reference (`null`) means unreviewed. An explicit `unknown` means reviewed but unresolved. A clear look away (`off`) is scorable. See [metric definitions](engineering.md#why-two-denominators-matter).

## Startup, storage and recovery

The launcher reserves the port before opening the data directory. The OS lock covers schema initialization, demo installation, request handling, cleanup and worker shutdown. A second process needs both a different port and a different directory. The lock file can remain after exit.

SQLite uses write-ahead logging, foreign keys and explicit write transactions. The core relationship is `media → studies → runs`. The `pending_files` table records file work that cannot participate in a SQL transaction. Removal stages files on the same volume, commits the database changes, then purges staged files. Startup restores interrupted removals when the media row still exists. Pending jobs become failed after restart and require an operator decision before retrying.

The other persistent tables hold photo, shelf and shopper reports and the [inspection practice journal](../sightline/inspection/journal.py). See [recovery details](engineering.md#recover-from-interrupted-work) and [backup instructions](../SECURITY.md#backup-and-restore).

## Deployment boundaries

| Build | How data is served | State |
| --- | --- | --- |
| Installed | FastAPI serves `dist/` and the [local API](api.md) | Local library and optional analysis |
| Development | Vite serves the UI and proxies `/api` to FastAPI | Same library rules as the installed app |
| Standalone HTML | [showcase.py](../scripts/showcase.py) embeds assets and a snapshot from a temporary library | Read-only examples, browser drafts and downloads |
| Static site | [site.py](../scripts/site.py) separates the snapshot and on-demand media | Same review interface with static file requests |
| Compact comparison | [pairs.py](../scripts/pairs.py) embeds one synchronized movie | Four scripted visits and playback controls |

The installed build loads the dashboard first. It requests model capabilities separately from the full study catalog. React loads the experiments, workspace and specialist tools when the operator opens them. Vite records scripts, styles and fonts in `dist/assets.json`. The [packager](../scripts/package.py) follows this graph and rejects unexpected or missing files. FastAPI serves demonstration videos and study images from `demo/encounters`. Development proxies those URLs to the same server. The [public example list](../sightline/encounters/examples.py) also controls which replay assets the release includes.

The [review builder](../scripts/web-site.mjs) emits one script and stylesheet so the offline file can embed the complete application and bind its script to the page’s content policy. The static site keeps the barcode reader and large media in separate files. [Release verification](../scripts/verify_package.py) checks the served files and compares a fresh source build against every packaged byte in `dist/`.
