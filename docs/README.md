# Sightline documentation

Start with [Two drinks, one visit](encounters.md#follow-the-red-can). The example follows two cans through a 12-second video and shows how to check each reported action against the footage.

| I want to… | Start here |
| --- | --- |
| Try the example without installing anything | [Offline demo](https://github.com/CristianSafta/Sightline/releases/download/v0.2.1/Sightline.html) · [Illustrated walkthrough](encounters.md) · [Video transcript](https://github.com/CristianSafta/Sightline/releases/download/v0.2.1/Sightline-tour.txt) |
| Analyze my own recording | [Installation](../README.md#run-locally) · [Model setup](../README.md#analyze-your-own-video) · [Data handling](../SECURITY.md) |
| Share the example on a website | [Deploy the static preview](site.md) |
| Develop or integrate Sightline | [Architecture](architecture.md) · [HTTP API](api.md) · [Contributing](../CONTRIBUTING.md) |
| Check the research | [Scoring audit](benchmark-audit.md) · [ShopBench downloads](shopbench-running.md#install-the-data) · [Held-out results](shopbench-heldout.md) · [Study index](#explore-the-research) |

## Shopper video dashboard

Start with the [illustrated report guide](encounters.md). The main dashboard has three destinations. Analyze runs the models, History holds the saved reports and Experiments explains the checks behind the results.

| Question | Where to look |
| --- | --- |
| What do the observation categories and “None seen” mean? | [Other observations](encounters.md#other-observations) |
| How many gaze checks and paid requests will Astra make? | [Native video settings and examples](encounter-astra.md#native-video) |
| How do the models read a video? | [Astra video and stills](encounter-astra.md) · [PaGE and Gaze-LLE](encounter-local.md) |
| How do variants compare across hundreds of visits? | [ShopBench videos and ground truth](shopbench.md) · [Local results and opening gaze](shopbench-phase1.md) · [Astra video and stills](shopbench-phase2.md) · [Run models](shopbench-running.md) · [Compare scores](shopbench-scoring.md) |
| How did we build a known answer? | [Two films with different endings](encounter-scene.md) · [Repeated reaches](encounter-cycles.md) |
| How did we compare the inputs? | [Video and stills results](encounter-results.md) · [Video protocol](encounter-video-protocol.md) · [Four-second visits](encounter-labels.md) · [Longer clips](encounter-selection.md) |
| Does asking for every frame improve Astra’s results? | [Adaptive vs. 12 fps, including costs](encounter-density.md) · [Scoring plan](encounter-density-protocol.md) |
| How well did native video locate real reaches? | [Results on eight MERL Shopping clips](encounter-native-reach.md) · [Scoring plan](encounter-native-reach-protocol.md) |
| Can head pose help when eyes are hidden? | [Paired attention experiment](attention-cues.md) · [Scoring plan](attention-cues-protocol.md) |

## Earlier experiments and research tools

| Task | Guide |
| --- | --- |
| Choose a workflow | [Field guide](field-guide.md) and [two-minute demonstration](demo.md) |
| Review a reach and return | [Shopper](customer.md), [which moments to use](moment-selection.md), [compare counts](compare-reports.md) |
| Conduct a photo survey | [Photo workflows](photos.md), [replay an eight-photo batch](batch.md), [compare visits](visits.md) |
| Score a video | [Label with timed cues](cues.md), [export shelf reports](shelf-reports.md), [read a ranking](photos.md#read-a-ranking) |
| Choose a reader | [Astra or manual answers](astra.md), [Gaze-LLE](gaze.md), [head tracking](detection.md) |
| Locate a shelf | [Calibration](spatial.md), [printed cards](markers.md), [scale checks](scale.md), [3D export](glb.md), [store map](store-map.md) |
| Protect recordings and results | [Data handling, retention and backups](../SECURITY.md) |

## Develop and verify

| Task | Reference |
| --- | --- |
| Set up, test and troubleshoot | [Contributing](../CONTRIBUTING.md), [verification runner](../scripts/verify.py) |
| Understand the implementation | [Architecture](architecture.md), [local API](api.md), [engineering decisions](engineering.md) |
| Rebuild evidence and distributions | [Reproduction](reproduction.md), [static hosting](site.md), [archive smoke test](reproduction.md#try-a-clean-installation) |
| Find the origins of a file | [Media and software credits](credits.md), [scene construction](scene.md), [render changes](revision.md), [steady-head variant](subtle.md) |

## Explore the research

Start with [what the evidence supports](evidence.md). The [research overview](research.md) connects individual experiments to the [original problem](../PROJECT_CONTEXT.md). Treat the results as separate studies. Their populations, cameras and units of analysis differ.

- **Can a camera distinguish where someone looks?** [Photo benchmark](benchmark.md), [findings](findings.md), [survey results](survey-results.md), [rows](rows-results.md), [camera placement](camera-results.md), [fallback policy](camera-fallback.md), [robustness](robustness.md), [head controls](head-control.md) and [sequence transfer](retail-sequences.md).
- **How much do the eyes contribute?** [Rendered controls](glance.md), [target pairs](referent.md), [masking and resolution](referent-stress.md), [elevation](elevation.md), [turn pairs](turn-pairs.md) and [calibration](turn-calibration.md).
- **When do gaze and movement agree?** [Order](attention-order.md), [MoGaze](mogaze.md), [updated gaze](gaze-refresh.md), [workcell replay](workcell.md), [virtual shelf](virtual-shelf.md) and [lifting](kit-lift.md).
- **Which frames preserve a gesture?** [Motion overview](motion-evidence.md), [trimming](visit-windows.md), [hand timing](hand-timing.md), [shelf events](shelf-events.md), [browser sampling](edge-browser.md), [triage](triage.md), [activity sequences](action-chains.md), [after pickup](after.md) and [continuous video](stream.md).
- **Did a product move?** [Scale measurements](shelf-scale.md), [scripted transfers](can.md), [path tracking](path-results.md), [delayed checks](delayed-check.md), [recovery](recovery.md), [packaging](cartons.md), [barcodes](barcode.md) and [crowded shelves](aisle.md).
- **What would support a store inspection?** [Second camera](angles.md), [fixtures](fixtures.md), [domain mapping](domain.md), [robot pose](robot.md), [marker accuracy](metric.md), [confirmation](confirmation.md) and [inspection practice](inspection.md).
- **How could we test the whole visit?** [Pilot design](visit-pilot.md), [review packets](visit-packets.md), [reply validation](visit-replies.md), [timing](visit-timing.md) and [the remaining field question](../PROJECT_CONTEXT.md#what-would-justify-a-field-trial).

A study’s Markdown report explains the result. Its linked protocol records the design, and JSON files hold the measurements or aggregate decisions. Some protocols and data files are checked byte for byte. See [reproduction](reproduction.md) before editing a study.
