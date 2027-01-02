# Sightline

**What happened after a shopper looked at a product?** Drop in a short shelf video. Sightline maps apparent attention, follows products through a sequence of actions and links each observation to the video.

[Illustrated walkthrough](docs/encounters.md) · [Run locally](#run-locally) · [Video results](docs/encounter-results.md) · [Architecture](docs/architecture.md) · [Documentation](docs/README.md)

![Sightline report with an attention heatmap over two drinks, replayable actions and the path of each product](docs/images/encounter-report.png)

## A one-minute tour

1. Open **Analyze → Explore the sample report**. It plays a generated 12-second visit with saved results. Trying the example costs nothing.
2. Select **Picked up** on the timeline. Check the evidence before and after the movement, then select **Put back**. The red can returns to the shelf. The green one ends in the shopper’s hand.
3. Switch between **Gaze-LLE** and **PaGE**. The video stays on the same timeline while the local heatmap changes. Dashes mark tasks this model cannot perform.
4. In **Experiments**, compare clips C and D at 15.25 seconds and at the end. Only C has a temporary pickup. Use the **Video** and **Stills** links to inspect the saved readings.
5. To analyze your own clip, select **Choose video**, pick the models and approve any metered request. **History** keeps saved reports and lets you reopen, export or delete them.

For either local model, choose **12 samples** for a quick pass or **Every frame** to inspect the entire silent 12 fps copy. A 12-second clip gives 144 frame checks. Astra keeps its own 12 requested gaze times. The heatmap scales each point by the number of scheduled checks so a denser run alone cannot make it hotter. Unclear and offscreen readings stay off the map. A bright area cannot establish exact fixation, motivation or a purchase.

## Run locally

On Windows with [uv](https://docs.astral.sh/uv/) installed, double-click [Start Sightline.cmd](Start%20Sightline.cmd) in the extracted local package. Leave the terminal open. Stop the server with **Ctrl+C**. The launcher reuses a video dashboard library in `.local/studio` on port 8766 when present. A fresh checkout defaults to [127.0.0.1:8765](http://127.0.0.1:8765/) and `.local/data`. Set `SIGHTLINE_HOME` and `SIGHTLINE_PORT` to choose another location.

For development, use Python 3.12, uv, [Node.js 24](https://nodejs.org/) and [pnpm 11.25.0](https://pnpm.io/installation). Run these commands in the project root. Use Chrome or Edge with H.264 playback.

```sh
uv sync --frozen --inexact
pnpm install --frozen-lockfile
pnpm build
uv run --no-sync python -m sightline --open
```

The saved report works without model weights or an API key. To add local inference, install [Gaze-LLE and the head detector](docs/gaze.md#run-it). The model setup downloads weights separately.

```sh
uv sync --frozen --extra local --inexact
uv run --no-sync python -m scripts.setup_gaze --self-test --detector
```

To add [PaGE Small+](https://huggingface.co/Octopus1/page-vitsplus), run the following from the checkout. The installer verifies pinned model files and sets up the shared head detector. It works without an OpenAI or Hugging Face key. See [local setup and validation](docs/encounter-local.md#choose-a-local-model) for Intel GPU acceleration.

```sh
uv run --frozen --inexact --extra page -m sightline.gaze.page --install
```

**Astra** uses a separate OpenAI API connection. In the installed dashboard, select **Connect OpenAI**, enter a project key in the masked field and select **Connect**. A key entered here lives in the local server’s memory. The browser or a password manager may separately offer to save it. Each run needs fresh approval for the selected input. API usage can draw on credits or paid funds.

| Model and input | What it sees | What you get |
| --- | --- | --- |
| Astra · Native video | One silent MP4, up to eight reads in one request. Adaptive by default, with an optional request for every frame at 12 fps. | 12 gaze estimates, product actions and observations with verified video timestamps |
| Astra · Selected stills | Up to 60 pictures, including repeats, in up to three requests | The same report fields with a different approach to gathering evidence |
| Gaze-LLE · Local | Full image and detected head box | Attention estimates and a camera-motion check |
| PaGE Small+ · Local | Full image, head crop and detected head box | Attention estimates and the same camera check |

Select one local model and optionally run Astra in parallel. To compare local models on the same saved movie, use **Report options → Analyze again**. The API and local readings stay separate. Videos are limited to 1–45 seconds and 80 MiB. Use a steady camera and a single shopper. The app saves a silent copy and results in an unencrypted local library. Only use permitted footage. Read [data handling](SECURITY.md), [Astra video processing](docs/encounter-astra.md) and [how the local model works](docs/encounter-local.md).

Astra checks eye direction first. When the eyes are hard to see, new runs also allow a [pose-based estimate](docs/attention-cues.md) if the shopper’s posture and scene layout point to one region. Amber sample buttons mark inferred estimates. Clear **Include inferred points on heatmap** to view eye-supported points alone.

## Experiments and earlier research

The main dashboard has three destinations. **Analyze** is the starting point. **History** keeps reports. **Experiments** puts the question, data, result and limitation together. Older tools remain accessible from the experiments page for reproducing earlier work.

- The [scoring audit](docs/benchmark-audit.md) covers 21 benchmark families, including contact timing, product identity and gaze coverage.
- [ShopBench v1.2](docs/shopbench-inspection.md) covers 576 synthetic shopping videos with 24 shoppers, 24 scenarios and 96 pairs with different endings. See the [432-video local test](docs/shopbench-heldout.md). Open `output/ShopBench-v1.2/shopbench/index.html` to inspect the answers or [run a model comparison](docs/shopbench-running.md). The [original dataset](docs/shopbench.md) remains available.
- [Video versus stills](docs/encounter-results.md) compares two workflows on [two different endings](docs/encounter-scene.md) and [repeated reaches](docs/encounter-cycles.md). Both got the main outcome on all four generated films. Exact action timing was less reliable. These are controlled checks on one animation rig.
- [Adaptive video versus every frame](docs/encounter-density.md) compares two native video prompts on the same four films. Both timed 10 of 16 labeled actions correctly. The results include per-film coverage, cost and latency.
- [Eight real shopping clips](docs/encounter-native-reach.md) test reach timing at one overhead camera. Video matched 14 of 20 reaches, with five unmatched reports. [Selected pictures](docs/encounter-selection.md) matched nine and evenly spaced pictures matched three. The [short trials](docs/encounter-labels.md) test whether a reach happened at all.
- [Earlier findings and limitations](docs/evidence.md) cover gaze on retail photographs, action recognition, shelf changes and prior research tools.

## Other ways to run Sightline

Build from this checkout to get the video dashboard. After installing the dependencies and compiling the UI, run the commands below from the repository root. Outputs go to `release/`.

| Output | Command | Use |
| --- | --- | --- |
| `Sightline-pairs.html` | `uv run --no-sync python -m scripts.pairs` | [Small offline comparison](docs/demo.md#build-the-small-comparison) with synchronized playback |
| `Sightline.html` | `uv run --no-sync python -m scripts.showcase` | Full offline review with embedded examples and browser-local exercises |
| `Sightline-review.zip` | [Build the walkthrough and package](docs/reproduction.md) | Offline app, 99-second tour, transcript, one-page brief and supporting examples |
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

The suite also uploads all four bundled films inside a temporary app and compares their encoded files with the recorded inputs. With the local models installed, run `python -B -m scripts.verify_encounter_local` to [repeat the actual Gaze-LLE runs](docs/encounter-local.md#repeat-the-four-saved-runs) and check that the saved reports and videos reopen after a restart. No OpenAI requests are made.

## Inside the project

- [React and TypeScript](ui) handle calibration, frame review and reports. [FastAPI](sightline) serves the built interface, manages PyAV video conversion, SQLite and the analysis worker. [Rust and WebAssembly](spatial) support camera pose and marker detection.
- [Architecture and data flow](docs/architecture.md) · [Local API](docs/api.md) · [Engineering decisions](docs/engineering.md) · [Contributing](CONTRIBUTING.md)
- [Study index](docs/README.md) · [Reproduction guide](docs/reproduction.md) · [Research tools](tools) · [Media and software credits](docs/credits.md)

Cristian Safta chose the problem and directed the project. Codex and delegated agents contributed design, research, implementation and testing. Recorded runs label the source of each reading. Automated tests use simulated providers. [How AI contributed](docs/engineering.md#how-ai-contributed)

Sightline is an independent prototype built with two public Auki libraries. It has no access to Auki’s private systems or data. [Project context](PROJECT_CONTEXT.md)
