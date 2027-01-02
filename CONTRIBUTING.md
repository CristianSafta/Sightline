# Working on Sightline

Start with the [local quick start](README.md#run-locally) and [architecture](docs/architecture.md). Run commands from the repository root. GitHub access and the ability to run the project do not grant permission to redistribute its code or media. See [credits and scope](docs/credits.md).

## Set up a checkout

Use Git, Python 3.12, uv, Node 24 and pnpm 11.25.0. The repository pins Python in [.python-version](.python-version), pnpm in [package.json](package.json), and dependency resolution in [uv.lock](uv.lock) and [pnpm-lock.yaml](pnpm-lock.yaml). The starter UI uses the WebAssembly binaries in [spatial](spatial). Compiling Rust, rendering scenes and installing optional models are separate tasks.

```sh
uv sync --locked
pnpm install --frozen-lockfile
pnpm build
uv run --no-sync python -m sightline --open
```

`uv sync --locked` checks the lock against the project configuration. On a machine that already has optional inference packages, use `uv sync --locked --inexact` to preserve them. The Windows launcher installs the runtime dependencies. Run the development sync before running tests.

On Windows, [Start Sightline.cmd](Start%20Sightline.cmd) builds the UI if `dist/index.html` is missing. After pulling frontend changes, run `pnpm build` again. With no explicit home set, the launcher reopens an existing `.local/studio/sightline.sqlite3` library on port 8766 unless you set a port. The Python command above defaults to `.local/data` on port 8765. Check the address printed at startup before importing a clip.

### Work on the UI

Start FastAPI in one terminal and leave it running.

```sh
uv run --no-sync python -m sightline
```

In a second terminal, run `pnpm dev` and open [127.0.0.1:5173](http://127.0.0.1:5173/). [Vite](vite.config.ts) proxies `/api` to port 8765. Keep that port for development unless you also adjust the proxy. Vite reloads the frontend. Restart Python after backend changes. A production build reads `dist/`, so rebuild before testing the installed UI.

### Choose a separate test library

Environment variables apply to the process that starts Sightline. The launcher does not load an environment file. For a local trial, choose an empty directory outside the checkout or inside the ignored `.local/` folder. In PowerShell use a dedicated terminal.

```powershell
$env:SIGHTLINE_HOME = Join-Path $PWD '.local/trial'
uv run --no-sync python -m sightline --port 8877 --open
```

The equivalent in a POSIX shell is `SIGHTLINE_HOME=.local/trial uv run --no-sync python -m sightline --port 8877 --open`. Close the trial terminal when finished. A separate library does not isolate browser downloads.

| Setting | Default | Purpose |
| --- | --- | --- |
| `SIGHTLINE_HOME` | `.local/data` | Writable directory for the database, lock and imported clips |
| `SIGHTLINE_PORT` | `8765` | Local port. `--port` overrides it. The host stays `127.0.0.1`. |
| `SIGHTLINE_MODEL_DIR` | `.local/models` | [Optional model files](docs/gaze.md) |
| `SIGHTLINE_DEVICE` | `cpu` | Set to `intel-gpu` for a prepared OpenVINO installation. The Windows launcher uses `--auto-device` when no device is specified. |
| `OPENAI_API_KEY` | Unset | Server-side [optional live inference](docs/astra.md). Keep it unset for development and tests. |
| `PLAYWRIGHT_CHANNEL` | Installed Windows Chrome when detected, otherwise Playwright’s default | Set to `chrome` to select the installed Chrome channel. |

## Testing

The [ShopBench video archives](docs/shopbench-running.md#install-the-data) are optional. Tests that need the original gallery look in `demo/shopbench/`. The sample report and the recorded study summaries work without these downloads.

| Change | Focused check |
| --- | --- |
| Python behavior | `uv run --no-sync python -m pytest -q` |
| A single storage path | `uv run --no-sync python -m pytest -q tests/test_customer_counts.py` |
| TypeScript | `pnpm check` and `pnpm test` |
| Installed browser | `pnpm e2e` rebuilds first. For one flow, run `pnpm build` then `pnpm exec playwright test e2e/visit-review.spec.ts`. |
| Documentation or packaging | `uv run --no-sync python -m pytest -q tests/test_documentation.py tests/test_package.py` |
| Study evidence | `uv run --no-sync python -m scripts.audit_release`. See [reproduction](docs/reproduction.md) for individual studies. |

Run **`pnpm verify --no-browser`** before submitting a change. It checks Python and web style, builds the UI, runs Python and TypeScript tests, audits the evidence and builds both HTML previews. GitHub Actions runs this sequence on Windows for pushes to `main` and pull requests. A separate Linux job exercises the API and persistence.

The study archive identifies some inputs by the bytes of encoded images. The reference environment is Windows x64 with the locked Python packages. A Linux encoder can produce different PNG bytes for the same source. See [inspection replay](docs/inspection.md#reproduce-and-try-to-break-it). Never update a recorded answer or digest just to clear an error. On Windows, the default check requires a byte match on all four example uploads. The standard suite can run without the optional 3D renderer or model cache. On a machine with the local weights, also run `python -m scripts.verify_encounter_local --require-match` and `python -m scripts.encounter_page --public-only`.

For browser changes and releases, also run **`pnpm verify`** with Chrome, H.264 and WebGL available. When using Chrome outside the detected Windows location, set `PLAYWRIGHT_CHANNEL=chrome` in the shell. The [test server](e2e/server.py) uses a temporary library and port 18918. Direct Playwright runs accept `SIGHTLINE_TEST_PORT` to choose a free port. The full [verification runner](scripts/verify.py) clears all `SIGHTLINE_*` and `OPENAI_*` settings before launching checks.

Find the first failed step in `.local/verification/results.json`. The verification previews stay in `.local/verification/`. Rebuild `release/` separately using the [packaging guide](docs/reproduction.md#package-a-reviewed-build).

## Troubleshooting

| Symptom | Check |
| --- | --- |
| The browser opens an old interface | Rebuild with `pnpm build` and refresh the installed URL. Use port 5173 for live UI changes. |
| The launcher reports a missing interface | Run the locked pnpm installation and build from the project root. Check `dist/index.html`. |
| A port is busy or the library is locked | Stop the owning process with Ctrl+C. For a second instance choose a fresh home and another port. Leave the lock file in place. |
| The server reports a changed bundled clip, layout or scripted target | Keep the existing library intact. Start this version with a new `SIGHTLINE_HOME`. |
| Recorded replies are unavailable for a practice video | Restore the original example and timing. Browser encoders can produce different bytes. Use **Mark by hand** when the checks differ. |
| A photo save fails after a restart | The old receipts have expired. Analyze the selected photos again before saving. |
| Browser tests cannot play a clip | Confirm the selected Chrome channel supports H.264 and that WebGL is enabled. Check the first failure screenshot under `test-results/`. |

## Submit a change

1. Create a focused branch. Describe the behavior or research question and the expected result.
2. Update the relevant test and guide. Keep the [API](docs/api.md) and [TypeScript types](ui/api.ts) aligned. Preserve the difference between unknown, unreviewed and off-shelf observations.
3. For a new study, keep the protocol, source attribution, selection criteria, denominator and limitations together. Record fresh results separately from the original evidence. Add distributable files to the [package allowlist](scripts/package.py).
4. Review `git diff --staged` and `git status --short`. Exclude private footage, reader packets, exports, checkpoints, local paths and credentials. Use synthetic examples for screenshots.
5. Include the commands run, relevant results and any skipped checks in the pull request. Describe new data retention or external requests explicitly.
