# Which look goes with the next pickup?

With a quarter of a second still to go, the **last stable look** matched the object picked up in 9,951 of 15,516 cases. The **first stable look** matched in 3,897. The object viewed for the most time fell between them at 7,465. This makes a case for asking about two moments. The opening tells us where the person looked early. A later observation may be more relevant to the object they handle.

These are measured eye rays during **virtual shelf sorting**. No Astra estimates, real store visitors or purchases appear in these results. The source study is [Keshava, Nezami, Neumann, Izdebski, Schüler and König, PLOS Computational Biology (2024)](https://doi.org/10.1371/journal.pcbi.1012529). They measured how people coordinate looking and acting as they sort 16 objects by colour and shape on a five-by-five shelf. We used their [public tables](https://osf.io/gq6aj/) to ask a different question.

## One fair comparison

For every pickup we used samples after the previous release, or since trial start. We stopped strictly before the point 250 ms ahead of the next controller pickup. Each run had to name one object for at least 100 ms. A different object, missing ray, non-object hit or sampling gap over 50 ms broke a run. A named shape and colour had to match the controller object exactly. The clock comes from the controller. If we had to find that instant in untrimmed footage, we would also have to measure misses and false events.

| Rule | Correct | Incorrect | No answer | All pickups | When answered | Expected matches after shuffle |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First stable look | 3,897 | 9,662 | 1,957 | 25.1% | 28.7% | 1,119.1 |
| Most accumulated time | 7,465 | 6,094 | 1,957 | 48.1% | 55.1% | 1,202.2 |
| Last stable look | 9,951 | 3,608 | 1,957 | 64.1% | 73.4% | 1,311.9 |

All rules answered the same 13,559 pickups (87.4%). The shuffle keeps each rule’s exact object counts and abstentions within each trial and randomly reassigns its answers. This controls for recurring objects and unequal target frequencies. It has no information about when a particular pickup occurred.

When the first and last objects differed, **6,349** later looks were correct, **295** earlier looks were correct and **1,576** named two wrong objects. Where the two agreed, 3,602 were right and 1,737 were wrong. A shift can be informative, and agreement can still be misleading.

The last look improved on the first by **39.0 percentage points** across all eligible pickups. Resampling 48 people as whole units 20,000 times gave a 95% interval of 35.6 to 42.6 points. All 48 had improvements. Weighting each person equally gave 40.0 points. The last look also improved on most time by 16.0 points (14.7 to 17.4). These are conditional results on a sorting task. The intervals cannot describe transfer to another environment.

## How early can you stop?

| Stop before pickup | Answered | First | Most time | Last |
| --- | ---: | ---: | ---: | ---: |
| 1,000 ms | 8,144 | 936 | 1,708 | 2,526 |
| 500 ms | 11,328 | 2,240 | 4,299 | 6,236 |
| 250 ms | 13,559 | 3,897 | 7,465 | 9,951 |
| Just before pickup | 14,662 | 4,895 | 10,094 | 12,000 |

Every row starts with the same 15,516 events. Stopping earlier can remove all the eligible evidence. A 50 ms minimum run at the 250 ms cutoff yields 14,451 answers and 11,186 last-look matches. A 200 ms minimum gives 10,814 answers and 7,285 matches. We fixed 100 ms before scoring. A quick hit can be a noisy measurement. These values provide no recommended camera frame rate.

The result also held in both instruction groups and at the start of a trial. A glance back to a prior object cannot explain the entire difference. Among 7,992 later pickups whose first named object differed from the previous one, the first look matched 3,473 times and the last matched 6,063. The [predeclared comparison](virtual-shelf-protocol.md) therefore supports showing the later observation as well as the first.

## Why our denominator differs from the paper

The authors report 12,403 displacements in 999 trials after exclusions. The 48 public CSVs contain 8,080,552 samples with 15,532 controller pickups in 1,054 trials. We included repeated moves and same-cell releases, and compared the object names at pickup and release. A same-cell controller event cannot establish physical removal or return. Our analysis does not use coordinates to infer which row the person was looking at.

One trial with 16 pickups failed event alternation. An additional check on the original file order found that trial and one more had a backward clock jump. Sorting the second trial interleaved blank records but left matching controller labels at its endpoints. As a sensitivity check, excluding both trials left 15,497 pickups and a gain of 39.07 points, compared with 39.02 in the planned analysis. Removing all 702 same-cell events from the main comparison left 14,814 pickups. First and last matched 3,716 and 9,581 respectively.

## Reproduce the arithmetic

Run `python -m scripts.virtual_check` for consistency checks on the [public summaries](virtual-shelf.json) and `python -m pytest -q tests/test_virtual_shelf.py` for synthetic boundary cases. Two independently implemented counters agreed on the main counts, disagreement tables, matched shuffle expectations and paired intervals. The [source script](../tools/virtual_shelf/study.py) is the one maintained here.

For a source-level recount, obtain the 48 version-one CSVs from the [subject data folder](https://osf.io/gq6aj/files/osfstorage/620635866bcd76013f98a8ae) in the original project. The [file list](https://api.osf.io/v2/nodes/gq6aj/files/osfstorage/620635866bcd76013f98a8ae/?page%5Bsize%5D=100) supplies their hashes. Keep their names inside `.local/vr-shelf13/data`. Run `python -m tools.virtual_shelf.study` with the [project environment](../README.md#verify-the-build). It validates all hashes, reads one participant at a time and verifies the grouped output. No participant files or event rows are distributed.

The underlying eye samples come from a headset with a known virtual scene. A fixed shop camera sees the face at a distance, often from the side, and may be drawn toward a visible hand. That is why the next test has to vary eye direction separately from hand direction.
