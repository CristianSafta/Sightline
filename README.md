# <img src="public/mark.svg" width="36" alt=""> Sightline

[![Verify](https://github.com/CristianSafta/Sightline/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/CristianSafta/Sightline/actions/workflows/verify.yml) [**Download v0.2.1**](https://github.com/CristianSafta/Sightline/releases/tag/v0.2.1) · [Run locally](#run-locally) · [Deploy a preview](#deploy-a-preview) · [Documentation](docs/README.md)

Sightline helps retail researchers review short videos of shoppers at a shelf. It puts estimated gaze, reaches, pickups and returns on one timeline. Select an observation to see the frames behind it.

In the [12-second example](docs/encounters.md#follow-the-red-can), the brightest spot on the heatmap is near the red can. The shopper picks it up, puts it back and ends the visit holding the green can. The video shows the return that the heatmap alone would miss.

[![Sightline’s sample report shows the attention heatmap beside the video timeline, with two pickups, one return and the green can still in hand.](docs/images/encounter-overview.png)](docs/encounters.md#follow-the-red-can)

## Try the sample

[**Download the offline demo**](https://github.com/CristianSafta/Sightline/releases/download/v0.2.1/Sightline.html) (231 MB) and open `Sightline.html` in desktop Chrome or Edge. It uses saved results and needs no installation, API key or GPU. For a smaller download, [watch the 99-second tour](https://github.com/CristianSafta/Sightline/releases/download/v0.2.1/Sightline-tour.mp4) (12 MB) or [read the illustrated walkthrough](docs/encounters.md).

1. In **Key moments**, select **Picked up** at 3.50 s, then **Put back** at 7.50 s. Step through the evidence frames to see when the shopper lets go.
2. Under **Product paths**, follow the green can to **Held at end**. The clip ends before checkout, so we cannot tell whether the shopper bought it.
3. Switch from **Astra** to **PaGE** or **Gaze-LLE**. The heatmap changes for the same video. Dashes in the action fields mean the local model only estimated gaze.

## Run locally

The installed app can analyze your own videos and save reports. Use a trusted computer and desktop Chrome or Edge with H.264 playback. Windows x64 is the tested desktop environment.

### Windows download

Install [uv](https://docs.astral.sh/uv/), extract [**Sightline-local.zip**](https://github.com/CristianSafta/Sightline/releases/download/v0.2.1/Sightline-local.zip) into a new folder and double-click **Start Sightline.cmd** inside `Sightline`. The interface is already built. The first launch downloads Python dependencies. Keep the terminal open.

### From source

Use Git, [uv](https://docs.astral.sh/uv/), Python 3.12, [Node.js 24](https://nodejs.org/) and [pnpm 11.25.0](https://pnpm.io/installation). These commands install the locked dependencies, build the interface and open the app.

```sh
git clone https://github.com/CristianSafta/Sightline.git
cd Sightline
uv sync --locked
pnpm install --frozen-lockfile
pnpm build
uv run --no-sync python -m sightline --open
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/) and choose **Analyze → Explore the sample report**. The [health endpoint](http://127.0.0.1:8765/api/health) should return `{"application":"sightline","schema":1}`. Press **Ctrl+C** in the terminal to stop the server. See [ports, development mode and troubleshooting](CONTRIBUTING.md) if the launcher opens a different library or the browser cannot connect.

## Analyze your own video

Set up one local model, Astra, or both. If you choose both, you can compare their readings at the same moments in the clip.

| Model | What the report includes | Where the video goes |
| --- | --- | --- |
| [PaGE Small+ or Gaze-LLE](docs/encounter-local.md) | Gaze estimates at 12 moments or every frame, plus a camera movement check | Stays on your computer |
| [Astra](docs/encounter-astra.md) | Estimated gaze, product actions and supporting frames | Sends the silent video or selected pictures to OpenAI after approval. API charges may apply. |

**For local analysis**, stop the server and install [PaGE](docs/encounter-local.md#choose-a-local-model) and the head detector from the project folder. Restart the app after the download. [Gaze-LLE](docs/gaze.md#run-it) is also available.

```sh
uv run --frozen --inexact --extra page -m sightline.gaze.page --install
uv run --no-sync python -m sightline --open
```

**For Astra**, select **Connect OpenAI** in the installed app and enter a project key. Review what will leave your computer before approving each run.

On the current source build, **Native video → Adaptive** offers three gaze settings. **Standard** checks roughly once a second, **Detailed** twice and **High density** four times, with at least 12 checks. **Every frame** asks for a separate estimate on each frame of the 12 fps copy. Above 18 seconds, that option splits the work into two paid requests on one upload. The app shows the counts before you approve. [See how Astra verifies each moment](docs/encounter-astra.md#native-video).

Choose **Analyze → Choose video** and select an MP4, MOV or WebM lasting **1–45 seconds**, up to **80 MiB**. Use a steady shot of one shopper with the shelf, hands and face visible. Select your models and start the analysis. Use **History** to reopen reports, inspect observations, export JSON or delete results. [Step-by-step guide](docs/encounters.md#run-your-own-clip)

> [!IMPORTANT]
> Use footage you have permission to process and share. Sightline stores silent copies and reports **unencrypted** in `.local/data` by default. Set `SIGHTLINE_HOME` to select another library. Keep the single-user API on loopback and [back up the library](SECURITY.md#backup-and-restore) before upgrading.

## Deploy a preview

To share the example on a website, extract [**Sightline-site.zip**](https://github.com/CristianSafta/Sightline/releases/download/v0.2.1/Sightline-site.zip) and publish its contents to an HTTPS static host. Keep `index.html` beside `media/`. Enable HTTP byte ranges so visitors can seek through videos. The preview uses bundled data and has no analysis server.

To build and test the preview from source with Chrome installed, run these commands after the source setup.

```sh
uv run --no-sync python -m scripts.site
uv run --no-sync python -m scripts.site --preview
```

Open [127.0.0.1:8766](http://127.0.0.1:8766/) and try seeking in the example. Deploy only the contents of `release/Sightline-site.zip`. See [hosting and verification](docs/site.md) for subdirectories, media checks and common issues.

## What the results mean

The heatmap shows where gaze estimates overlap. A bright region cannot prove fixation or intent. In **Experiments**, compare model outputs with scripted actions and human annotations.

Camera movement no longer hides the heatmap. If the view shifts, a single spot can cover different products over time. Select **Moment** to check a point against the frame that produced it.

Look under **Product paths** for pickups, inspections and returns. The **Access issues & dropped items** row under [**Other observations**](docs/encounters.md#other-observations) counts reaches that fall short, visible obstructions and items that fall. A shopper can pick up a product successfully and still have **None seen** in this row.

- [ShopBench](docs/shopbench-inspection.md) contains 576 synthetic visits. In [432 held-out videos](docs/shopbench-heldout.md), PaGE matched 3,723 of 4,757 eligible gaze samples and Gaze-LLE matched 1,334. The same display and scripted motions recur across shoppers.
- In [eight staged shopping clips](docs/encounter-native-reach.md) from one overhead camera, Astra matched 14 of 20 labeled reaches and reported five more without a match. Check the supporting frames before counting an action.

[Download the optional datasets](docs/shopbench-running.md#install-the-data) · [Review the scoring rules](docs/benchmark-audit.md) · [Explore earlier studies](docs/evidence.md)

## Verify the build

The [React and TypeScript interface](ui) calls a [FastAPI service](sightline) that prepares silent 12 fps video with PyAV and stores reports in SQLite. [Rust and WebAssembly](spatial) support shelf calibration. See the [architecture diagram](docs/architecture.md) and [local API examples](docs/api.md).

After the source setup, choose one verification command. Neither requires a provider key.

```sh
pnpm verify --no-browser  # Windows CI checks
pnpm verify               # Also exercise the installed, offline and static builds in Chrome
```

The [verification runner](scripts/verify.py) rebuilds the UI, tests the app, replays saved evidence and records results in `.local/verification/results.json`. Use Windows x64 for byte-for-byte image checks. GitHub Actions also tests the API and storage on Linux.

[Contributing and focused tests](CONTRIBUTING.md) · [Reproduce studies and build releases](docs/reproduction.md) · [Security and data handling](SECURITY.md)

## Credits and reuse

Cristian Safta directed this independent research prototype. It uses two public Auki libraries. See the [project background](PROJECT_CONTEXT.md) and [how AI contributed](docs/engineering.md#how-ai-contributed).

Sightline has no project-wide open-source license. Contact the owner before reusing original code or artwork. Third-party software, models and datasets have [separate credits and terms](docs/credits.md).
