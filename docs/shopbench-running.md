# Run ShopBench on the Sightline pipeline

ShopBench is an optional set of synthetic videos with scripted gaze targets, product movements and timing labels. The app includes the results. Download the videos to examine individual frames or score a new model.

## Install the data

Use [v1.2](shopbench-inspection.md) for new work. Each full archive contains 576 films and its own answer key. Keep the versions separate. The paths below start at the project root and include the top-level folder inside each ZIP.

| Download | Folder after extraction | Use |
| --- | --- | --- |
| [ShopBench v1.2](https://github.com/CristianSafta/Sightline/releases/download/v0.2.0/ShopBench-v1.2.zip) · 582 MB | `output/ShopBench-v1.2/shopbench/` | Revised inspection labels and [432 held-out visits](shopbench-heldout.md) |
| [ShopBench v1](https://github.com/CristianSafta/Sightline/releases/download/v0.2.0/ShopBench-v1.zip) · 584 MB | `demo/shopbench/` | Original [dashboard gallery](shopbench.md#start-with-one-decision) and default commands below |
| [ShopBench v1.1](https://github.com/CristianSafta/Sightline/releases/download/v0.2.0/ShopBench-v1.1.zip) · 582 MB | `output/ShopBench-v1.1/shopbench/` | [Interrupted reaches](shopbench-reach.md) with the original inspection labels |
| [42 revised visits](https://github.com/CristianSafta/Sightline/releases/download/v0.2.0/ShopBench-reach.zip) · 45 MB | `demo/shopbench-reach/` | Smaller supplement to v1 for the [paired replay](shopbench-reach.md) |
| [Transfer controls](https://github.com/CristianSafta/Sightline/releases/download/v0.2.0/ShopBench-transfer-controls.zip) · 10 MB | `output/transfer-controls/Sightline/` | [Six extra pairs](shopbench-inspection.md#matched-transfer-controls) for testing the inspection rule |

For example, extract the v1.2 ZIP into `output/ShopBench-v1.2/`. Open `shopbench/index.html` inside that directory in Chrome or Edge. To check the files after [source setup](../README.md#from-source), run the following from the project root. The check needs no weights or API key.

```sh
uv run --no-sync python -m tools.scene.shopbench.verify --root output/ShopBench-v1.2/shopbench --decode
```

The [release checksums](https://github.com/CristianSafta/Sightline/releases/download/v0.2.0/SHA256SUMS.txt) cover the archives. For a PowerShell check, run `Get-FileHash .\ShopBench-v1.2.zip -Algorithm SHA256` in the download folder before extraction. On Linux, run `sha256sum ShopBench-v1.2.zip`. Compare the digest with the line for that exact filename.

## Choose the input version

For the [current v1.2 benchmark](shopbench-inspection.md), add `--root output/ShopBench-v1.2/shopbench` to both the runner and scorer and use a fresh output directory. The examples below use the original v1 data.

Start from the repository root with the project Python environment active. The default input is `demo/shopbench`. Each command runs a single variant and writes one prediction per selected video under `output/shopbench/<variant>`. These runs leave the dashboard history untouched.

## Check the data path offline

The center baseline predicts the middle of every picture. It needs the base project dependencies and no model weights. It exercises the video importer and the same 12-point clock as the app.

```sh
python -m scripts.shopbench_run center --split dev
python -m scripts.shopbench_score center=output/shopbench/center --split dev
```

## Compare local models

Install the [head detector and Gaze-LLE](gaze.md#run-it) and [PaGE](encounter-local.md#choose-a-local-model) once. The runner uses the app's device selection and cached local weights. `SIGHTLINE_DEVICE=cpu` forces CPU inference. A configured `intel-gpu` installation can accelerate inference. Each prediction records the gaze model, version and actual device.

```sh
python -m scripts.shopbench_run gazelle --split dev
python -m scripts.shopbench_run page --split dev
python -m scripts.shopbench_score gazelle=output/shopbench/gazelle page=output/shopbench/page --split dev
```

Use the development split for tuning and reserve `--split test` for the final comparison. Pass the same selectors to the runner and [scorer](shopbench-scoring.md). `--split all` pools both groups. Repeat `--case ID` to select specific cases within a split. `--limit N` takes the first N selected cases in manifest order, including cached predictions. This makes a small smoke test easy to repeat. The limit does not create a representative sample.

| Variant | Input and schedule | Predictions |
| --- | --- | --- |
| `center` | 12 equally spaced moments including the endpoints | Image center at all 12 moments |
| `gazelle`, `page` | Local detector and gaze model at the same 12 moments | Gaze only |
| `gazelle-dense`, `page-dense` | Local model at every frame of the silent 12 fps copy | Gaze only |
| `astra-stills` | Up to three paid requests using up to 60 pictures, counting repeats | 12 requested gaze moments and actions from 12 selected frames |
| `astra-video` | One paid request with the whole silent video and adaptive reads | 12 requested gaze moments and actions |
| `astra-video-dense` | Same upload, with every 12 fps frame requested | 12 requested gaze moments and actions |

Native video records which full frames were actually available. A dense request can still return incomplete coverage. Local models leave `events` null. An empty list means a model assessed actions and reported none.

## Paid runs require explicit approval

Each Astra command requires a matching `--approve-paid` value and a project key in the `OPENAI_API_KEY` environment variable. Keep the key out of command arguments and reports. `video` approves uploading entire normalized silent clips to OpenAI. `stills` approves sending selected pictures. Only use these options for footage you have permission to send. Both incur API charges. Each example below selects one development case.

```sh
python -m scripts.shopbench_run astra-stills --limit 1 --approve-paid stills
python -m scripts.shopbench_run astra-video --limit 1 --approve-paid video
python -m scripts.shopbench_run astra-video-dense --limit 1 --approve-paid video
```

Check usage before increasing the limit. Cost estimates are available only for confirmed responses and impose no spending cap. A stopped request may still incur charges. The runner stops a paid batch on failure, missing cost or unconfirmed upload deletion. An unresolved paid attempt blocks resubmission of that case in the same directory. Check billing and deletion before trying another run. Use `--case` to select untouched cases.

## Resume and inspect a run

Repeat a command to reuse valid predictions and finish missing cases. Increase the limit or change the split to add more cases. Use a fresh `--output PATH` for an independent repeat or after changing inputs, model code or configuration.

- `_run.json` records the variant, manifest SHA-256, relevant pipeline source digest, PyAV version and local device settings. The runner rejects mismatched run metadata.
- Each `<id>.json` is a raw [Sightline Reading](../sightline/encounters/models.py). The model receives a generically named silent movie or pictures prepared from it. The runner checks source bytes against the manifest, calls the [app normalizer](../sightline/media.py), verifies dimensions and duration, and validates prediction timestamps. It never opens the answer files. A one-millisecond encoder rounding difference is accepted only if the manifest duration matches the frame count at 12 fps, every frame timestamp matches the expected clock and both sample schedules are identical. The receipt then records `normalized_duration_ms`. The held-out verifier uses the same check.
- `_status/<id>.json` records inference attempts, including the source and normalized video hashes. Completed receipts also include a prediction hash and elapsed time including import and any model startup. Partial Astra responses stay available for scoring. An input failure before inference is printed to the terminal. Local failures allow later cases to run. Any missing or partial selected result gives a nonzero exit status.

Use [the comparison guide](shopbench-scoring.md) for scoring other models on the same schedule and interpreting the denominators.

## Inspect a comparison

Run `python -m scripts.shopbench_gallery --run New=output/shopbench/gazelle --run Recorded=demo/shopbench/baselines/page.json` to rebuild the viewer with two runs. Open `demo/shopbench/index.html` and use the numbered sample buttons to inspect the two estimates. A dense run also shows estimates between samples. The viewer writes only `gallery.js` and `index.html` in the data folder. Run `python -m scripts.shopbench_gallery` to restore the recorded overlays.

The [Experiments summary](shopbench-dev.json) uses the released development predictions. Reproduce it with `python -m scripts.shopbench_study` after verifying the installed dataset. This recalculates the scores and checks them against the saved comparison before writing the summary.
