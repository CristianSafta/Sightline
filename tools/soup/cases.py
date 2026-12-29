"""Fixed, disjoint frames for the real tabletop product-location study."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import zipfile
from collections import Counter

from tools.soup.source import CACHE, CAN, INDEX, ROOT, Segments, fetch, need

PLAN = "3dce58ef4dadeaecf325510be03d5c3c1a2b304ff232546cac6393c12abf8db3"
REF_SHA = "70afc9badb33da56154bc4afe2c95df8b78b540ed775647792871b46510307f0"
SCENES = {
    CAN: 1420,
    CAN + "_008_pudding_box_easy": 1181,
    CAN + "_008_pudding_box_hard": 1587,
    "006_mustard_bottle": 1816,
    "006_mustard_bottle_010_potted_meat_can_" + CAN: 1366,
    "006_mustard_bottle_010_potted_meat_can_easy": 1342,
    "006_mustard_bottle_010_potted_meat_can_hard": 1769,
    "008_pudding_box": 1316,
    "010_potted_meat_can": 1419,
    "021_bleach_cleanser": 1561,
    "021_bleach_cleanser_" + CAN + "_008_pudding_box": 1537,
}
BASE = "YCBMultiTrack-Real/"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def cue(root=ROOT):
    data = (root / "docs/recovery-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    need(sha(data) == PLAN, "Different test plan")
    lines = [s[2:] for s in data.decode().splitlines() if s.startswith("> ")]
    need(len(lines) == 2, "Prompt missing")
    return ("\n\n".join(lines) + "\n").encode("ascii")


def cases(subset):
    if subset == "solo":
        return [(CAN, round(j * 1419 / 16)) for j in range(1, 17)]
    need(subset == "held", "Unknown set")
    rng = random.Random(2635477)
    rows = []
    for scene, n in sorted(SCENES.items()):
        if scene == CAN:
            continue
        k = 12 if CAN in scene else 8
        rows.extend((scene, rng.randrange(j * n // k, (j + 1) * n // k)) for j in range(k))
    need(len(set(rows)) == 96, "Incorrect cases")
    return rows


def sequence(subset):
    rows = cases(subset)
    random.Random(2635478 if subset == "held" else 2635479).shuffle(rows)
    return rows


def token(prompt, query_sha):
    return sha(prompt + bytes.fromhex(REF_SHA) + bytes.fromhex(query_sha))[:12]


def frame(scene, n):
    return f"{BASE}{scene}/rgb/{n:06}.png"


def keep(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        need(path.read_bytes() == data, "Existing input differs")
        return
    with path.open("xb") as out:
        out.write(data)


class Selection(Segments):
    """Use member ranges for widely separated queries instead of whole videos."""

    window = None

    def select(self, start: int, end: int):
        path = self.root / "sparse" / f"{start}-{end}.bin"
        fetch(path, start, end)
        self.window = (start, end, path.read_bytes())

    def read(self, n=-1):
        if self.window is None or self.offset >= INDEX:
            return super().read(n)
        a, b, raw = self.window
        need(n >= 0 and a <= self.offset and self.offset + n <= b, "Requested member outside range")
        start = self.offset
        self.offset += n
        return raw[start - a : self.offset - a]


def directory(archive):
    infos = archive.infolist()
    counter = Counter(i.filename.split("/")[1] for i in infos if "/rgb/" in i.filename)
    need(dict(counter) == SCENES, "Publisher index mismatch")
    return {
        i.filename: (i.header_offset, j.header_offset) for i, j in zip(infos, infos[1:], strict=False)
    }


def prepare(subset, folder):
    fetch(CACHE / "index.zip", INDEX, INDEX + 14913021)
    prompt = cue()
    with Selection() as f, zipfile.ZipFile(f) as z:
        bounds = directory(z)

        def get(name):
            if subset == "held":
                f.select(*bounds[name])
            return z.read(name)

        reference = get(frame(CAN, 0))
        need(sha(reference) == REF_SHA, "Reference changed")
        deck = []
        for j, (scene, i) in enumerate(sequence(subset), 1):
            data = get(frame(scene, i))
            digest = sha(data)
            key = token(prompt, digest)
            need(key not in deck, "Repeated input")
            dest = folder / "images" / key
            keep(dest / "read.txt", prompt)
            keep(dest / "1.png", reference)
            keep(dest / "2.png", data)
            deck.append(key)
            print(j, key, flush=True)
    keep(folder / "order.json", (json.dumps(deck) + "\n").encode())


def labels():
    with Selection() as f, zipfile.ZipFile(f) as z:
        bounds = directory(z)
        for scene in SCENES:
            if scene == CAN or CAN not in scene:
                continue
            keys = [
                key
                for key in bounds
                if key.startswith(BASE + scene + "/")
                and any(
                    part in key for part in ("/is_mask_visible/", "/is_obj_in_image_labels/", "/masks/")
                )
            ]
            f.select(bounds[keys[0]][0], bounds[keys[-1]][1])
            for key in keys:
                if "/" + CAN + "/" in key[len(BASE + scene) :] and (
                    key.endswith(".npy") or (scene, int(key.split("/")[-1][:-4])) in cases("held")
                ):
                    keep(CACHE / "truth" / key, z.read(key))
            print(scene, "validated", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("subset", choices=["solo", "held", "truth"])
    args = parser.parse_args()
    if args.subset == "truth":
        labels()
    else:
        prepare(args.subset, CACHE / args.subset / "trial")
