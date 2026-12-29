# Sightline

**Which product did the shopper reach for after looking at the shelf?**

Sightline is a local research app for reviewing short retail videos and photos. Mark a shelf, inspect the frames behind a decision, and count the first apparent look, the reach and the product movement together. A reviewer can leave any observation unclear. Sightline does not need a shopper ID across visits.

**[Download the 4 MB demo](https://github.com/CristianSafta/Sightline/releases/download/v0.1.0/Sightline-pairs.html)** and open it in desktop Chrome or Edge. Choose **Play both**, then **Apple first**. The two visits run on a shared clock and work offline.

[Full preview and app downloads](https://github.com/CristianSafta/Sightline/releases/tag/v0.1.0) · [Run locally](#run-locally) · [Walkthrough](docs/demo.md) · [Documentation](docs/README.md) · [Architecture](docs/architecture.md) · [Evidence](docs/evidence.md)

![Sightline pairs a first look toward Berry with a reach for Apple. The two paths cross as both shoppers reach for the opposite row.](docs/images/shopper.png)

## Run locally

Use **Python 3.12**, [uv](https://docs.astral.sh/uv/), [Node.js 24](https://nodejs.org/) and [pnpm 11.25.0](https://pnpm.io/installation). Use desktop Chrome or Edge with H.264 playback. The first installation downloads dependencies. The examples, manual reviews and local reports work without an API key, model weights or a GPU.

```sh
git clone https://github.com/CristianSafta/Sightline.git
cd Sightline
uv sync --frozen
pnpm install --frozen-lockfile
pnpm build
uv run --no-sync python -m sightline --open
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/) if the browser does not start. Stop the server with **Ctrl+C**. On Windows, [Start Sightline.cmd](Start%20Sightline.cmd) also builds the interface on first launch. Run `pnpm build` again after changing the UI. See [setup and troubleshooting](CONTRIBUTING.md) for the development server and alternative ports.

## Try the comparison

1. In **Shopper → Compare visits**, play **Pair 1** and **Pair 2**. Each pair has one look and one reach per row. Both reaches follow the first look in Pair 1. Neither does in Pair 2.
2. Pause at **Grip**, **Lift** and **Return**. Open **Which picture changed the answer?** to see why a hand around a can is insufficient evidence of a lift.
3. In **Counts → Pair 1 → Check first looks**, choose **Change one look**. Check how much one uncertain observation changes the comparison.

The 14 scripted visits combine two openings and seven endings. They demonstrate how the counts work. A field trial would need independent measurements of the look, reach and product state in the same visit. Sightline makes no inference about intent or purchase. [Study design](docs/customer.md) · [Results and limitations](docs/evidence.md) · [Proposed field trial](docs/visit-pilot.md)

## Choose a workflow

| Goal | Start here | What you get |
| --- | --- | --- |
| Review one gesture | [Shopper → Try a clip](docs/customer.md#review-a-new-visit) | Five pictures from a browser-local clip, a manual or imported reading and a table of counts |
| Count attention in photos | [Photos → New photo survey](docs/photos.md) | A calibrated shelf grid, one estimate per photo and a survey you can compare across periods |
| Inspect a video over time | [Workspace](docs/field-guide.md) | A silent local copy, editable reference labels, half-second estimates and an [aggregate shelf report](docs/shelf-reports.md) |
| Compare estimators | [Local Gaze-LLE](docs/gaze.md) or [Astra and manual import](docs/astra.md) | Optional local inference, a checked answer import or a paid provider request with confirmation |

**Before using real footage**, read [security and data handling](SECURITY.md). The installed library keeps unencrypted data in `.local/data` by default. Only use authorized material. Exported reader packets include pictures. Keep the server on loopback.

## Other ways to run Sightline

The [research preview](https://github.com/CristianSafta/Sightline/releases/tag/v0.1.0) includes the compact demo, full offline HTML and local app ZIP with checksums. To rebuild any of the following outputs, install dependencies, build the UI and run the command from the repository root. Outputs go to `release/`.

| Output | Command | Use |
| --- | --- | --- |
| `Sightline-pairs.html` | `uv run --no-sync python -m scripts.pairs` | [Small offline comparison](docs/demo.md#build-the-small-comparison) with synchronized playback |
| `Sightline.html` | `uv run --no-sync python -m scripts.showcase` | Full offline review with embedded examples and browser-local exercises |
| `Sightline-site.zip` | `uv run --no-sync python -m scripts.site` | [Static preview](docs/site.md) with on-demand media |
| `Sightline-local.zip` | `uv run --no-sync python -m scripts.package --only local` | [Installed app and source](docs/reproduction.md#try-a-clean-installation) with the compiled UI |

## Verify the build

From the repository root, install the development dependencies and run the same non-browser checks as the [Windows CI job](https://github.com/CristianSafta/Sightline/actions/workflows/verify.yml). The separate Linux job tests the local API and library. For byte-exact image replay, use Windows x64.

```sh
uv sync --frozen --inexact
pnpm install --frozen-lockfile
pnpm verify --no-browser
```

Run `pnpm verify` for the full suite, including the installed app, offline files and static site in Chrome. The [verification script](scripts/verify.py) rebuilds the UI, runs tests, recalculates saved results and writes timings to `.local/verification/results.json`. It removes provider credentials and Sightline settings from its child processes. See [testing](CONTRIBUTING.md#testing) for browser setup and focused checks.

## Inside the project

- [React and TypeScript](ui) handle calibration, frame review and reports. [FastAPI](sightline) serves the built interface, manages PyAV video conversion, SQLite and the analysis worker. [Rust and WebAssembly](spatial) support camera pose and marker detection.
- [Architecture and data flow](docs/architecture.md) · [Local API](docs/api.md) · [Engineering decisions](docs/engineering.md) · [Contributing](CONTRIBUTING.md)
- [Study index](docs/README.md) · [Reproduction guide](docs/reproduction.md) · [Research tools](tools) · [Media and software credits](docs/credits.md)

Cristian Safta chose the problem and directed the project. Codex and delegated agents contributed research, implementation and testing. Recorded Astra results came from separate Codex sessions. Tests of the optional paid integration use simulated responses. [How AI contributed](docs/engineering.md#how-ai-contributed)

Sightline is an independent prototype built with two public Auki libraries. It has no access to Auki’s private systems or data. [Project context](PROJECT_CONTEXT.md)
