"""Verify all five images, the two reused prefixes, and each reused action."""

from pathlib import Path

from tools.customer.films import inspect
from tools.customer.score import verify as readings
from tools.customer.trial import ROOT, SLOTS, TAILS, check, load, sha
from tools.scene.customer.audit import verify as geometry

MOVIES = "26fde98f1c6141cbfc6a359547ab05e5a4f6eb903103d15edd86b1410e2b12f2"


def verify(root: Path = ROOT):
    geometry(root)
    score = readings(root, verify_png=False)
    scene = load(root / "tools/scene/customer/audit.json")
    study = load(root / "docs/customer.json")
    for rel, pic in study["views"].items():
        _, section, index = rel.split("/")
        pose = scene["poses"][scene["order"][section][int(index.split(".")[0])]]
        check(pic["rgb"] == pose["rgb_sha256"], "Presentation differs from measured image")
        check(
            pic["hand"] == pose["hand_box"] and pic["head"] == pose["head_box"], "Changed body overlay"
        )
        for slot in SLOTS:
            check(pic["boxes"][slot] == pose["drinks"][slot]["box"], "Changed product overlay")
    path = root / "demo/customer/films.json"
    check(sha(path.read_bytes().replace(b"\r\n", b"\n")) == MOVIES, "Changed movie index")
    films = load(path)
    check(set(films) == {e["id"] for e in study["episodes"]}, "Clip list and test disagree")
    prefixes, endings = {}, {}
    for title, item in films.items():
        look, case = title.split("-")
        check(item["file"] == f"visit-{title}.mp4", "Unexpected path")
        data = (path.parent / item["file"]).read_bytes()
        check(sha(data) == item["sha256"], "Movie changed")
        inspect(data, prefixes, endings, look, case)
    check(
        prefixes["A"] != prefixes["B"] and set(endings) == set(TAILS),
        "Identical openings or missing ending",
    )
    check(len(set(map(tuple, endings.values()))) == 7, "Two endings are identical")
    return dict(
        clips=len(films),
        frames=168 * len(films),
        pictures=len(study["views"]),
        separate=score["unique"],
        joint=score["joint"]["all"],
    )


if __name__ == "__main__":
    print(verify())
