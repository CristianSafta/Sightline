"""Read a rendered local label at a known synthetic portal and score five fixed points."""

from __future__ import annotations

import argparse
import json
import subprocess
from collections import Counter
from hashlib import sha256
from statistics import median

import cv2 as cv
import numpy as np

from scripts.markers import pattern
from tools.domain import audit
from tools.domain.audit import ROOT, apply, require, transform

REPORT = "docs/domain-scan.json"
PROTOCOL = "56fbff2d0eea8083824bfbb1ee3870db9d25597e9f7274e3fbdc2798aef02f5f"
FIRST = "b60d7882456ffc124146ab34e5da4088e0866b2e5bc2dfbdb7608ef29f27eb0d"
LOCK = "b3672f90c09756c5c0bf1615b98324115781e0da8baa8f4067c498798696ace7"
SIZES = (80, 126, 160, 240)
PHASES = [(x / 4, y / 4) for y in range(4) for x in range(4)]
CONTROLS = ("blank", "other", "twice")
PORTAL = audit.DOMAIN_FROM_SHELF @ transform(np.eye(3), [0.35, 0.55, 0.04])
CV_FROM_PORTAL = audit.CV_FROM_GL @ np.linalg.inv(audit.camera_reference()) @ PORTAL
PLANE = audit.K @ CV_FROM_PORTAL[:3, [0, 1, 3]]


def square(side_mm):
    return np.array([[-1, 1, 0], [1, 1, 0], [1, -1, 0], [-1, -1, 0]]) * (side_mm / 2000)


def render(side_mm, label="TL"):
    """Compute the full subpixel raster once. Quarter-pixel shifts advance by two samples."""
    modules = pattern(label)
    require(modules.shape == (29, 29), "Unexpected quiet zone")
    edges = audit.project(square(side_mm) * (29 / 21), CV_FROM_PORTAL)
    x0, y0 = np.floor(edges.min(axis=0)).astype(int) - 2
    x1, y1 = np.ceil(edges.max(axis=0)).astype(int) + 2
    require(0 < x0 < x1 < 1280 and 0 < y0 < y1 < 720, "Card clipped")
    # Additional guard samples on left and top let us shift the optical centre.
    x = x0 + (np.arange(-6, 8 * (x1 - x0)) + 0.5) / 8
    y = y0 + (np.arange(-6, 8 * (y1 - y0))[:, None] + 0.5) / 8

    def linear(a, b, c):
        return a * x + b * y + c

    u, v, d = (linear(*row) for row in np.linalg.inv(PLANE))
    factor = 21_000 / (d * side_mm)
    col = np.floor(14.5 + u * factor).astype(int)
    row = np.floor(14.5 - v * factor).astype(int)
    inside = (col >= 0) & (col < 29) & (row >= 0) & (row < 29)
    samples = np.full(row.shape, 128, np.uint8)
    samples[inside] = modules[row[inside], col[inside]]
    for dx, dy in PHASES:
        i, j = 6 - int(dy * 8), 6 - int(dx * 8)
        patch = samples[i : i + 8 * (y1 - y0), j : j + 8 * (x1 - x0)]
        values = patch.reshape(y1 - y0, 8, x1 - x0, 8).mean(axis=(1, 3))
        frame = np.full((720, 1280), 128, np.uint8)
        frame[y0:y1, x0:x1] = np.rint(values).astype(np.uint8)
        yield frame


def frames():
    for size in SIZES:
        yield from render(size)
    yield np.full((720, 1280), 128, np.uint8)
    yield next(render(160, "BR"))
    twice = next(render(160))
    twice[:, 800:980] = twice[:, 470:650]
    yield twice


def scan(root):
    raw = b"".join(frame.tobytes() for frame in frames())
    run = subprocess.run(
        ["node", "tools/domain/portal.mjs"],
        input=raw,
        cwd=root,
        capture_output=True,
        check=True,
        timeout=100,
    )
    result = json.loads(run.stdout)
    require(sha256(raw).hexdigest() == result["gray_sha256"], "Scanner input mismatch")
    return result


