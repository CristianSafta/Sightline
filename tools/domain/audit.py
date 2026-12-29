"""Independent shelf, portal and camera correspondence checks on one synthetic bay."""

from __future__ import annotations

import argparse
import json
import subprocess
from hashlib import sha256
from pathlib import Path

import cv2 as cv
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
REPORT = "docs/domain-proof.json"
PROOF_SHA256 = "ae6ab8107727f46ac5d7f59a0c2c9b2687e454800ce0e5c15a2f0fb5e96dac90"
PNP = "f9b27235d6a39ff8232ffb79d0bbf179f8e39085"
CALIBRATOR = "a38b91f1764a08ba1ec43fd01fd6a73043af4645"
CACTUS = "ada5deaa13f93bcfbe7e6c0d3dc1ed1ff1e793b3"
CV_FROM_GL = np.diag([1.0, -1.0, -1.0, 1.0])

# Specify both sides of the correspondence independently in metres. Only the
# first two are full-width slot centres. The final witness is off the plane.
IDS = ("A1", "B1", "left", "right", "aisle")
SHELF = np.array(
    [
        [0.72, 0.57, 0.0],
        [0.72, 0.19, 0.0],
        [0.24, 0.57, 0.0],
        [1.20, 0.57, 0.0],
        [0.23, 0.43, 0.24],
    ]
)
DOMAIN = np.array(
    [
        [8.0, 1.61, 5.28],
        [8.0, 1.23, 5.28],
        [8.0, 1.61, 5.76],
        [8.0, 1.61, 4.80],
        [8.24, 1.47, 5.77],
    ]
)
DOMAIN_FROM_SHELF = np.array(
    [
        [0, 0, 1, 8.0],
        [0, 1, 0, 1.04],
        [-1, 0, 0, 6.0],
        [0, 0, 0, 1.0],
    ]
)
K = np.array([[1280 * 46.5 / 36, 0, 640], [0, 1280 * 46.5 / 36, 360], [0, 0, 1]])
WASM_FIELDS = ("position_m", "rotation_xyzw", "solver", "pixels", "projected_px")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def close(a, b, tolerance=1e-9):
    return np.shape(a) == np.shape(b) and np.allclose(a, b, rtol=0.0, atol=tolerance)


def transform(rotation, translation):
    result = np.eye(4)
    result[:3, :3] = rotation
    result[:3, 3] = translation
    return result


def apply(matrix, points):
    return points @ matrix[:3, :3].T + matrix[:3, 3]


def unit(v):
    return v / np.linalg.norm(v)


def camera_reference():
    # Synthetic Blender eye and aim expressed in shelf coordinates. No PnP
    # estimates enter this reference. Camera looks down its local negative Z.
    eye = np.array([2.04, 0.92, 2.485])
    aim = np.array([0.488, 0.335, -0.015])
    back = unit(eye - aim)
    right = unit(np.cross([0.0, 1.0, 0.0], back))
    return DOMAIN_FROM_SHELF @ transform(np.column_stack((right, np.cross(back, right), back)), eye)


def project(points, cv_from_world):
    require(np.all(apply(cv_from_world, points)[:, 2] > 0), "Control behind the camera")
    rvec = cv.Rodrigues(cv_from_world[:3, :3])[0]
    return cv.projectPoints(points, rvec, cv_from_world[:3, 3], K, None)[0].reshape(-1, 2)


def portal_fit(cv_from_domain):
    # The synthetic upright portal is independent of the shelf corner marks.
    # Match the square corner order and float32 inputs of Auki's Python solver.
    centre = np.array([0.35, 0.55, 0.04])
    domain_from_portal = DOMAIN_FROM_SHELF @ transform(np.eye(3), centre)
    corners = np.array([[-1, 1, 0], [1, 1, 0], [1, -1, 0], [-1, -1, 0]], dtype=np.float32) * 0.08
    pixels = project(corners, cv_from_domain @ domain_from_portal).astype(np.float32)
    ok, rv, t = cv.solvePnP(corners, pixels, K, None, flags=cv.SOLVEPNP_IPPE_SQUARE)
    require(ok, "Portal solve failed")
    cv_from_portal = transform(cv.Rodrigues(rv)[0], t.ravel())
    measured = domain_from_portal @ np.linalg.inv(cv_from_portal)
    return measured, {
        "size_m": 0.16,
        "shelf_m": centre.tolist(),
        "domain_m": domain_from_portal[:3, 3].round(6).tolist(),
        "pixels": pixels.tolist(),
    }


def camera_in_shelf(pose):
    x, y, z, w = pose["rotation_xyzw"]
    require(close(np.linalg.norm([x, y, z, w]), 1), "Non-unit camera orientation")
    skew = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return transform(np.eye(3) + 2 * (w * skew + skew @ skew), pose["position_m"])


