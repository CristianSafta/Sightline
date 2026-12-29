"""Export and check the staged can path. No tracker results enter this reference."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

if __package__:
    from . import motion
else:
    import motion

ROOT = Path(__file__).resolve().parents[3]
PATH_SHA256 = "70675c1e082b2b988bc1deefc397daa84b9f6660ce9f1a4027f7c0dcb80cb451"


def require(test, message):
    if not test:
        raise ValueError(message)


def digest(path):
    # Normalize text checkouts on both Windows and Unix.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def midpoint(box):
    x0, y0, x1, y1 = box
    return [round((x0 + x1) / 2, 3), round((y0 + y1) / 2, 3)]


def measured(row, card_front):
    projection = row["projection"]
    hits = projection["visible_can_samples"]
    total = projection["can_samples"]
    require(0 < hits <= total, "Invalid can ray counts")
    supports = {(): None, ("Seat A",): "A", ("Seat B",): "B"}
    contacts = tuple(row["can_shelf"])
    require(contacts in supports, "Unexpected can contact")
    _, y, z = row["can_m"]
    return dict(
        xy=midpoint(projection["body_box_px"]),
        visible=round(hits / total, 6),
        samples=[hits, total],
        seat=supports[contacts],
        clear=row["can_nearest_y_m"] > card_front,
        pull_mm=round(1000 * (y - motion.SEATED), 3),
        z_mm=round(1000 * z, 3),
    )


def build(folder, root=ROOT):
    films = load(root / "docs/can-films.json")
    scene = load(folder / "AB_checks.json")
    require(scene["route"] == "AB" and scene["source_size"] == list(motion.SIZE), "Wrong source")
    for name, key in (("ui", "anchors"), ("events", "events"), ("verification", "geometry")):
        require(load(folder / f"{name}.json") == films[key], f"Different {name} from delivered films")
    require([r["frame"] for r in scene["rows"]] == list(range(motion.LAST + 1)), "Wrong source order")
    data = dict(
        version=1,
        fps=motion.FPS,
        size=list(motion.SIZE),
        source="AB",
        sha256={
            "motion.py": digest(Path(motion.__file__)),
            "can-films.json": digest(root / "docs/can-films.json"),
            "AB_checks.json": digest(folder / "AB_checks.json"),
        },
        routes=load(folder / "frame_map.json"),
        frames=[measured(row, films["events"]["card_front_y_m"]) for row in scene["rows"]],
    )
    check(data, films)
    return data


def encode(data):
    # One line per source frame so changes are visible in a diff.
    rows = ",\n".join("    " + json.dumps(row, allow_nan=False) for row in data["frames"])
    header = {k: v for k, v in data.items() if k != "frames"}
    return (json.dumps(header, indent=2)[:-2] + ',\n  "frames": [\n' + rows + "\n  ]\n}\n").encode()


def project(pose):
    """Independently project the outside rings from shelf.container and the fixture camera."""
    # Height and radius in mm. Internal lid and tab vertices cannot expand the silhouette.
    profile = [
        (0, 25),
        (1, 27),
        (3, 28),
        (6, 30),
        (9, 30.5),
        (134, 30.5),
        (139, 29.8),
        (144, 27),
        (145, 27),
        (146, 28),
        (148, 28),
        (149, 26),
    ]
    z, r = np.repeat(profile, 40, axis=0).T / 1000
    angle = np.arange(len(z)) * (2 * np.pi / 40) + 0.25 + np.radians(pose["spin"])
    xyz = np.column_stack((r * np.cos(angle), r * np.sin(angle), z)) + pose["can"]
    camera = np.array([-1.36, 1.77, 1.83])
    forward = [0.52, 0.07, 1.410] - camera
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0, 0, 1])
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    q = (xyz - camera) @ np.array([right, down, forward]).T
    focal_px = motion.SIZE[0] * 62.5 / 36
    pixels = np.array(motion.SIZE) / 2 + focal_px * q[:, :2] / q[:, 2:]
    return (pixels.min(axis=0) + pixels.max(axis=0)) / 2, xyz[:, 1].min()


def check(data, films):
    require(
        data["version"] == 1
        and data["source"] == "AB"
        and data["fps"] == films["fps"] == motion.FPS
        and data["size"] == films["anchors"]["size"] == list(motion.SIZE)
        and len(data["frames"]) == films["frames"] == motion.LAST + 1,
        "Wrong source or clock",
    )
    require(data["routes"] == motion.routes(), "Wrong route mapping")
    frames = data["frames"]
    for i, row in enumerate(frames):
        pose = motion.sample(i)
        _, y, z = pose["can"]
        centre, nearest_y = project(pose)
        seat = None
        if y == motion.SEATED and z in motion.BASE_Z:
            seat = "AB"[motion.BASE_Z.index(z)]
        require(
            row["seat"] == seat
            and row["clear"] is bool(nearest_y > films["events"]["card_front_y_m"])
            and row["pull_mm"] == round(1000 * (y - motion.SEATED), 3)
            and row["z_mm"] == round(1000 * z, 3),
            f"Wrong physical state at frame {i}",
        )
        require(
            len(row["xy"]) == 2 and np.max(np.abs(centre - row["xy"])) < 0.006,
            f"Wrong projection at frame {i}",
        )
        hits, total = row["samples"]
        require(
            type(hits) is int
            and type(total) is int
            and 0 < hits <= total
            and row["visible"] == round(hits / total, 6),
            f"Wrong visibility at frame {i}",
        )
    for anchor in films["anchors"]["anchors"]:
        require(frames[anchor["index"]]["xy"] == midpoint(anchor["can_xyxy_px"]), "Different anchor")
    fractions = [row["visible"] for row in frames]
    require(
        [min(fractions), max(fractions)]
        == [round(v, 6) for v in films["geometry"]["can_visible_sample_fraction"]],
        "Different visibility range",
    )
    for route, indices in data["routes"].items():
        events = films["events"]["routes"][route]
        for name, test in (
            ("seat_a", lambda r: r["seat"] == "A"),
            ("seat_b", lambda r: r["seat"] == "B"),
            ("lifted_off_seat", lambda r: r["seat"] is None),
            ("clear_of_card_plane", lambda r: r["clear"]),
            ("at_full_pull", lambda r: r["pull_mm"] == 140),
        ):
            expected = [i for w in events[name] for i in range(w["first"], w["last"] + 1)]
            actual = [i for i, k in enumerate(indices) if test(frames[k])]
            require(actual == expected, f"Different event {route} {name}")


def verify(root=ROOT):
    """Validate the shipped reference and the exact four films, returning the checked path."""
    path = root / "docs/can-path.json"
    require(digest(path) == PATH_SHA256, "Different reference")
    data = load(path)
    manifest = root / "docs/can-films.json"
    require(digest(manifest) == data["sha256"]["can-films.json"], "Different film manifest")
    require(digest(Path(motion.__file__)) == data["sha256"]["motion.py"], "Different motion")
    films = load(manifest)
    check(data, films)
    for route in data["routes"]:
        movie = films["movies"][route]
        path = root / "demo/transfer" / f"route-{route}.mp4"
        with path.open("rb") as stream:
            sha = hashlib.file_digest(stream, "sha256").hexdigest()
        require(movie["file"] == path.name and sha == movie["sha256"], f"Different movie {route}")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, help="Rebuild from the transfer geometry check folder")
    args = parser.parse_args()
    if args.build:
        raw = encode(build(args.build))
        require(hashlib.sha256(raw).hexdigest() == PATH_SHA256, "Different measurements")
        (ROOT / "docs/can-path.json").write_bytes(raw)
    reference = verify()
    print(f"Verified {len(reference['frames'])} source frames and {len(reference['routes'])} films.")