def ordered(quad):
    if quad.shape != (4, 2) or not np.all((quad >= 0) & (quad <= [1280, 720])):
        return False
    tl, tr, br, bl = quad
    return bool(
        cv.isContourConvex(quad) and tl[0] < tr[0] and bl[0] < br[0] and tl[1] < bl[1] and tr[1] < br[1]
    )


def measure(size, phase, observation, cv_from_shelf):
    row = dict(
        size_mm=size,
        phase_px=list(phase),
        quad_px=None,
        max_corner_error_px=None,
        errors_mm=None,
        max_domain_error_mm=None,
    )
    if isinstance(observation, str):
        require(observation in ("duplicate", "missing", "wrong"), "Unrecognized detector outcome")
        return dict(**row, status=observation)
    pixels = np.array(observation, dtype=np.float32)
    row["quad_px"] = observation
    if not ordered(pixels):
        return dict(**row, status="geometry")
    intrinsics = audit.K.copy()
    intrinsics[:2, 2] += phase
    ok, rv, t = cv.solvePnP(
        square(size).astype(np.float32), pixels, intrinsics, None, flags=cv.SOLVEPNP_IPPE_SQUARE
    )
    if not ok:
        return dict(**row, status="solve")
    observed = transform(cv.Rodrigues(rv)[0], t.ravel())
    if not np.isfinite(observed).all() or np.min(apply(observed, square(size))[:, 2]) <= 0:
        return dict(**row, status="depth")
    domain_from_shelf = PORTAL @ np.linalg.inv(observed) @ cv_from_shelf
    errors = np.linalg.norm(apply(domain_from_shelf, audit.SHELF) - audit.DOMAIN, axis=1) * 1000
    ideal = audit.project(square(size), CV_FROM_PORTAL) + phase
    corner = np.linalg.norm(np.asarray(observation) - ideal, axis=1)
    row.update(
        status="ok",
        max_corner_error_px=round(float(corner.max()), 5),
        errors_mm=errors.round(5).tolist(),
        max_domain_error_mm=round(float(errors.max()), 5),
    )
    return row


def compile_report(root, data):
    doc = (root / "tools/domain/PORTAL.md").read_bytes().replace(b"\r\n", b"\n")
    protocol = doc.split(b"\n## Results\n", 1)[0]
    require(sha256(protocol).hexdigest() == PROTOCOL, "Single-label protocol changed")
    lab = root / "spatial/markers"
    scanner = sha256((lab / "sightline_marks_bg.wasm").read_bytes()).hexdigest()
    require(scanner == json.loads((lab / "version.json").read_bytes())["sha256"], "QR build mismatch")
    proof = audit.verify(root)
    qr = proof["runs"]["qr"]
    cv_from_shelf = audit.CV_FROM_GL @ np.linalg.inv(audit.camera_in_shelf(qr))
    results = iter(data["rows"])
    require(len(data["rows"]) == len(SIZES) * len(PHASES) + len(CONTROLS), "Incomplete scan")
    sizes = []
    nominal = None
    for size in SIZES:
        rows = [measure(size, phase, next(results), cv_from_shelf) for phase in PHASES]
        if size == 160:
            nominal = rows[0]
        scores = [r["max_domain_error_mm"] for r in rows if r["status"] == "ok"]
        misses = Counter(r["status"] for r in rows if r["status"] != "ok")
        sizes.append(
            dict(
                size_mm=size,
                attempted=len(rows),
                accepted=len(scores),
                failures=dict(misses),
                min_mm=min(scores, default=None),
                median_mm=round(median(scores), 5) if scores else None,
                max_mm=max(scores, default=None),
            )
        )
    controls = {
        name: measure(160, PHASES[0], next(results), cv_from_shelf)["status"] for name in CONTROLS
    }
    require("ok" not in controls.values(), "False acceptance on negative control")
    return dict(
        schema="sightline-domain-scan/1",
        synthetic=True,
        protocol_sha256=PROTOCOL,
        scanner_sha256=scanner,
        proof_sha256=audit.PROOF_SHA256,
        baseline_mm=qr["max_domain_error_mm"],
        nominal=nominal,
        sizes=sizes,
        controls=controls,
        scan=data,
    )


