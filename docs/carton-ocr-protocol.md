# Carton OCR control

**Secondary question.** How far can reading printed words get on the [same 96 photographs](cartons-protocol.md)? Keep DINOv2 with ridge and colour as the main comparator. OCR uses no labelled examples at inference. Its bilingual dictionary and grouping rules reflect training observations. Differences from Astra can reflect these choices and the models’ training data.

[Chen et al., Unitail, Table 4](https://www.ecva.net/papers/eccv_2022/papers_ECCV/papers/136670695.pdf#page=14) found that text helped visual classifiers distinguish similar products. They matched aligned crops to a gallery. This trial starts from a whole photograph and sometimes omits the correct answer.

## Inputs and model

The [runner](../tools/carton_ocr/run.py) checks its freeze before opening any trial input. For each opaque key it reads only `read.txt` and `1.png` and verifies the key against their digests. It processes keys in lexical order without carrying answers forward. No omitted ID, true name, original path, reference image, human box or other reader output enters the matcher. Use one offline CPU pass per photo, one image or text line per inference. Do not replace a failed read.

Use PaddlePaddle’s official [PP-OCRv6 Small ONNX detector](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_det_onnx/tree/28fe5895c24fd108c19eb3e8479f4ab385fbfc62) and [recognizer](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx/tree/b8f84f0b80c529de40b4fbb3544b84fa7233a513). Both repositories specify Apache-2.0. The two ONNX files total 31,039,890 bytes before configuration and runtime. [Zhang et al., Appendix A](https://arxiv.org/html/2606.13108v1#A1) list Swedish and English for the same recognizer. The [weight manifest](../tools/carton_ocr/weights.py) pins both revisions and four SHA-256 digests.

The [reader](../tools/carton_ocr/reader.py) provides its own pre- and postprocessing. Resize the BGR detector frame to a minimum short side of 736, rounding sides to multiples of 32. Use the model normalization, probability above 0.30, rectangle mean at least 0.60 and outward offset of 1.5 times area divided by perimeter. Rectify each surviving box from the original image. Scale to 48 pixels high, pad to at least 320 pixels wide and cap at 3,200. Use greedy CTC decoding and the arithmetic mean of retained character scores. No orientation model, document unwarping, manual crops or second pass. This tests this implementation with fixed settings.

## From words to a decision

Before freezing, we ran the reader on one training image per variant. The training examples showed that the two words in *red grapefruit* can occupy separate lines and that fat percentages can sit near the carton base. We used those observations to set two grouping rules below. We also tested synthetic prompts, lettering and a blank frame. These are design checks, with no estimate of trial accuracy.

1. Retain lines at score 0.60 or above if the centre of their bounding rectangle lies within 25–75% of the width and 10–90% of the height. Apply NFC normalization and case folding. Preserve Swedish letters. Match entire words or two consecutive fragments joining to one dictionary word. Normalize comma and dot decimals only in explicit percentages. Never infer a missing decimal point.
2. Group lines carrying relevant cues using connected components. Require horizontal overlap of at least half the narrower width and vertical gap at most the taller height. If there are exactly two groups and one is solely a single percentage line, attach it to the other group if horizontally aligned with a cue there and that group contains no percentage. Combine *red* and *grapefruit* within a group, taking the weaker score. This geometry may miss off-centre targets or join neighbouring cartons.
3. [Parse only the listed options](../tools/carton_ocr/match.py). Use the following required cues, counting each at most once per group. Shared language cannot establish a specific line of milk.

| Family | Required evidence |
| --- | --- |
| God Morgon | Single fruit plus *only* or *enbart*, or both orange and red grapefruit for the blend. Swedish equivalents include *äpple*, *apelsin* and *röd grapefrukt*. A literal 100% directly before a fruit name also supplies *only*. Generic 100% juice does not. |
| Tropicana | Both words of Pressed Apple, Golden Grapefruit, Smooth Orange or Mandarin Morning. |
| Arla milk | Organic (*ekologisk*, *eko*), lactose-free (*laktosfri*) or regular (*vanlig*) plus 1.5%. For regular 3%, require *standardmjölk* and 3%. *Mellanmjölk* and *mellanmjölkdryck* are compatible with all three 1.5% variants and earn no points. |
| Arla yoghurt | Mild, vanilla (*vanilj*) and 2%, or mild, plain (*naturell*) and 0.5%, or plain and 3%. |

For each option, average the best line score for each required cue in one group, giving missing cues zero. Take its highest group average. Force the highest scoring letter. The first listed option wins an exact tie. With no usable text, every score is zero. Record whether the two highest scores tied.

Accept only a unique winner with all cues scoring at least 0.80 in one group and no other group. Any incompatible recognized cue, including a known qualifier outside the options or a detected negation (*ej*, *inte*, *not*) on a relevant line, vetoes acceptance. A single fruit and a regular milk often lack an explicit qualifier, so coverage may be especially low there. A high OCR score cannot establish product identity.

Rank within each family by descending `(2 × tier + gap) / 5`. Tier 2 means accepted, 1 means a compatible positive but incomplete, weak or tied reading, and 0 means conflict, multiple groups or zero score. The gap is the unrounded difference between the two best option scores. Apply the main protocol’s row tie break, 24-proposal budget, paired error counts and family sensitivity checks in a separate scorer. This ranking is ordinal. Keep false accepts on omitted products separate from wrong accepts on listed products.

## Replay

In a fresh project checkout with Python 3.12, a base development environment and the blinded inputs already staged, use PowerShell from the project root. The separate environment adds no dependencies to the application. Only dependency setup and the explicit weight fetch require a network.

```powershell
$dir = Join-Path (Get-Location) '.local/carton-ocr'
$env:UV_CACHE_DIR = Join-Path $dir 'uv'
$env:UV_PYTHON_DOWNLOADS = 'never'
$env:PYTHONDONTWRITEBYTECODE = '1'
$py = Join-Path $dir 'venv/Scripts/python.exe'
uv venv --python .venv/Scripts/python.exe "$dir/venv"
uv pip install --python $py --only-binary=:all: -r tools/carton_ocr/requirements.txt
& $py -m tools.carton_ocr.weights
& .venv/Scripts/python.exe -m pytest -q tools/carton_ocr/test_reader.py
$freeze = & $py -m tools.carton_ocr.run freeze
$freeze
```

Record and compare the printed fingerprint before proceeding. The digest covers the protocol, Python files, dependency pins and weight manifest. The separate run command requires that digest and refuses to overwrite a previous run.

```powershell
& $py -m tools.carton_ocr.run run $freeze
```

Keep all outputs under the ignored `.local/carton-ocr/` directory. The private `results.json` maps each key to its guess, acceptance, rank, top tie, prompt and PNG digests, and nanosecond timings. Inference includes image decoding and all OCR processing. Elapsed time adds option parsing and matching. Both exclude file I/O. The private `run.json` logs initialization, total wall time through prediction and content digests. Timings vary and are part of the output hashes. The private `lines.json` contains unrestricted text and locations. Publish only aggregate statistics, code and input references.
