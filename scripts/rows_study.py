"""Recreate the paired two-row handoff described in docs/rows-protocol.md."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path

from scripts import survey_study
from scripts.archives import digest, fresh_inputs, latest_inputs
from sightline import photos
from sightline.contracts import AnalysisError, Layout
from sightline.demo import read_demo
from sightline.examples import SOURCES, picture_path, source_path
from sightline.photos import Photo, review

STUDY = "rows"
ROOT = Path(__file__).resolve().parents[1]


def coarse(layout: Layout) -> Layout:
    return Layout(head=layout.head, corners=layout.corners, rows=2, cols=1)


def marked(layout, jpeg):
    grid = coarse(layout)
    rgb = Photo(layout=grid, permission=True, image=base64.b64encode(jpeg).decode()).decode()
    check = photos._check(grid, photos._digest(rgb))
    prompt = review.prompt(grid, check).encode()
    png = base64.b64decode(photos._guide(rgb, grid))
    return grid, rgb, check, prompt, png


def synthetic_inputs(root=ROOT):
    for sid in SOURCES:
        source = root / "demo"
        _, clip, _, _ = read_demo(source_path(source, sid))
        for row in json.loads((source / "stills" / (sid + ".json")).read_bytes())["cases"]:
            jpeg = picture_path(source, sid, row["ms"]).read_bytes()
            if hashlib.sha256(jpeg).hexdigest() != row["jpeg_sha256"]:
                raise ValueError("Unexpected synthetic source.")
            layout = Layout.model_validate(clip.layout.model_dump() | {"head": row["head"]})
            yield sid, row, jpeg, layout


def sources():
    for _, _, jpeg, layout in synthetic_inputs():
        yield jpeg, layout
    for _, _, layout, _, _, jpeg, *_ in survey_study.files():
        yield jpeg, layout


def records(base):
    for i, (jpeg, layout) in enumerate(sources(), 1):
        grid, rgb, check, prompt, png = marked(layout, jpeg)
        name = f"p{i:02d}"
        yield base / name, jpeg, grid, rgb, check, prompt, png


def checksum(text: bytes) -> str:
    return hashlib.sha256(text.replace(b"\r\n", b"\n")).hexdigest()


def inputs(base, create=False):
    seen = set()
    for folder, jpeg, layout, rgb, check, prompt, png in records(base):
        if check in seen:
            raise ValueError("Unexpected duplicate input.")
        seen.add(check)
        if create:
            folder.mkdir()
            (folder / "guide.png").write_bytes(png)
            (folder / "task.txt").write_bytes(prompt)
        if (folder / "guide.png").read_bytes() != png or (folder / "task.txt").read_bytes() != prompt:
            raise ValueError("Inputs changed since preparation.")
        yield folder, jpeg, layout, rgb, check, prompt, png
    if len(seen) != 72:
        raise ValueError("Expected 72 unique inputs.")


def plan(base, create=False):
    hashes = hashlib.sha256()
    for _, jpeg, _, _, _, prompt, png in inputs(base, create):
        for data in (jpeg, png, prompt):
            hashes.update(hashlib.sha256(data).digest())
    return dict(
        inputs=hashes.hexdigest(),
        plan=checksum((ROOT / "docs/rows-protocol.md").read_bytes()),
        version=review.VERSION,
    )


def prepare():
    base = fresh_inputs(STUDY)
    record = plan(base, create=True)
    survey_study.save(base / "inputs.json", record)
    print(record)


def local():
    base = latest_inputs(STUDY)
    values = []
    versions = set()
    for _, _, layout, rgb, *_ in inputs(base):
        result = photos._gaze(rgb, layout)
        versions.add(result.version)
        values.append(result.zone)
    if len(versions) != 1 or "Intel GPU" not in next(iter(versions)):
        raise ValueError("Use the same prepared Intel backend as the six-cell study.")
    survey_study.save(base / "local.json", dict(version=versions.pop(), choices=values))
    print("Saved", len(values), "local calls.")


def collect():
    base = latest_inputs(STUDY)
    record = plan(base)
    if record != json.loads((base / "inputs.json").read_bytes()):
        raise ValueError("Changed plan or images.")
    choices = []
    replies = hashlib.sha256()
    for folder, _, layout, _, check, *_ in inputs(base):
        response = (folder / "answer.json").read_bytes()
        replies.update(hashlib.sha256(response).digest())
        try:
            raw = response.decode("utf-8-sig")
            review.parse(layout, check, raw)
            value = json.loads(raw)["choice"]
        except (AnalysisError, UnicodeError):
            value = "invalid"
        choices.append(value)
    record.update(
        replies=replies.hexdigest(),
        choices=choices,
        local=json.loads((base / "local.json").read_bytes()),
    )
    survey_study.save(base / "rows-choices.json", record)
    print(len(choices), "responses saved.", choices.count("invalid"), "invalid.", digest(record))


def score():
    from collections import defaultdict

    from scripts import rows_score

    facts, collapsed, direct = rows_score.inputs(ROOT)
    data = survey_study.panel()
    paired, blocks = [], defaultdict(int)
    for c in range(2):
        targets, old, new = [], [], []
        for example, left, right in zip(data, collapsed, direct, strict=True):
            if example.camera != c:
                continue
            layout = survey_study.config(example)
            fine = survey_study.paired.zone_at(layout, *example.target)
            y = survey_study.paired.zone_at(coarse(layout), *example.target)
            if y != rows_score.row(fine):
                raise ValueError("Changing columns altered the intended row.")
            blocks[example.subject] += int(right == y) - int(left == y)
            targets.append(y)
            old.append(left)
            new.append(right)
        paired.append(rows_score.paired_cube(targets, old, new))
    changes = sorted(blocks.values())
    output = facts | dict(paired=paired, person_deltas=changes, scores=rows_score.study(paired, changes))
    survey_study.save(ROOT / "docs/rows-results.json", output)
    print("Row study", digest(output), output["scores"]["change"])
    rows_score.verify(ROOT)


if __name__ == "__main__":
    commands = {"prepare": prepare, "local": local, "collect": collect, "score": score}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=list(commands))
    commands[parser.parse_args().command]()
