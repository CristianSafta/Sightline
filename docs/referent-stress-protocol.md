# Which pixels change a photographic gaze judgment?

The original [Photo test](referent-protocol.md) solved 30 of 36 matched pairs. Here we use different settings to ask whether hiding the eyes matters more than covering a similar area below them, and what happens when we reduce face detail. We know the earlier results and have inspected the new pictures for mask placement. Freeze this file, sample, masks and presentation order before collecting any responses to this test.

## Select 18 fresh settings

Use the same pinned [Zhang et al. photographs](https://huggingface.co/datasets/Zory/gaze-referent-stimuli/tree/18685cecae567815c339b96928a9ecd422c07c94), [annotation table](https://github.com/zoryzhang/referential-gaze/tree/ed9a25591d31de4994f0ecbe3e6490e007493423) and ID checks as before. Use main-study SiteB and SiteH two-object records, exclude attention checks and use Parquet spacing (1 widest). A complete setting has two free head looks and all four directed head and eye combinations. Remove all 18 original settings, including both examples and all queries. No new reader sees an example.

1. Order sites B then H. At each site, index the three ordered candidate strings from 0 in lexical order. Use nine cells in row-major order, cameras front, left and right by spacings 1, 2 and 3. Enumerate assignments of complete remaining settings to the cells with each candidate string occurring three times. There are 12 per site. Minimize the total number of unordered pairs of cells that share a row or column and have the same candidate string. At each site two assignments attain the minimum of three. In site order draw once per site from its sorted minimum tuples using a single Python `random.Random(850423).choice` generator.
2. Number settings 01–18 in this order. Define two binary vectors over the cells. In the first, 0 directs the head to the first named object (image-right), 1 to the second (image-left). In the second, 0 assigns the first named object to A, 1 to B. Each vector must split 4/5 in either direction per site, 1/2 in each site row, column and object pair, and 3/3 per camera and spacing pooled across sites. This leaves 126 possible vectors for each role.
3. Enumerate ordered pairs of vectors. Equal bits give head answer A. Require the head answer to split 8/10 overall in either direction, 4/5 per site, 2/4 for each pooled camera and spacing, and 1/2 per site and object pair. Equal overall head-side and letter margins force even counts of equal bits. Draw once from the 192 sorted vector pairs using `random.Random(892701).choice`. The draw directs the head to each side nine times and assigns A to the right object nine times, with head answer A eight times.
4. Select both instructed eye targets under the chosen head instruction. The two photos share one letter assignment for all conditions. Head direction is an instruction, with possible motion and framing changes. A case code consists of setting, head letter and eye letter.

## Change one region at a time

All outputs are 448 × 448 RGB. Coordinates start at the top left, include left and top, exclude right and bottom. Work from each original independently. Use the same rectangles for both members of a pair.

- **Native** keeps the original pixels.
- **Half** and **Quarter** change only a fixed face region. Take the union of the six author face boxes at this setting, multiply normalized coordinates by 448, then round left and top down and right and bottom up to multiples of four. Within that box partition into non-overlapping 2 × 2 or 4 × 4 blocks starting at its upper left. For each RGB channel sum the original integers, add half the block area and divide by the area rounding down. Write that integer at every pixel of the block. The 36 query face widths have a median of 72.4 px before snapping, equivalent to about 36.2 and 18.1 samples across at these two scales. This procedure leaves the objects sharp. It simulates reduced local detail without specifying a camera, distance or lens.
- **Eyes** and **Lower** replace one solid rectangle only with RGB (128, 128, 128). The lower rectangle has exactly the same width and height as its eye counterpart. The table fixes the eye rectangle and the lower origin. We inspected both views together without target labels, with their order shuffled privately, and adjusted rectangles before any readings. We checked that visible eyes were covered only in Eyes and neither object was covered. A band can obscure eyelids, brows, nose bridge or surrounding pixels. The controls test sensitivity to the region as a whole.

| Setting | Eye left | Eye top | Eye right | Eye bottom | Lower left | Lower top |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 | 220 | 152 | 274 | 170 | 220 | 180 |
| 02 | 204 | 93 | 278 | 111 | 204 | 143 |
| 03 | 188 | 78 | 261 | 96 | 188 | 116 |
| 04 | 298 | 103 | 352 | 121 | 298 | 132 |
| 05 | 296 | 105 | 338 | 123 | 296 | 136 |
| 06 | 260 | 92 | 346 | 114 | 260 | 133 |
| 07 | 89 | 130 | 150 | 148 | 89 | 160 |
| 08 | 136 | 113 | 196 | 131 | 136 | 151 |
| 09 | 118 | 128 | 176 | 148 | 118 | 156 |
| 10 | 197 | 147 | 244 | 165 | 197 | 176 |
| 11 | 204 | 62 | 270 | 80 | 204 | 99 |
| 12 | 185 | 74 | 255 | 92 | 185 | 114 |
| 13 | 328 | 92 | 385 | 132 | 360 | 133 |
| 14 | 317 | 59 | 376 | 77 | 317 | 96 |
| 15 | 265 | 92 | 322 | 110 | 265 | 126 |
| 16 | 111 | 92 | 172 | 110 | 111 | 126 |
| 17 | 123 | 104 | 186 | 122 | 123 | 137 |
| 18 | 117 | 140 | 164 | 158 | 117 | 170 |

**Setting 13 stays in the sample.** Framing shifts appreciably between these photographs. A fingertip of the wooden hand enters the union box. Preserve the complete tiles in [332, 156, 360, 180) in both Half and Quarter for both pictures. The eye band spans the two eye locations. The lower band shifts right to cover the cheek and some surrounding pixels while clearing the fingertip. No other setting has a protected region or a horizontal mask shift.

## Reader and order

Use the [original Photo question](referent-protocol.md) in every condition, substituting the object names. Remove the quote prefix and append one LF.

> A person is looking toward one of two objects on the table. Use A for the {A} and B for the {B}. Based on the eyes, head and perspective, which object appears to be the target? Use U if unclear. Do not identify the person or infer intent. Return exactly one capital letter.

Strip metadata, encode PNG at compression level 3 and use the [anonymous hash and presentation checks](glance-protocol.md). Sort the 180 unique codes, then shuffle once with Python `random.Random(314870).shuffle`. Use a fresh GPT-6.3 Astra context per presentation, with one instruction read and a single image view. Keep first answers, with no extra inputs, second decisions or repeats. Treat an invalid presentation, missing answer or anything besides a single A, B or U after trimming as U. Keep photographs and session handles private.

## Outcomes fixed before scoring

The denominator is 18 pairs per condition. A pair succeeds only if both answers match the instructed eye targets. The two primary comparisons measure the change from Lower to Eyes and from Native to Quarter. For each show gains, losses, both and neither on the same pairs. Report Half versus Native as exploratory. Repeat the two primary comparisons with setting 13 omitted (17 pairs) as a predefined sensitivity check. Keep the full results first.

For each condition, count pairs solved, reversed, unchanged A/B or incomplete (either U). Give individual matches, A/B coverage, abstentions, agreement with the head, and correctness on aligned and conflicting targets. Break down results by camera and spacing. Independent uniform guesses would solve 4.5 pairs in expectation. A fixed head answer solves none. Report descriptive counts without population intervals. One actor on a tabletop cannot establish performance for new shoppers or vertical shelves. Do not change any setting, mask, decision or denominator based on answers.
