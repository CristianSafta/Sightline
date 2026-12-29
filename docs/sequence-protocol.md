# A second test in a different store

This is a transfer check after the GOO-Real study. The plan below was set before collecting the new model decisions or scoring them. The two data sources and their estimates stay separate.

## Question

What changes when a camera sees a person moving along a shelf and only the first head location is supplied? Evaluate both the local pipeline and Astra in Codex on ordered frames from [Retail Gaze](https://www.kaggle.com/datasets/dulanim/retailgaze), introduced by [Senarath et al.](https://doi.org/10.1109/DASA54658.2022.9765224). The study uses instructed looks in a supermarket, with substantial occlusion and different camera positions. It can test an engineering assumption. It cannot establish natural shopping behaviour.

## Before opening reference targets

1. Use all available sessions with an initial valid head box and usable ordered frames. Count and report any exclusions. Keep whole sessions together. No training, threshold selection or fitting on this source. The original data split by frame does not define distinct people.
2. Mark one dominant visible product display in each camera view from its initial frame only. Use a clockwise quadrilateral beginning at its upper left. Cover the shelf plane up to the visible edge of the frame. If part is hidden, use the visible shelves to extend its boundaries. If a view contains several bays on the same plane, mark the contiguous display. Use a two-row, three-column grid in each view. Freeze corners before viewing gaze annotations or method results. Coverage of the marked grid itself is an outcome to report.
3. Beginning at the first available annotated head, sample the middle frame of 16 equal index ranges spanning the session. For fewer than 16 frames, use every frame once. Use one additional first-frame guide. Never select frames according to image content, gaze labels or model results. Score only samples with a valid target. A target outside the marked display counts as off.
4. Give independent Codex readers only the marked first-frame guide, ordered images and fixed task. Keep label data, source filenames and study outcomes out of the inputs. Use a fresh reader for each small block of whole sessions. Report unverified session provenance separately from paid API inference.
5. Run the local tracker on every intervening image with the initial head box and the existing operating point. Use the fixed 10 fps sequence convention for its recovery timeout. Use Gaze-LLE with the Intel FP16 runtime at the selected indices, or report a device change. A second diagnostic pass uses per-frame reference head boxes at the same indices to isolate tracking. Do not give reference boxes from later frames to the first two methods.

## Analysis

Use exact zone including off, coverage and on-grid exact accuracy. Compare responses on the same jointly answered samples. Include the raw counts, the paired difference and a descriptive 95% interval from 10,000 resamples of whole participants. Also show withheld answers and evaluate a constant majority-label comparator for context, explicitly labelled as an in-sample baseline. Mark a sample with no usable head for the diagnostic as missing. Compare the two methods' mean absolute error in **share of sampled frames per zone**, per session with equal weight across sessions. Include every scored sample in the denominator and leave unknown predictions unassigned. Report the underlying discretization and abstentions.

The source sequences are sampled frames, with incomplete annotation and a constructed playback rate. A share of samples is not elapsed time. This check cannot establish end-to-end video duration, cost, attribution of individual products, or a statistically representative improvement across stores. Repeated observations within an individual and potential common camera positions limit generalization. Do not distribute the photographs with the project.
