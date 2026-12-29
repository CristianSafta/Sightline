# When the picture loses eye detail

**Astra picked an object in all 36 pictures at quarter detail. It got both targets right in only one of 18 pairs.** It was right in 16 of 18 pictures when head and eyes pointed to the same object and 2 of 18 when they disagreed.

A separate control covered the eyes with a grey strip. All 23 definite answers then agreed with the head instruction, including 11 errors. A strip the same size lower on the face preserved 16 of 18 pairs. For an operator, the implication is simple. A high answer rate can hide lost information. Check the actual view with known targets and keep the hand observation useful when the look is unresolved.

Open **Shopper → Astra readings → Face detail**. Choose a row, then compare pictures where head and eyes agreed or disagreed. Change the view or spacing, or open the individual answers. “All 180 readings” saves the full test regardless of the filter.

## Test

The [authors](https://aclanthology.org/2026.findings-acl.504/) photographed one person looking at named objects on a table. We excluded all 108 photographs used in the [earlier comparison](referent.md), including its examples. For each of 18 other settings we picked one head instruction and two eye targets. Head instructions and object naming were balanced across the sample. The experiment used no labelled examples.

Each of the 36 photos was presented in five forms. The same two named choices, 448 × 448 frame and prompt were used for each. The [fixed plan](referent-stress-protocol.md) specifies the masks, sample, order and comparisons. We checked mask positions visually before collecting replies. Each presentation used a fresh GPT-6.3 Astra session in Codex. We kept the first answer, including “unclear”. All 180 sessions passed the one-image checks.

In **Half** and **Quarter**, each 2 × 2 or 4 × 4 block in the face region becomes one average colour. The authors’ face widths ranged from 52.3 to 96.2 pixels. At the median the three versions have about 72, 36 and 18 samples across the face. The full photo stays the same size. The two **strip** conditions place identical solid rectangles at different heights on the original. We preserved the target objects in all five versions.

## Results

A pair only counts if both answers match their respective eye targets. A head-only rule gets half the pictures and zero pairs. Independent uniform guesses would solve 4.5 pairs in expectation. “Same” means the same definite answer twice. “Unclear” at the pair level means at least one unclear answer.

| Input | Both right | Same | Reversed | Unclear pairs | Right / 36 | Answered / 36 | Aligned right / 18 | Conflict right / 18 | Followed head / 36 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 14 | 3 | 0 | 1 | 32 | 35 | 18 | 14 | 21 |
| Half | 13 | 4 | 1 | 0 | 30 | 36 | 16 | 14 | 20 |
| Quarter | 1 | 16 | 1 | 0 | 18 | 36 | 16 | 2 | 32 |
| Lower strip | 16 | 2 | 0 | 0 | 34 | 36 | 18 | 16 | 20 |
| Eye strip | 0 | 11 | 0 | 7 | 12 | 23 | 12 | 0 | 23 |

### Changes on the same pairs

| Change | Both solved | Lost | Gained | Neither solved |
| --- | ---: | ---: | ---: | ---: |
| Lower strip to eye strip | 0 | 16 | 0 | 2 |
| Original to Quarter | 1 | 13 | 0 | 4 |
| Original to Half, exploratory | 12 | 2 | 1 | 3 |

In the first comparison, 10 correct individual answers became wrong and 12 became unclear. In the second, 14 correct answers became wrong. The eye strip prompted abstentions. Reducing detail to a quarter did not.

At setting 13, part of a wooden target extended into the face rectangle. We protected the affected blocks and shifted the lower strip before the first run. The prespecified check without this pair gives 13, 13, 1, 15 and 0 solved out of 17, in table order. The eye strip lost 15 pairs and Quarter lost 12, with no gains in either comparison.

### Pairs solved by camera and object spacing

| Input | Front / 6 | Left / 6 | Right / 6 | Wide / 6 | Medium / 6 | Close / 6 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 6 | 4 | 4 | 5 | 5 | 4 |
| Half | 6 | 2 | 5 | 4 | 5 | 4 |
| Quarter | 0 | 1 | 0 | 0 | 0 | 1 |
| Lower strip | 6 | 4 | 6 | 5 | 6 | 5 |
| Eye strip | 0 | 0 | 0 | 0 | 0 | 0 |

The camera and spacing columns group the same 18 pairs in two ways. The sample cannot establish a camera specification. Block means simulate one kind of detail loss. The eyes, eyelids and nearby features can all change together. The actor followed instructions without an eye tracker, and small head or body differences remain possible. The results say nothing about whether a new customer would pick up a product.

## Verify the evidence

Run `python -B -S -m scripts.photo_recount` from the project root with Python 3.12 to independently recount the [saved replies](referent-stress.json) and the [earlier comparison](referent.json). This requires only the standard library. It checks the stored answers, identifiers, prompts and summary arithmetic. The images stay with the authors and the private session handles stay with the operator.

For a pixel-level replay, follow the [source instructions](referent.md#reproduce) and run the following with the project’s research dependencies.

```sh
python -m scripts.referent_check
python -m tools.referent.stress_score --replay --source /path/to/study
```

The replay rebuilds the sample, masks and PNGs from the pinned originals, compares them with the recorded digests and rescores the replies. It makes no model calls. Use the [visit pilot](visit-pilot.md) to test a specific camera against independent references.
