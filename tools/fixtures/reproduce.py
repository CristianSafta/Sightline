"""Recreate anonymous measurements from the twelve user-supplied JPG/XML pairs."""

import hashlib
import xml.etree.ElementTree as ET

import cv2
import numpy as np

from .report import VIEWS, annotated_rows, require


def originals(folder, manifest):
    """Verify every whole file before parsing. Leave unrelated files alone."""
    files = {}
    for view in VIEWS:
        spec = manifest["inputs"][view]
        files[view] = {}
        for ext in ("jpg", "xml"):
            try:
                raw = (folder / f"{spec['stem']}.{ext}").read_bytes()
            except OSError:
                raise ValueError(f"Cannot read {view} {ext}") from None
            require(
                hashlib.sha256(raw).hexdigest() == spec[ext + "_sha256"],
                f"Changed original {view} {ext}",
            )
            files[view][ext] = raw
    return files


def valid_suffix(value):
    if len(value) not in (8, 12, 13, 14) or not value.isascii() or not value.isdecimal():
        return False
    total = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(reversed(value)))
    return total % 10 == 0


def annotation_rows(raw, manifest, view):
    root = ET.fromstring(raw)
    w, h = manifest["size"]
    require([int(root.findtext("size/" + d)) for d in ("width", "height")] == [w, h], "Wrong XML size")
    boxes = []
    for obj in root.findall("object"):
        x, y, r, b = [int(obj.findtext("bndbox/" + f)) for f in ("xmin", "ymin", "xmax", "ymax")]
        require(0 <= x < r <= w and 0 <= y < b <= h, "Bad XML box")
        boxes.append((x + r, y + b, obj.findtext("name"), r, b))
    boxes.sort(key=lambda item: item[1])
    for row in annotated_rows(manifest, view):
        count = len(row)
        yield from zip(row, sorted(boxes[:count]), strict=True)
        boxes = boxes[count:]
    require(not boxes, "Too many XML boxes")


def sticker(jpeg, size, anchor, seen):
    """Only compare readings locally. Don't store, log, hash or follow them."""
    image = cv2.imdecode(jpeg, cv2.IMREAD_GRAYSCALE)
    require(image.shape == tuple(reversed(size)), "Wrong original dimensions")
    x, y = anchor
    # Frozen exploratory search windows relative to the XML box for selection 24.
    for half, delta in ((280, 65), (120, 95), (120, 250), (120, 165)):
        square = image[y + delta - half : y + delta + half, x - half : x + half]
        value = cv2.QRCodeDetector().detectAndDecode(square)[0]
        if value:
            if value not in seen:
                seen.append(value)
            return chr(65 + seen.index(value))
    return None


def read_views(files, manifest):
    labels, names, suffixes, views = {}, {}, {}, {}
    seen = []
    try:
        for view in VIEWS:
            boxes = []
            anchor = None
            for slot, (x2, y2, name, r, b) in annotation_rows(files[view]["xml"], manifest, view):
                if slot == 24:
                    anchor = (r, b)
                if name not in names:
                    alias = names[name] = f"P{len(names) + 1:02}"
                    tail = name.rsplit("_", 1)[1]
                    suffix = suffixes.setdefault(tail, f"S{len(suffixes) + 1:02}")
                    labels[alias] = dict(suffix=suffix, valid=valid_suffix(tail))
                boxes.append([x2, y2, names[name]])
            require(anchor is not None, "Missing selection 24")
            jpeg = np.frombuffer(files[view]["jpg"], np.uint8)
            group = sticker(jpeg, manifest["size"], anchor, seen)
            views[view] = dict(sticker=group, boxes2=boxes)
    finally:
        seen.clear()
    return dict(labels=labels, views=views)


def features(jpeg):
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_REDUCED_GRAYSCALE_2)
    sift = cv2.SIFT_create(nfeatures=13000, contrastThreshold=0.035)
    points, descriptors = sift.detectAndCompute(image, None)
    return np.float32([p.pt for p in points]) * 2, descriptors


def rails(points, manifest):
    width = manifest["size"][0]
    x1, y1, x2, y2, radius = (np.float64(manifest["rail_marks"]) * width / manifest["rail_mark_width"]).T
    x, y = points[:, 0, None], points[:, 1, None]
    dy = y - y1 - (x - x1) / (x2 - x1) * (y2 - y1)
    inside = (x > x1) & (x < x2) & (abs(dy) < radius)
    return np.where(inside.any(1), np.argmax(inside, axis=1), -1)


def register(files, manifest):
    """Fit V01-to-view homographies from the rail bands. No XML or grouping inputs."""
    cv2.setNumThreads(2)
    cv2.setRNGSeed(6289)
    source, descriptors = features(files["V01"]["jpg"])
    mask = rails(source, manifest) >= 0
    source, descriptors = source[mask], descriptors[mask]
    matrices = {"V01": np.eye(3).tolist()}
    for view in VIEWS[1:]:
        points, target = features(files[view]["jpg"])
        matcher = cv2.FlannBasedMatcher(dict(algorithm=1, trees=6), dict(checks=80))
        good = [
            a for a, b in matcher.knnMatch(descriptors, target, k=2) if a.distance < 0.78 * b.distance
        ]
        x = np.float32([source[m.queryIdx] for m in good])
        y = np.float32([points[m.trainIdx] for m in good])
        matrix, flags = cv2.findHomography(x, y, cv2.RANSAC, 15, maxIters=10000, confidence=0.9995)
        require(matrix is not None, "Rail fit failed")
        rows = rails(x[flags[:, 0].astype(bool)], manifest)
        require(len(set(rows)) == len(manifest["rail_marks"]), "Missing rail inlier")
        matrices[view] = matrix.tolist()
    return matrices


def reproduce(folder, manifest):
    files = originals(folder, manifest)
    measurements = read_views(files, manifest)
    for view, matrix in register(files, manifest).items():
        measurements["views"][view]["H"] = matrix
    return measurements
