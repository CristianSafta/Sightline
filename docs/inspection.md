# Does the shelf still need a visit?

At 09:00 a can ends in slot B. At 09:10 a colleague has time for one visit. Before asking them to move the can, check whether the current shelf still disagrees with the active plan.

[Auki’s October demonstration](https://www.auki.com/community/news/auki-community-update-recap-oct-3-2026) already sends a robot to inspect a product and return a picture. The [December 7 update](https://www.auki.com/community/news/auki-community-update-recap-dec-7-2026) describes a retailer’s concern about alerting on every gap. [Quant illustrates another detail](https://www.quantretail.com/en/releaseNote?id=988829). A new implementation photo can resolve a task while planogram approval is pending. Sightline asks when an earlier observation still deserves work and what would justify recording a fix. It has no connection to a live robot or store system.

## Try it

Choose **Actions → Shelf changes → Review a visit**. The opening pictures are the endpoints of the [Berry A → B transfer](can.md), with independent matching readings by Astra in Codex and the calibrated local rule. Get a fresh shelf photo. Choose a slot or say you cannot tell. The app only then reveals the stored Astra answer. The two readers in this step are you and Astra.

**In Verify a move**, choose **Slot B → Simulate a reported move**. At 09:15 the report is in. The verified count is still zero. Choose **Check the result → Slot A**. A later photo of the same cooler now supports the expected placement. Reopen the 09:11 view and check the decision history. These are scripted times, new synthetic views and a simulated report. Sightline cannot tell who acted, whether this is the very same can or what happened outside the pictures.

| Alternate history | What happens | Verified corrections |
| --- | --- | ---: |
| Verify a move | B before work, A afterwards, matching plan and location | 1 |
| A new shelf plan | At 09:05 revision 8 allows both slots. Withdraw the visit. | 0 |
| Before staff arrive | The first inspection already shows A. | 0 |
| Blocked by a sign | The letters are visible, the can is hidden. Request a second angle. | 0 until the later check passes |
| A disputed move | The later picture still shows B. | 0 |
| A similar cooler | Another location returned the picture. | 0 |
| Plan changes after work | A different revision takes effect while the check is pending. Review under the new plan. | 0 |
| Missing effective time | A new revision has no start time. Do not guess which plan applies. | 0 |

All eight alternatives reuse **one original incident**. They cannot be summed as eight trials. The first and last photos alone could have been reproduced by reversing the earlier sequence. Instead [five new renders](../tools/scene/revisit/README.md) use two additional camera positions and one physical obstruction. Both rendering passes reproduced all five file hashes. In [five isolated readings](inspection-readings.json), GPT-6.3 Astra identified both openings in each clear picture and marked both unknown behind the sign. The model did not see the plan or earlier answers. The [protocol](inspection-protocol.md) describes the exact prompt and limitations. The rendered examples were designed for this exercise. They do not estimate accuracy in a store.

## What survives a restart

* In the **installed app**, each step appends a command to a separate SQLite journal. A restart begins another attempt and retains the earlier history. The service recomputes what is allowed from the pinned evidence, applicable revision, location, times and recorded actions. It rejects a changed branch revision with HTTP 409. An identical immediate retry is safe. Reloading restores the current attempt. The table contains only example identifiers, the release binding, step number, fixed action and save time.
* In the **offline file and static site**, navigation keeps practice steps in memory for this page. Reloading clears them. Use **Save JSON** and **Resume**. A new file can come from either build. The replay validates the exact exported structure, release and step sequence, recomputes every outcome and previews the branch before replacing the current attempt. This check detects inconsistent records. Anyone can construct a consistent simulated history. It does not authenticate a staff member or a real event.
* The export contains the original readings, plan schedule, simulated times, reviewer actions and content hashes. It contains no images, personal fields or credentials. It never changes observed attention, survey records or actual task systems. The [portable cases](inspection-cases.json) are generated from the [same policy](../sightline/inspection/policy.py) used by the API. Both the raw media and the compiled cases are checked in the release audit.

## Reproduce and try to break it

Use the [project environment](reproduction.md). No model, private session or external service is needed for the replay.

```sh
python -m scripts.inspection_study
python -B tools/scene/revisit/run.py verify
python -m pytest -q tests/test_inspection.py
pnpm exec vitest run ui/inspections.test.ts
pnpm build
pnpm exec playwright test e2e/inspection.spec.ts
```

The tests enumerate the legal histories, then try mismatched clocks, duplicate photos, inconsistent plans, fabricated results, simultaneous reviews, a missing entry, a database restart and altered image bytes. The browser suite also runs the offline variant under `python -m scripts.verify`. To reconstruct the five anonymous PNGs and prompts, use `python -m scripts.inspection_study --stage`. Source images, camera details and checksums are in the [render manifest](../demo/revisit/manifest.json).

## What would change the decision?

In a real pilot, compare the same shelf windows with and without the extra plan and photo check. Record verified corrections per ten visits, missed mismatches and total minutes spent, including failed photo requests. Randomly audit withdrawals with a reviewer who did not see the model’s suggestion. Compare against a local image rule. [The colour rule](can.md) already answered every rendered placement case. Keep the extra step only if it saves work without increasing missed problems. Independent location and capture provenance are necessary. A matching filename, digest or [shelf arrangement](fixtures.md) alone cannot establish a place or time.
