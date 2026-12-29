"""Right-hand frame and local controls for the calibrated 61 mm grip."""

import numpy as np
import reach as r
from mathutils import Matrix, Quaternion, Vector

FINGERS = tuple(f"R Finger{n}{suffix}" for n in range(5) for suffix in ("", "1", "2"))
GROUPS = ("R Hand", *FINGERS)


def hand_frame(reader):
    bind = {n: reader.base @ r.joint(reader, n).bone.head_local for n in GROUPS}
    root = bind["R Hand"]
    y = (sum((bind[f"R Finger{i}"] for i in range(1, 5)), Vector()) / 4 - root).normalized()
    radial = bind["R Finger1"] - bind["R Finger4"]
    x = y.cross(radial).normalized()
    z = x.cross(y)
    # +X points out of the back of the hand, +Y toward the knuckles,
    # +Z toward the thumb. The can is upright when local Z points up.
    local_to_bind = Matrix((x, y, z)).transposed().to_quaternion()
    return local_to_bind


def control(reader, basis, rotations):
    for name, matrix in zip(FINGERS, rotations, strict=True):
        q = matrix if isinstance(matrix, Quaternion) else Matrix(matrix).to_quaternion()
        reader.rotate(name, basis @ q @ basis.inverted())


def rx(a):
    c, s = np.cos(a), np.sin(a)
    return np.array(((1, 0, 0), (0, c, -s), (0, s, c)))


def ry(a):
    c, s = np.cos(a), np.sin(a)
    return np.array(((c, 0, s), (0, 1, 0), (-s, 0, c)))


def rz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array(((c, -s, 0), (s, c, 0), (0, 0, 1)))


def rotations(params):
    a = np.radians(params)
    return np.array(
        [
            rz(a[4]) @ ry(a[3]) @ rx(a[2]),
            rz(a[6]) @ rx(a[5]),
            rz(a[8]) @ rx(a[7]),
            *(rz(x) for x in a[9:]),
        ]
    )
