# Paired shelf recordings

Alap Kshirsagar, Raphael Fortuna, Zhiming Xie and Guy Hoffman, [Multi-sensor Dataset of Multiple Sequential Human-to-Human Object Handovers in Shelving and Un-shelving Tasks](https://doi.org/10.5281/zenodo.7895500), Zenodo, 6 May 2023. The [record](https://zenodo.org/api/records/7895500) identifies the license as [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The two pairs were fixed before playback. For each pair, select the ascending-stem `multiple_shelving.mp4` in both Kinect folders. The [file guide](https://zenodo.org/api/records/7895500/files/ReadMe.txt/content) identifies the first participant as giver and the second as receiver. P08 and P18 receive objects for shelving. The recordings show a lab task. They supply no verified object-to-row labels.

## Replay

From the repository root in the project Python environment, run

```sh
python -m tools.angles.source
python -m tools.angles.calibration
python -m pytest -q tools/angles/test_angles_source.py tools/angles/test_calibration.py
```

The first command needs only the Python standard library. It writes unchanged RGB MP4s and `downloads.json` under the ignored `.local/second-view/` directory. Cached copies must pass the same checks. The second command uses PyAV, NumPy and OpenCV to read just the first decoded frame of each pinned file. It writes `calibration.json` and four shelf-only PNGs. Black masks remove background and additional inner-edge strips from the previews. Keep the videos and previews private. Tests use synthetic inputs and run offline.

## Byte ranges

| ZIP stem | Camera | Inclusive starting byte | Inclusive ending byte | Member bytes | ZIP CRC32 |
| --- | --- | ---: | ---: | ---: | --- |
| P07_P08 | K1 | 161 | 64,677,557 | 64,677,397 | `89e712df` |
| P07_P08 | K2 | 2,290,752,051 | 2,365,269,211 | 74,517,161 | `cb68640e` |
| P17_P18 | K1 | 161 | 69,778,094 | 69,777,934 | `bfcada5b` |
| P17_P18 | K2 | 2,768,408,480 | 2,849,634,315 | 81,225,836 | `bb0d286b` |

The four members total **290,198,328 bytes**. For the initial acquisition, the ZIP central directories started at 4,268,171,702 and 5,206,395,514 respectively. The second uses ZIP64. Each selected local header matched its directory entry for filename, uncompressed storage, size and CRC32. Payloads start 76 bytes after the header offsets. [source.py](source.py) pins the payload ranges, source archive sizes, published archive MD5 values and SHA-256 digests computed after the member CRC checks. Whole archives were never retrieved or hashed.

The reader requires HTTP 206, the exact Content-Range including archive length, identity encoding, exact byte count, MP4 signature and both member digests. A full archive response fails before the body is read. Temporary files become available under the final names only after verification.

## Opening geometry

The two streams of P07_P08 report 4,162 frames each and those of P17_P18 report 4,546 each. All start at presentation timestamp zero with 1920 × 1080 pixels, no rotation and a nominal 30 fps. Timing checks here stop at the container metadata and first frame. Equal frame counts alone cannot establish frame-level synchronization.

The support corners in each opening frame agreed with the development pair P29_P30. [calibration.py](calibration.py) keeps those nominal polygons fixed and counts supports from the top. Coordinates are native pixels from the top left, with x increasing rightward and y downward.

| Camera | Shelf side | Row 1 pixels | Row 2 pixels | Row 3 pixels |
| --- | --- | ---: | ---: | ---: |
| K1 | Right | 8,618 | 15,022 | 11,553 |
| K2 | Left | 41,497 | 40,859 | 21,602 |

K2 has about 2.95 times as many pixels across these three selected patches. The footprints differ in perspective and physical extent. They support coarse row correspondence only. Camera-to-shelf distance in metres and horizontal slot correspondence are unknown.

At frame zero, there is a partial obstruction along K1 row 3 in both pairs and along K2 rows 2 and 3 in P17_P18. The preview strips exclude those edges in both pairs. The nominal polygons stay unchanged. Treat an obstructed opening patch as uncertain.
