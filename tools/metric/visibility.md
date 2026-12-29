# Do nearby exposures give more usable pairs?

Fixed on 26 December 2026 after the [initial experiment](../../docs/metric-protocol.md) and its [readable subset](diagnostic.md). In that experiment single-tag poses were available on just 7 of 150 scheduled small-cell pairs and zero of 36 larger-cell pairs. Only one scheduled pair had a fixed four-centre pose. Readable small-cell camera 1 photos tended to occur near the start of the route and around positions 150–185. In the large cell, camera 2 read tags near 70, 80, 90 and 240. We used those observations to select the following new exposures. Only file metadata from the selected photos was inspected before fixing this plan.

Use the same [METRIC](https://doi.org/10.5281/zenodo.7976757) real ChArUco acquisitions and sensor families under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Exclude pilot number 1 and **all** numbers from both initial schedules, even when the camera differs. Use only the remaining numbers in each inclusive range.

| Panel | Selected route segments | Reason |
| --- | --- | --- |
| Small workcell, camera 1 | 3–16 and 151–181 | Repeatability on new photos near earlier readable targets |
| Small workcell, camera 2 | 65–95 and 231–245 | Transfer the larger room's camera 2 segments to a new viewpoint |
| Large workcell, camera 2 | 65–95 and 231–245 | Test nearby exposures in the less readable setup |

Each row gives 24 photos per sensor. Use ascending order and the original disjoint pairing rule with n = 12. This yields 12 pairs per sensor and 36 per panel. Reuse the three estimators, 1 px diagnostic, thresholds, scoring and missing-case accounting unchanged. Do not add another all-pairs analysis. The primary comparison here is the number within 5° among all 36 attempted pairs for fixed versus single in small workcell camera 1. Also compare spread versus single and report the other two panels and all camera-level counts. Show paired transitions on common cases.

Selection used past visibility and scores. These are new photos of the same apparatus at related poses. The two camera 2 schedules share route positions across different acquisitions. Keep panels separate. Do not infer independent replications, field prevalence, general sensor rankings or absolute pose accuracy. Withhold every missing estimate including target absence. No repairs, frame substitutions or adaptive stopping.
