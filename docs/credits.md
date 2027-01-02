# Credits and reuse

Cristian Safta directed the project. [Engineering decisions](engineering.md#how-ai-contributed) describes how Codex assisted the work and how recorded reader outputs were checked. Sightline is independent of Auki and the dataset authors. Inclusion of a library, dataset or citation does not imply endorsement.

**Project licensing.** This repository currently provides no project-wide open-source license for original Sightline code or artwork. Contact the owner about reuse. Third-party works retain their own terms. Keep their notices and attribution with any permitted distribution. The [distribution builder](../scripts/showcase.py) assembles the software, type and media credits for packaged builds.

## Demo media

| Files under [demo](../demo) | Source and changes | Attribution and details |
| --- | --- | --- |
| `scene.*`, `rotation/`, `subtle/`, `stills/` and `empty.webp` | Rendered shelf scenes, posed adult character, original product artwork and extracted frames | [Scene credits and fonts](scene.md#credits), [Microsoft Rocketbox MIT license](../tools/scene/ROCKETBOX_LICENSE.txt), [revision](revision.md) |
| `encounters/` | Scripted visits at the drinks display, including comparison films, stills and QR card examples | [Scene and measurements](encounter-scene.md), [repeated reaches](encounter-cycles.md), [shelf map](encounters.md#optional-auki-shelf-map), [Microsoft Rocketbox MIT license](../tools/scene/ROCKETBOX_LICENSE.txt) |
| Optional `shopbench/` and `shopbench-reach/` | Animated visits with 24 [Microsoft Rocketbox adult rigs](https://github.com/microsoft/Microsoft-Rocketbox/tree/0943055db6ec570bcef9f2c8b41c9e5467c808f9/Assets/Avatars/Adults) and the project's product artwork | [MIT license](../tools/scene/ROCKETBOX_LICENSE.txt), [rendering and assets](../tools/scene/shopbench/README.md), [datasets and controls](shopbench-running.md#install-the-data) |
| `customer/`, `glance/`, `reach/`, `revisit/`, `transfer/` and `path/` | Scripted movements, camera changes and transfers using the shelf scene | [Customer rig](../tools/scene/customer/README.md), [eye controls](../tools/scene/glance/README.md), [revisit](../tools/scene/revisit/README.md), [transfer](../tools/scene/transfer/README.md) |
| `registration/` | Printable calibration cards and setup example | [Marker design](markers.md) and [card builder](../scripts/cards.py) |
| `aisle/` | ShelfWise by FORM, *SKUs on shelves PL* 1.0. Cropped shelf views, metadata removal and overlays. | [Credit, funding and CC BY 4.0 source](aisle.md#credit) |
| `angles/` | Kshirsagar, Fortuna, Xie and Hoffman. Masked stills extracted from the shelving and handover dataset. | [Source and CC BY 4.0 attribution](angles.md#limits-and-replay) |
| `finder/` | Lin, Lee, Doherty, Lee and Kim. Cropped and recompressed YCBMultiTrack previews with separate overlays. | [Point2Pose source and CC BY 4.0 attribution](recovery.md#source-and-changes) |
| `robot/` | Allegro, Terreran and Ghidoni. Two METRIC L515 frames with in-app overlays. | [Source and CC BY 4.0 attribution](metric.md#source-and-reuse) |
| `shelf-scale/` | Falcão and colleagues. Cropped and resized AiFi Store views with aligned scale measurements from a separate clock. | [Source and CC BY 4.0 attribution](shelf-scale.md#credit) |
| `workcell/` | Argus Science LLC. Cropped, silent ET3Space overhead sequence with timing annotations. | [Source and CC BY 4.0 attribution](workcell.md#recheck) |

## Software and research materials

- The [pose adapter](../spatial/NOTICE.txt) and [marker adapter](../spatial/markers/NOTICE.txt) have separate notices. Their version manifests identify the [pose module](../spatial/version.json) and [scanner](../spatial/markers/version.json).
- The UI ships React, Lucide icons, fflate, Inter and JetBrains Mono. See the [dependency manifest](../package.json), [lockfile](../pnpm-lock.yaml) and [ZXing notice](../tools/packs/ZXING_NOTICE.txt). The offline and application archives include `THIRD-PARTY.txt`.
- PaGE Small+ uses the [PaGE authors’ implementation](https://huggingface.co/Octopus1/PaGE) and [distilled checkpoint](https://huggingface.co/Octopus1/page-vitsplus). The installer retains the authors’ MIT notice and Meta’s [DINOv3 license](https://huggingface.co/Octopus1/page-vitsplus/blob/main/DINOv3_LICENSE.md) next to the checkpoint. The distribution excludes all downloaded weights and model files.
- Optional model setup downloads weights separately. Read the [Gaze-LLE terms](../sightline/gaze/LICENSE.gazelle), [DINOv2 terms](../sightline/gaze/LICENSE.dinov2), [setup notes](gaze.md#reproducibility-and-credits) and [Open Model Zoo notice](../tools/elevation/LICENSE-OMZ.txt) as applicable.
- [RoboTrack-Bench](../tools/track/README.md), [Grocery Store Dataset](../tools/packs/KLASSON_LICENSE.txt), [MERL](../tools/merl/README.md) and the [retail gaze experiments](reproduction.md#before-reproducing-the-retail-studies) have separate provenance and input requirements. The study reports distinguish included results from source data that must be obtained independently.

When adding media, record the creator, source version, terms, transformations and file mapping. Keep the source notes, packaged credits and [release allowlist](../scripts/package.py) consistent. Never place a private input cache or user library in the distribution.
