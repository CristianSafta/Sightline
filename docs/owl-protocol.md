# Can a local detector find the same package?

This is an **exploratory follow-up** to the [tabletop recovery study](recovery-protocol.md). We already know its outcomes. The two local comparisons below were fixed on 26 December 2026 before running OWLv2 on any scored picture. The reference alone was used to check preprocessing and model equivalence. Nothing here turns these recordings into a fresh test.

The original local DINOv2 method represents a small printed detail. A detector may have better evidence from the whole package or its name. We ask how far each cue alone can go. Astra saw both the reference scene and a description. The image detector receives an extra hand-drawn rectangle around the whole package. These are different inputs. The study cannot isolate an effect of model size, infer instance continuity or identify why any particular model succeeds.

## Frozen inputs

Use [Google OWLv2 B/16 ensemble](https://huggingface.co/google/owlv2-base-patch16-ensemble/tree/cfd3195ba4ea9592eec887ded089f4c08eff231d), Apache 2.0. Check the byte counts and SHA-256 digests in [weights.py](../tools/owl/weights.py). Load only the official safetensors checkpoint and seven configuration and tokenizer files. No remote code. The [OWLv2 paper](https://arxiv.org/abs/2306.09683) describes large-scale self-training on web images. Prior exposure to this product or related imagery is unknown.

Use the same unmarked 640 × 480 RGB pictures and shuffled order as the original study. Keep the 16 development pictures separate from the 96 pictures from ten other recordings. Read each scene once. Supply no masks, depth, other query views, scene names, frame numbers, co-occurring labels or other methods' answers to either detector.

- **Text** uses only the phrase `red and cream tomato soup can`. No ensemble of prompts or product image.
- **Image** uses only the complete can from the single-can recording at frame zero. The unmodified PNG has SHA-256 `70afc9badb33da56154bc4afe2c95df8b78b540ed775647792871b46510307f0`. The manually chosen rectangle has x from 304 through 359 and y from 279 through 367 inclusive. Crop before resizing. Its 56 × 89 RGB bytes in row-major order have SHA-256 `3e47ac91ca66ffd71baeee5eed3974032fadbe6e488f41048ce08c0917b2ef03`. Cache the embedding of its highest-objectness patch from the official image-query path. No text or scene background outside the crop.

## One point or no report

Use Transformers 5.27.1, the pinned PIL image processor with its default square padding and 960 × 960 resize, CPU float32, three PyTorch threads and batch size one. OWLv2 has separate text and vision encoders. Run the text forward pass and reuse the unconditioned scene grid and boxes for the image head. Verify exact equality of every image logit and box with a separate `image_guided_detection` pass on the reference scene before proceeding.

In each mode keep the largest raw class logit of 3,600 patches. Break ties by first index. Keep its normalized center and size even when withheld. Use the [library example cutoffs](https://github.com/huggingface/transformers/blob/v5.27.1/src/transformers/models/owlv2/modeling_owlv2.py) on the sigmoid of that raw logit. Accept at least **0.10 for text** or **0.90 for image**. These examples supply reproducible operating points, with no claim of calibrated probabilities. Avoid the [image helper's display values](https://github.com/huggingface/transformers/blob/v5.27.1/src/transformers/models/owlv2/image_processing_pil_owlv2.py) because it rescales scores relative to each scene's strongest detection.

The original image occupies the top left of a 640 × 640 padded square. Report the pixel containing the winning center, computed as floor(640 × cx), floor(640 × cy). Withhold for a point outside 0…639 by 0…479 or below its cutoff. No clipping, second choice, mask refinement or detector fusion. The center can land on an occluder.

## Evaluation fixed before reading the queries

Follow the original [scoring rules](recovery-protocol.md). For each reader count hits on the visible mask, wrong pixels and withheld locations among 47 visible targets. Count false reports and correct withholds separately on 48 other-product pictures. Record the one visibility exclusion separately. Show per-recording counts and paired outcomes with the archived Astra decisions. Frames from a recording are correlated.

For each mode also report where the top center would land without a score cutoff. This separates the choice of a box center from rejection. As a diagnostic upper bound, count correct centers with a raw logit strictly above every in-bounds distractor winner. That is the most visible hits any single score cutoff could keep here with no false distractor reports. Off-target points on visible pictures may remain. This uses the labels after scoring and supplies no operating cutoff. Never replace either fixed decision with this bound. Compare correct hits at the fixed thresholds alongside false proposals, wrong points and CPU cost. A new camera and visually similar cans would be needed for a fresh comparison.

Store one elapsed time per picture for both heads together from PNG decoding in memory through selection of both winners. Exclude file reads, initialization, reference checks, masking and scoring. Report median and nearest-rank 95th percentile, setup time and process peak working set. These are shared-machine measurements. They do not estimate Astra latency or cloud cost.

## Reproduction

From the repository root on Windows use the locked Python 3.12 CPU environment. For a fresh clone create it with `uv sync --frozen --extra local`. With the original study pairs already cached, omit the first three commands below. They acquire public data and prepare the exact shuffled inputs. No model or images are required for the offline score check.

```powershell
.venv\Scripts\python -m tools.soup.source solo
.venv\Scripts\python -m tools.soup.cases solo
.venv\Scripts\python -m tools.soup.cases held
uv pip install --python .venv\Scripts\python.exe --target .local/owl/deps --only-binary :all: -r tools/owl/requirements.txt
.venv\Scripts\python -m tools.owl.weights --fetch
$env:PYTHONPATH = (Resolve-Path .local/owl/deps).Path
.venv\Scripts\python -m tools.owl.run
.venv\Scripts\python -m tools.owl.replay --collect
```

The reader writes `.local/owl/raw.json` once. Score it against [the archived masks and answers](recovery-results.json) to create `.local/owl/results.json`. Use a fresh workspace to repeat inference. Timings and floating-point results may vary. To verify the published numbers alone run `.venv\Scripts\python -m tools.owl.replay` in the base environment. The replay checks hashes, pairing, coordinates, threshold decisions, masks, timings and totals from the recorded winners. It cannot certify that each recorded winner was the neural network's true maximum without rerunning inference.

Input imagery and target masks by Tzu-Yuan Lin, Ho Jae Lee, Kevin Doherty, Yonghyeon Lee and Sangbae Kim, [Point2Pose](https://arxiv.org/abs/2604.10415). The source [YCBMultiTrack](https://huggingface.co/datasets/tzuyuanlin/YCBMultiTrack) is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Numerical results identify recording and frame. This test concerns one product and one laboratory.