def branches(record, cv_from_shelf):
    """Examine both poses only after scoring the original single-answer call."""
    corners = square(record["size_mm"]).astype(np.float32)
    pixels = np.array(record["quad_px"], dtype=np.float32)
    phase = record["phase_px"]
    intrinsics = audit.K.copy()
    intrinsics[:2, 2] += phase
    n, rotations, translations, _ = cv.solvePnPGeneric(
        corners, pixels, intrinsics, None, flags=cv.SOLVEPNP_IPPE_SQUARE
    )
    require(n == 2, "Expected two IPPE poses")
    poses = []
    for rv, t in zip(rotations, translations, strict=True):
        fitted = cv.projectPoints(corners, rv, t, intrinsics, None)[0].reshape(-1, 2)
        residual = fitted.astype(float) - pixels
        rms = np.sqrt(np.mean(np.sum(residual**2, axis=1)))
        observed = transform(cv.Rodrigues(rv)[0], t.ravel())
        require(np.all(apply(observed, corners)[:, 2] > 0), "Alternative behind camera")
        matrix = PORTAL @ np.linalg.inv(observed) @ cv_from_shelf
        mapped = apply(matrix, audit.SHELF)
        inverse = apply(np.linalg.inv(matrix), audit.DOMAIN)
        errors = np.linalg.norm(mapped - audit.DOMAIN, axis=1) * 1000
        poses.append(
            dict(
                rms_px=round(float(rms), 6),
                projected_px=fitted.tolist(),
                domain_from_shelf=matrix.round(12).tolist(),
                domain_points_m=mapped.round(9).tolist(),
                shelf_points_m=inverse.round(9).tolist(),
                errors_mm=errors.round(5).tolist(),
                max_domain_error_mm=round(float(errors.max()), 5),
            )
        )
    selected, other = poses
    require(audit.close(selected["errors_mm"], record["errors_mm"], 1e-4), "Different primary pose")
    truth = audit.project(square(record["size_mm"]), CV_FROM_PORTAL) + phase
    return dict(
        size_mm=record["size_mm"],
        phase_px=phase,
        quad_px=record["quad_px"],
        truth_px=truth.round(8).tolist(),
        max_corner_error_px=record["max_corner_error_px"],
        selected=selected,
        alternative=other,
    )


def diagnostics(root, report):
    qr = audit.verify(root)["runs"]["qr"]
    cv_from_shelf = audit.CV_FROM_GL @ np.linalg.inv(audit.camera_in_shelf(qr))
    outliers = []
    for i, observation in enumerate(report["scan"]["rows"][: len(SIZES) * len(PHASES)]):
        group, position = divmod(i, len(PHASES))
        record = measure(SIZES[group], PHASES[position], observation, cv_from_shelf)
        if record["status"] == "ok" and record["max_domain_error_mm"] > 1000:
            outliers.append(branches(record, cv_from_shelf))
    return dict(posthoc=True, threshold_mm=1000, outliers=outliers)


def encode(report):
    return (json.dumps(report, allow_nan=False, separators=(",", ":")) + "\n").encode()


def verify(root=ROOT, *, rerun=False):
    raw = (root / REPORT).read_bytes().replace(b"\r\n", b"\n")
    require(sha256(raw).hexdigest() == LOCK, "Portal scan changed")
    saved = json.loads(raw)
    initial = {k: v for k, v in saved.items() if k != "diagnostics"}
    require(sha256(encode(initial)).hexdigest() == FIRST, "Original readings changed")
    report = compile_report(root, scan(root) if rerun else saved["scan"])
    report["diagnostics"] = diagnostics(root, report)
    require(audit.equivalent(report, saved), "Portal replay differs")
    return saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rerun", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.write:
        report = compile_report(ROOT, scan(ROOT))
        report["diagnostics"] = diagnostics(ROOT, report)
        data = encode(report)
        with (ROOT / REPORT).open("xb") as f:
            f.write(data)
        print(sha256(data).hexdigest())
    else:
        report = verify(rerun=args.rerun)
    for key in ("nominal", "sizes", "controls"):
        print(key, report[key])


if __name__ == "__main__":
    main()
