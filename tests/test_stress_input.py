"""Check the frozen design and pixel operations using invented data, without photographs."""

from collections import Counter
from itertools import product

import numpy as np
import pytest
from PIL import Image

from tools.customer.trial import sha
from tools.referent import sample as original
from tools.referent import stress_input as stress


def invented_rows():
    # Match the four incomplete cells of the source table. Use unrelated names and pixels.
    short = {
        ("SiteB", "right", "1", 0): 4,
        ("SiteB", "left", "1", 0): 5,
        ("SiteH", "front", "1", 2): 4,
        ("SiteH", "left", "1", 2): 5,
    }
    rows = {}
    for site, view, gap, index in product(original.SITE, original.CAMERA, original.SPACE, range(3)):
        objects = (f"a{index}", f"b{index}")
        cells = list(product(("-1", *objects), objects))
        for head, label in cells[: short.get((site, view, gap, index), 6)]:
            rows[len(rows)] = dict(
                site=site,
                angle=view,
                proximity=gap,
                candidates="+".join(objects),
                head_target=head,
                label=label,
                face_x_min=320 / 448,
                face_x_max=364 / 448,
                face_y_min=144 / 448,
                face_y_max=184 / 448,
                option1_x=0.8,
                option1_y=0.85,
                option2_x=0.2,
                option2_y=0.85,
            )
    return rows


def test_new_complete_settings_and_balanced_assignments():
    rows = invented_rows()
    groups = original.settings(rows)
    old = {sid for k, _ in original.sample(groups) for sid in groups[k].values()}
    sample, pools = stress.build(rows)
    sessions = sample["settings"]
    ids = {i for p in pools.values() for i in (*p["ids"].values(), *p["refs"].values())}
    assert len(ids) == len(old) == 108 and ids.isdisjoint(old)
    assert sample == stress.build(dict(reversed(list(rows.items()))))[0]
    cells = [(s["site"], s["view"], str(s["spacing"])) for s in sessions.values()]
    assert cells == list(product(original.SITE, original.CAMERA, original.SPACE))
    assert sample["face_width_px"] == {"min": 44, "median": 44, "max": 44}
    right = [s["first"] for s in sessions.values()]
    heads = [s["head"] for s in sessions.values()]
    sides = [s["first"] == s["head"] for s in sessions.values()]
    assert heads.count("A") == 8
    assert sorted(Counter(zip(right, sides, strict=True)).values()) == [4, 4, 5, 5]
    for values in (right, sides):
        for i in range(3):
            for level in {cell[i] for cell in cells}:
                counts = Counter(v for v, c in zip(values, cells, strict=True) if c[i] == level)
                assert sorted(counts.values()) == ([4, 5] if i == 0 else [3, 3])
    for start in (0, 9):
        batch = list(sessions.values())[start : start + 9]
        names = [rows[next(iter(s["ids"].values()))]["candidates"] for s in batch]
        assert sorted(Counter(names).values()) == [3, 3, 3]
        assert stress.repeats(names) == 3
        for s in batch:
            assert set(s["ids"]) == {s["head"] + y for y in "AB"}
            assert len({rows[i]["head_target"] for i in s["ids"].values()}) == 1
            assert len({rows[i]["label"] for i in s["ids"].values()}) == 2


def test_outward_rounding_and_invalid_grid():
    boxes = [(13, 24, 41.2, 48), (16, 20.2, 40, 51.8)]
    rows = [dict(zip(original.FACE, (v / 448 for v in box), strict=True)) for box in boxes]
    assert stress.face_box(rows) == [12, 20, 44, 52]
    with pytest.raises(ValueError, match="block grid"):
        stress.reduce_detail(Image.new("RGB", (16, 16)), [0, 0, 15, 16], 2)


@pytest.mark.parametrize("step", [2, 4])
def test_integer_means_preserve_every_outside_pixel_and_protected_tile(step):
    data = np.random.default_rng(4).integers(0, 256, (16, 20, 3), dtype=np.uint8)
    data[4:8, 4:8] = (0, 254, 255)
    data[4:8:2, 4:8] = (1, 255, 255)
    img = Image.fromarray(data)
    actual = stress.reduce_detail(img, [4, 4, 16, 12], step, [[12, 8, 16, 12]])
    expected = data.copy()
    for y, x in product(range(4, 12, step), range(4, 16, step)):
        if x >= 12 and y >= 8:
            continue
        block = data[y : y + step, x : x + step]
        expected[y : y + step, x : x + step] = np.floor(block.mean(axis=(0, 1)) + 0.5)
    assert actual.getpixel((4, 4)) == (1, 255, 255)
    np.testing.assert_array_equal(np.asarray(actual), expected)
    np.testing.assert_array_equal(np.asarray(img), data)


def test_registered_solid_masks_and_protected_target():
    image = Image.new("RGB", (448, 448), (4, 12, 20))
    for key, (eyes, lower) in stress.masks().items():
        pair = dict(eyes=eyes, lower=lower, protected=stress.PROTECTED.get(key, []))
        assert (eyes[0] != lower[0]) == (key == "13")
        assert eyes[3] <= lower[1]
        assert image.crop(eyes).size == image.crop(lower).size
        for mode in ("eyes", "lower"):
            output = stress.transform(image, pair, mode)
            x, y, u, v = pair[mode]
            assert output.crop(pair[mode]).getextrema() == ((128, 128),) * 3
            assert np.count_nonzero(np.asarray(output)[:, :, 0] == 128) == (u - x) * (v - y)
            for region in pair["protected"]:
                assert output.crop(region).tobytes() == image.crop(region).tobytes()
    with pytest.raises(ValueError, match="protected"):
        stress.transform(
            image, dict(eyes=[332, 150, 360, 165], protected=stress.PROTECTED["13"]), "eyes"
        )


def test_every_case_has_the_same_original_prompt_in_five_unique_packets(monkeypatch):
    rows = invented_rows()

    def synthetic_images(source, sessions):
        pattern = np.indices((448, 448)).sum(axis=0).astype(np.uint8)
        result = {}
        for p in sessions.values():
            for sid in p["ids"].values():
                channels = [pattern, np.full_like(pattern, sid // 256), np.full_like(pattern, sid % 256)]
                result[sid] = Image.fromarray(np.stack(channels, axis=-1))
        return result

    monkeypatch.setattr(stress, "catalogue", lambda source: rows)
    monkeypatch.setattr(stress, "selected_images", synthetic_images)
    sample, records = stress.packets()
    assert len(records) == len({r["png"] for r in records.values()}) == 180
    assert stress.sequence(records) == stress.sequence(reversed(records))
    assert set(stress.sequence(records)) == set(records)
    assert set(stress.prompts().values()) == {original.prompts()["photo"]}
    expected = set()
    for key, s in sample["settings"].items():
        for case, sid in s["ids"].items():
            names = rows[sid]["candidates"].split("+")
            if s["first"] == "B":
                names.reverse()
            text = original.prompts()["photo"].format(A=names[0], B=names[1]).encode("ascii")
            expected.update((key + case, mode, sha(text)) for mode in stress.MODES)
    assert {(v["case"], v["mode"], v["text"]) for v in records.values()} == expected