def assess(record, pixels, truth, domain_from_cv, ideal):
    require(close(record["pixels"], pixels), "Wrong input corners")
    require(record["solver"] == "Iterative", "Unexpected PnP variant")
    gl_from_shelf = np.linalg.inv(camera_in_shelf(record))
    cv_from_shelf = CV_FROM_GL @ gl_from_shelf
    require(
        close(project(SHELF, cv_from_shelf), record["projected_px"], 1e-6), "Camera projection changed"
    )
    px = np.linalg.norm(record["projected_px"] - truth, axis=1)
    recovered = domain_from_cv @ cv_from_shelf
    wrong = domain_from_cv @ gl_from_shelf
    mm = np.linalg.norm(apply(recovered, SHELF) - DOMAIN, axis=1) * 1000
    failure = np.linalg.norm(apply(wrong, SHELF) - DOMAIN, axis=1) * 1000
    # A valid rotation alone cannot detect a missed change of camera basis.
    require(close(np.linalg.det(wrong), 1) and failure.min() > 5000, "Missing basis control failed")
    require(px.max() < (0.001 if ideal else 0.5), "Pixel check failed")
    require(mm.max() < (0.01 if ideal else 1.0), "Metric check failed")
    return {
        **{k: record[k] for k in WASM_FIELDS},
        "max_projection_error_px": round(float(px.max()), 7),
        "max_domain_error_mm": round(float(mm.max()), 5),
        "min_missing_conversion_error_mm": round(float(failure.min()), 5),
        "max_missing_conversion_error_mm": round(float(failure.max()), 5),
    }


def controls(root, captured):
    def read(path):
        return json.loads((root / path).read_bytes())

    version = read("spatial/version.json")
    module = sha256((root / "spatial/sightline_pose.wasm").read_bytes()).hexdigest()
    require(version["pnp_core_revision"] == PNP and module == version["sha256"], "Auki build changed")
    corners = {
        "ideal": read("demo/scene.json")["layout"]["corners"],
        "qr": read("docs/batch-results.json")["cases"][0]["layout"]["corners"],
    }
    require(close(apply(DOMAIN_FROM_SHELF, SHELF), DOMAIN), "Surveyed points do not agree")
    domain_from_gl = camera_reference()
    cv_from_domain = CV_FROM_GL @ np.linalg.inv(domain_from_gl)
    truth = project(DOMAIN, cv_from_domain)
    reflected = SHELF.copy()
    reflected[:, 2] *= -1
    flipped = project(apply(DOMAIN_FROM_SHELF, reflected), cv_from_domain)
    flip = np.linalg.norm(flipped - truth, axis=1)
    require(flip[:4].max() < 1e-8 and flip[4] > 150, "Depth witness failed")
    fitted, portal = portal_fit(cv_from_domain)
    return {
        "schema": "sightline-domain-proof/1",
        "synthetic": True,
        "source": {"pnp": PNP, "calibrator": CALIBRATOR, "cactus": CACTUS, "wasm_sha256": module},
        "width_m": 1.44,
        "height_m": 0.76,
        "image_px": [1280, 720],
        "domain_from_shelf": DOMAIN_FROM_SHELF.tolist(),
        "camera_domain_m": domain_from_gl[:3, 3].round(6).tolist(),
        "portal": portal,
        "points": [
            dict(
                id=key,
                shelf_m=SHELF[i].tolist(),
                domain_m=DOMAIN[i].tolist(),
                truth_px=truth[i].round(7).tolist(),
                flipped_px=flipped[i].round(7).tolist(),
                flip_error_px=round(float(flip[i]), 7),
            )
            for i, key in enumerate(IDS)
        ],
        "runs": {
            key: assess(captured[key], np.array(marks) * [1280, 720], truth, fitted, key == "ideal")
            for key, marks in corners.items()
        },
    }


def capture(root):
    output = subprocess.run(
        ["node", "tools/domain/solve.mjs"],
        cwd=root,
        input=json.dumps(SHELF.tolist()),
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    return json.loads(output.stdout)


def encode(report):
    return (json.dumps(report, allow_nan=False, indent=2) + "\n").encode()


def equivalent(actual, expected, field=""):
    """Tolerate last-digit differences from OpenCV and the host math library."""
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            equivalent(actual[k], v, k) for k, v in expected.items()
        )
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(
            equivalent(a, b, field) for a, b in zip(actual, expected, strict=True)
        )
    if isinstance(expected, float):
        # 0.0001 mm or one millionth of a pixel. Camera parameters are stricter.
        tolerance = (
            1e-4 if field.endswith("_mm") else 1e-9 if field in ("position_m", "rotation_xyzw") else 1e-6
        )
        return abs(actual - expected) <= tolerance
    return actual == expected


def verify(root=ROOT, *, rerun=False):
    raw = (root / REPORT).read_bytes().replace(b"\r\n", b"\n")
    require(sha256(raw).hexdigest() == PROOF_SHA256, "Domain proof changed")
    saved = json.loads(raw)
    generated = controls(root, capture(root) if rerun else saved["runs"])
    require(equivalent(generated, saved), "Different domain fit")
    return saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rerun", action="store_true", help="Rerun the application WASM solver in Node."
    )
    parser.add_argument("--write", action="store_true", help="Create an initial proof in a clean tree.")
    args = parser.parse_args()
    if args.write:
        data = encode(controls(ROOT, capture(ROOT)))
        with (ROOT / REPORT).open("xb") as output:
            output.write(data)
        print(sha256(data).hexdigest())
        return
    report = verify(rerun=args.rerun)
    for key, run in report["runs"].items():
        print(key, {k: v for k, v in run.items() if "error" in k})
    print("Aisle witness displacement in pixels", report["points"][-1]["flip_error_px"])


if __name__ == "__main__":
    main()
