"""Read the 13 rigid bodies and locate stable observations relative to moving fixture frames."""

import csv
from dataclasses import dataclass
from xml.etree import ElementTree

import numpy as np

from scripts.delayed_check import FIXTURES
from scripts.mogaze_check import require
from tools.head_control.study import norm, rotations
from tools.mogaze.study import OBJECTS

WIDTH = 30
N = len(OBJECTS)
INDICES = np.arange(N)
TYPES = np.array([name.split("_")[0] for name in OBJECTS])


def geometry(path):
    bodies = {body.get("name"): body for body in ElementTree.parse(path).findall("body")}
    require({k for k, v in bodies.items() if v.get("placeable") == "True"} == set(FIXTURES), "Fixtures")
    ids = {k: f"bodies/body {int(bodies[k].get('id')):02}" for k in (*OBJECTS, *FIXTURES)}
    boxes = []
    for name, number in zip(FIXTURES, (1, 5, 4), strict=True):
        planes = bodies[name].findall("collision_shapes/box[plane='True']")
        require(len(planes) == number, "Fixture plane count")
        for plane in planes:
            pose = np.fromstring(plane.findtext("pose", "0 0 0 0 0 0 1"), sep=" ")
            size = np.fromstring(plane.findtext("size"), sep=" ")
            require(
                np.array_equal(pose[[0, 1, 3, 4, 5, 6]], [0, 0, 0, 0, 0, 1])
                and size.shape == (3,)
                and (size > 0).all(),
                "Unsupported fixture geometry",
            )
            boxes.append((FIXTURES.index(name), size[0] / 2, size[1] / 2, pose[2] + size[2] / 2))
    return ids, np.array(boxes)


def locate(medians, boxes, margin):
    """Each column of medians is the same point expressed in a different fixture's axes."""
    owner = boxes[:, 0].astype(int)
    local = medians[:, owner]
    inside = (abs(local[:, :, :2]) <= boxes[None, :, 1:3] + margin).all(axis=2)
    height = local[:, :, 2] - boxes[:, 3]
    fits = inside & (height >= -0.05) & (height <= 0.25)
    by_fixture = np.stack([fits[:, owner == f].any(axis=1) for f in range(len(FIXTURES))], axis=1)
    return np.where(by_fixture.sum(axis=1) == 1, by_fixture.argmax(axis=1), -1)


@dataclass
class Window:
    moving: np.ndarray
    spread: np.ndarray
    local: np.ndarray
    median: np.ndarray
    boxes: np.ndarray

    def stable(self, limit):
        return ~self.moving & (self.spread <= limit)

    def fixtures(self, margin):
        return locate(self.median, self.boxes, margin)

    def entered(self, fixture, spot, radius):
        return (norm(self.local[:, :, fixture] - spot) <= radius).any(axis=0)


@dataclass
class Scene:
    objects: np.ndarray
    fixtures: np.ndarray
    boxes: np.ndarray
    moving: np.ndarray
    starts: np.ndarray
    ends: np.ndarray
    labels: np.ndarray
    stamps: np.ndarray
    tasks: np.ndarray

    def window(self, first):
        """Return a complete window or decline it. Never clip indices or wrap across files."""
        if first < 0 or first + WIDTH > len(self.objects):
            return None
        section = slice(first, first + WIDTH)
        world, poses = self.objects[section], self.fixtures[section]
        spread = norm(world - np.median(world, axis=0)).max(axis=0)
        rotation = rotations(poses[:, :, 3:].reshape(-1, 4)).reshape(WIDTH, len(FIXTURES), 3, 3)
        offset = world[:, :, None] - poses[:, None, :, :3]
        # Row-vector convention here. offset @ R is equivalent to R.T @ column_offset.
        local = np.einsum("tofi,tfij->tofj", offset, rotation)
        return Window(
            self.moving[section].any(axis=0), spread, local, np.median(local, axis=0), self.boxes
        )


def load(folder, name, ids, boxes):
    import h5py

    with h5py.File(folder / f"{name}_object_data.hdf5", "r") as file:
        n = len(file[ids["table"]])

        def pose(key):
            data = file[ids[key]][:]
            require(
                data.shape == (n, 7)
                and np.isfinite(data).all()
                and (abs(norm(data[:, 3:]) - 1) <= 0.01).all(),
                "Invalid pose stream",
            )
            return data

        objects = np.stack([pose(k)[:, :3].copy() for k in OBJECTS], axis=1)
        fixtures = np.stack([pose(k) for k in FIXTURES], axis=1)

    with (folder / f"{name}_instructions.csv").open(newline="") as file:
        rows = list(csv.reader(file))
    stamps = np.array([int(t) for t, _, _ in rows])
    # IDs 13 and 15 both specify cups on the large shelf. Clearing has no named destination.
    tasks = np.array([int(i) for _, i, _ in rows])
    require(np.isin(tasks, np.arange(17)).all(), "Unexpected instruction")
    goals = np.select([tasks < 4, tasks == 4, tasks <= 6], [0, -1, 2], default=1)
    with h5py.File(folder / f"{name}_segmentations.hdf5", "r") as file:
        rows = file["segments"][:]
    moves = rows[rows["label"] != b"null"]
    labels = np.array([OBJECTS.index(obj) for obj in moves["label"].astype(str)])
    starts, ends = moves["start"], moves["end"]
    require(
        len(stamps)
        and 0 <= stamps[0] <= starts[0]
        and stamps[-1] < n
        and (np.diff(stamps) > 0).all()
        and (starts <= ends).all()
        and (starts[1:] > ends[:-1]).all()
        and ends[-1] < n,
        "Invalid recording clock",
    )
    moving = np.zeros((n, N), bool)
    for s, e, obj in zip(starts, ends, labels, strict=True):
        moving[s : e + 1, obj] = True
    return Scene(objects, fixtures, boxes, moving, starts, ends, labels, stamps, goals)
