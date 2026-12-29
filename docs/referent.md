# Do labelled examples help with real photographs?

**On these 36 pairs, GPT-6.3 Astra got both targets right 30 times from the photograph, 33 with a close-up and 36 with two labelled examples.** Examples resolved three uncertain answers. They left all 69 definite close-up answers unchanged.

That last result is easy to overstate. One person, two named objects at a time and a calibrated example for each object make this a narrow test. The photographs come from [Zhang et al., Findings of ACL 2026](https://aclanthology.org/2026.findings-acl.504/). Their main study used one actor looking at tabletop objects on request. A fixed head instruction still allows small movements. No eye tracker verified the target. Neither the camera nor the task represents passing customers in a store.

In **Shopper → Astra readings → With examples**, compare the two sets of results, then pick any square under **Which pairs changed?**. The original replies are mapped back to the objects on the left and right of the image. The photographs remain with the [authors](https://zoryzhang.github.io/gaze/).

## The comparison

In the [rendered shelf study](glance.md), adding two labelled examples changed the answer on a test the unassisted reader failed. We fixed a [follow-up plan](referent-protocol.md) for real photographs. For each of 18 settings we used four photographs combining both head instructions and both eye targets. This provides two matched eye pairs per setting. The actor was asked to point his head towards the same object in both pictures of a pair. The correct eye target changed. Getting both right is impossible for a rule that always repeats its first choice. Independent uniform A/B guesses would get nine pairs right on average.

| Input | Pairs right / 36 | Correct / 72 | Answered / 72 | Correct when aligned / 36 | Correct in conflict / 36 | All four right / 18 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Photo | 30 | 66 | 72 | 34 | 32 | 13 |
| Close | 33 | 69 | 69 | 34 | 35 | 16 |
| Examples | 36 | 72 | 72 | 36 | 36 | 18 |

**Photo** supplies one unmarked 448 × 448 picture. **Close** keeps the picture and adds a magnified face crop. **Examples** also shows a labelled crop of the same actor looking at each object with a freely chosen head direction. The descriptions of the inputs differ. All 216 first replies came from separate Codex sessions, shuffled across conditions. Each session saw one query. It could say unclear. There were no rejected presentations or retries.

- **Examples versus Close, primary comparison.** The two methods both solved 33 pairs. Examples gained three and lost zero. No pair defeated both. Two gains came from setting 03, one from 12, and the differences for the remaining 16 settings were zero. All three were front views at the closest spacing. Each involved the object farther right in the image. The letter was A twice and B once.
- **Close versus Photo.** Both solved 28 pairs. Five improved and two were lost. Both missed one. The aggregate gain conceals the two losses. All six Photo errors were at the second site.
- **Head as a competing cue.** In the opposite pairing, keep the eye target fixed and change the head instruction. Of 36 pairs, the answer followed that head change both ways three times for Photo and zero for Close or Examples. Individual answers matched the head 38, 34 and 36 times out of 72 respectively.
- **Coverage.** In the primary eye pairs, all six unsolved Photo pairs gave the same choice twice. All three unsolved Close pairs had an unclear answer. There were no reversed eye pairs. At 69 definite decisions the close-up had already made zero errors among them. The observed gain from examples was coverage.

| Both eye targets right | Front | Left view | Right view | Wide | Medium | Closest |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Photo | 10/12 | 10/12 | 10/12 | 11/12 | 11/12 | 8/12 |
| Close | 9/12 | 12/12 | 12/12 | 12/12 | 12/12 | 9/12 |
| Examples | 12/12 | 12/12 | 12/12 | 12/12 | 12/12 | 12/12 |

The camera and spacing columns group the same pairs twice. There are no independent shopper replicates. We cannot rule out other visual cues or previous exposure to public photographs. The [additional checks](referent-sensitivity.md) show what survives small changes in face-box location, describe the integer crop margins and test three simple matching rules. Nearest grayscale reference solved zero pairs. For all 24 pairs at oblique views, the objects lay on the same side of the face-box centre.

## What the published readers did

We also recomputed results from the authors’ [released responses](https://github.com/zoryzhang/referential-gaze/tree/ed9a25591d31de4994f0ecbe3e6490e007493423). These readers were run by the authors, under different prompts, choices, repetitions and input conventions. They did not receive the extra views in our Examples test. These counts put the task in context. They do not isolate a model improvement.

| Public sample | Reader | Aligned | Conflict | Correct pictures | Both right |
| --- | --- | ---: | ---: | ---: | ---: |
| Our 36 pairs | Gaze-LLE ViT-B/14 with head box | 31 | 4 | 35/72 | 1/36 |
| Our 36 pairs | GPT-5.2 | 23.44 | 16.06 | 39.50/72 | 5.56/36 |
| All 103 eligible pairs | Gaze-LLE ViT-B/14 with head box | 84 | 18 | 102/206 | 2/103 |
| All 103 eligible pairs | GPT-5.2 | 64.81 | 45.63 | 110.44/206 | 14.19/103 |

The original choices were shuffled. We joined them by object name and checked the letter mapping in each presentation. All 3,502 included answers agreed with the authors’ scoring. For GPT-5.2 we matched the two pictures at the same prompt index and averaged over 16 indices. The exact pair totals were 89/576 and 227/1,648. The human scores in the paper concern other photographs from a pilot. We exclude them here.

## Reproduce

In the project environment, run `python -m scripts.referent_check` for the [saved first answers](referent.json), protocol hash, geometry balance, order, pairing and score arithmetic. That offline check needs no downloaded photographs. A reviewer can also regenerate the inputs and published comparison from these three files.

1. [Original image table](https://huggingface.co/datasets/Zory/gaze-referent-stimuli/resolve/18685cecae567815c339b96928a9ecd422c07c94/data/train-00000-of-00001.parquet) from the [Apache-2.0 dataset](https://huggingface.co/datasets/Zory/gaze-referent-stimuli/blob/18685cecae567815c339b96928a9ecd422c07c94/README.md).
2. [Stimulus annotations](https://raw.githubusercontent.com/zoryzhang/referential-gaze/ed9a25591d31de4994f0ecbe3e6490e007493423/stimuli_1766691418.csv) and [original trial responses](https://raw.githubusercontent.com/zoryzhang/referential-gaze/ed9a25591d31de4994f0ecbe3e6490e007493423/result_1771518084_20251124F_20260220F_20251123_20251124.csv) from the [CC0 repository](https://github.com/zoryzhang/referential-gaze/blob/ed9a25591d31de4994f0ecbe3e6490e007493423/LICENSE).

Keep all three original filenames in one private directory. Use the project’s locked Python 3.12 environment with the `bench` group installed.

```sh
python -m tools.referent.score --replay --source /path/to/study
python -m tools.referent.sensitivity --source /path/to/study
```

The [replay](../tools/referent/score.py) verifies the source digests, reproduces the selection and crop positions and matches each regenerated PNG and prompt to the archived hashes. It recomputes the [published comparisons](../tools/referent/published.py) and scores our saved answers. It makes no model calls. The two-object stimulus CSV reverses the spacing codes in the Parquet and result files. On all 318 binary photos we checked that the two numbers sum to four. Object separations in the image confirm the order. No conversion is assumed for other choice counts.

A [follow-up on 18 other pairs](referent-stress.md) keeps the full photograph and changes only specific regions. Astra answered all 36 pictures at quarter face detail. It got both targets right in one pair.

## Implication for a known shelf

Keep the experimental calibration separate from the default customer workflow. A system receiving one clip usually lacks examples of that particular person looking at labelled products. It should be able to leave a look unresolved and still report a visible reach or removal. Test the exact aisle view against [independent hand and eye references](visit-pilot.md) before using these estimates in an operational decision.
