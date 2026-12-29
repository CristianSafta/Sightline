# One bag leaves while another stays visible

In **Shopper → Evidence → Shelf scale**, start with the two pictures. At 8.0 and 11.9 seconds, a blue bag sits between a dark packet and a red tube. Press **Show the middle pictures**. At 10.0 seconds the shopper holds one blue bag clear of the shelf. Another remains in the slot. The separate scale reading falls by about the weight of one bag.

This is one deliberately selected example from a staged visit at the AiFi Nano Store. We looked at the footage and the scale trace before choosing the slot, frames and windows. We wanted to show why a reviewer would ask to see the movement. This example cannot estimate accuracy or establish a purchase, intent, identity or eye direction.

## Four readings

We gave four fresh GPT-6.3 Astra sessions in Codex the same [question](../tools/shelf_scale/readings.json). Each saw one packet of cropped, ordered pictures. The reader saw no scale data, timestamps, other replies or description of the event. Each first answer has two letters. The first describes visible handling and the second says whether a blue bag is visible at the end.

| Interval | Video time in seconds | First and last | All five | Change on plate 10 |
| --- | --- | --- | --- | --- |
| Visit | 8.0, 9.1, 9.6, 10.0, 11.9 | NY | OY | −111.101 g |
| Earlier | 2.0, 3.1, 3.6, 4.0, 5.9 | NY | NY | −0.241 g |

**N** means no handling is visible in the pictures provided. **O** means a bag visibly left the slot and the reader saw no return. **Y** means a blue bag is still visible. The earlier interval uses the same spacing at the same slot. A hand could enter and leave between samples in either interval. We made one reading for each packet and did not measure repeatability.

The app checks each of the five pictures against its recorded SHA-256 digest and decodes them before showing either answer. **Study data** exports the source hashes, prompt, responses, frame times, plate samples and median changes. The raw sensor files and complete video stay outside the release.

## What the scale checks

The published product table assigns Chex Mix Traditional, 110 g, to gondola 3, shelf 5, plate 10. The [CMU case list](https://github.com/AutoCheckout-CMU/AutoCheckout/blob/master/competition/TestCaseStartTime.json) gives 1587514313 for BASELINE-13. We use this whole second as a reference for labelling scale windows. The [original playback code](https://github.com/AutoCheckout-CMU/AutoCheckout/blob/master/TimeTravel.py#L55-L71) provides context for the time reference. We do not know the exact alignment with presentation times in this video file.

For each plate we take the median of 120 samples in each two-second window and subtract the earlier median from the later one. Window starts are inclusive, ends exclusive. We also sum the changes over all twelve plates on the shelf. A package can span plates. Sensor offsets can be negative. A change on any one plate alone cannot establish how many items moved.

| Comparison | Scale windows from case start | Plate 10 | Sum of median changes |
| --- | --- | --- | --- |
| Visit | 4–6 s and 10–12 s | 1,191.504 g to 1,080.403 g | −113.391 g |
| Earlier | 0–2 s and 4–6 s | The later window is shared with the visit | −0.723 g |

The large drop is around second 8 on this scale clock. The bag is visibly clear at second 10 on the video clock. We compare stable windows either side of the change. These readings support the broad interpretation of one removal. They cannot identify an exact frame. Substitutions, other items moving, restocking or a different product with a similar weight could give a similar reading.

## Reproduce

The [public report](shelf-scale.json) and ten crops are sufficient to recheck the arithmetic and the reading inputs. Run from the source folder with the project dependencies installed.

```sh
python -m scripts.shelf_scale_check
python -m pytest -q tests/test_shelf_scale.py
```

To rebuild from original observations, place the following unmodified files from the [Zenodo release](https://zenodo.org/records/4300738) together in a separate folder.

- `BASELINE-13-9.mp4`
- `BASELINE-13-nodepth-weight.csv`
- `BASELINE-13-nodepth-product.csv`

```sh
python -m tools.shelf_scale.study SOURCE_FOLDER
```

The script checks all three digests. It reads the exact video timestamps above at the original 2688 × 1520 resolution, takes a 960 × 540 crop starting at (1060, 0) and resizes it to 640 × 360 with Lanczos filtering. It compares the ten PNGs, prompts, archived replies and recomputed scale report to the shipped records. It performs no inference. Decoder and PNG encoder versions can affect exact bytes.

## Credit

João Diogo Falcão, Carlos Ruiz, Rahul S Hoskeri, Adeola Bannis, Shijia Pan, Hae Young Noh and Pei Zhang (2020). [Data Visualization of Weight Sensor and Event Detection of Aifi Store](https://doi.org/10.5281/zenodo.4300738). Zenodo. [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). Sightline cropped and resized the pictures, sampled and summarised the measurements and added annotations and model readings.
