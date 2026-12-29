"""Blinded single-photo handoff on the original 60 pairs. Follow docs/survey-protocol.md."""

import argparse
import base64
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import paired
from scripts.archives import digest as record_digest
from scripts.archives import fresh_inputs, latest_inputs, verify_record
from scripts.survey_score import LABELS, counts, shared_cells, summary, survey_labels, verify
from sightline import photos
from sightline.contracts import AnalysisError, Layout
from sightline.photos import Photo, review

STUDY = "survey"
CACHE = paired.CACHE
ROOT = paired.ROOT


def config(row):
    return Layout.model_validate(paired.layout(row.camera, 2, 3).model_dump() | {"head": row.head})


def photo(row, content):
    layout = config(row)
    rgb = Photo(layout=layout, permission=True, image=base64.b64encode(content).decode("ascii")).decode()
    check = photos._check(layout, photos._digest(rgb))
    prompt = review.prompt(layout, check)
    png = base64.b64decode(photos._guide(rgb, layout))
    return layout, rgb, check, prompt, png


def panel():
    rows = [r.example for r in paired.read_results(CACHE / "test.jsonl")]
    paired.verify_order(rows)
    return [rows[i] for i in paired.select(rows)]


def prepare():
    path = CACHE / "test.parquet"
    if not paired.TEST.verified(path):
        raise ValueError("Expected the verified testdense shard.")
    rows = panel()
    if len(rows) != 60:
        raise ValueError("Expected 60 images.")
    with TemporaryDirectory(dir=CACHE) as tmp:
        base = Path(tmp)
        complete = [r.example for r in paired.read_results(CACHE / "test.jsonl")]
        order = {k: i + 1 for i, k in enumerate(paired.select(complete))}
        for i, (row, image) in enumerate(paired.examples(path, "testdense", images=True)):
            if i in order:
                if row != complete[i]:
                    raise ValueError("Changed annotation order.")
                (base / f"{order[i]}.src").write_bytes(image)
        subprocess.run(
            ["node", str(ROOT / "scripts/normalize-survey.mjs"), str(base)], check=True, cwd=ROOT
        )
        out = fresh_inputs(STUDY)
        cache = out / "normalized"
        cache.mkdir()
        (cache / "version.txt").write_bytes((base / "version.txt").read_bytes())
        for i, row in enumerate(rows, 1):
            data = (base / f"{i}.jpg").read_bytes()
            _, _, _, prompt, png = photo(row, data)
            (cache / f"{i}.jpg").write_bytes(data)
            folder = out / f"p{i:02d}"
            folder.mkdir()
            (folder / "guide.png").write_bytes(png)
            (folder / "task.txt").write_bytes(prompt.encode())
        print(
            "Ready",
            out.name,
            hashlib.sha256((ROOT / "docs/survey-protocol.md").read_bytes()).hexdigest(),
        )


def files():
    base = latest_inputs(STUDY)
    for i, row in enumerate(panel(), 1):
        folder = base / f"p{i:02d}"
        jpeg = (base / "normalized" / f"{i}.jpg").read_bytes()
        layout, rgb, check, prompt, png = photo(row, jpeg)
        if (folder / "guide.png").read_bytes() != png or (
            folder / "task.txt"
        ).read_bytes() != prompt.encode():
            raise ValueError("Unexpected change in " + folder.name)
        yield folder, row, layout, rgb, check, jpeg, png, prompt


def local():
    values = []
    versions = set()
    for _, _, layout, rgb, *_ in files():
        result = photos._gaze(rgb, layout)
        versions.add(result.version)
        values.append(result.zone)
    if len(versions) != 1 or "Intel GPU" not in next(iter(versions)):
        raise ValueError("Use SIGHTLINE_DEVICE=intel-gpu as planned.")
    result = {"version": versions.pop(), "choices": values}
    (latest_inputs(STUDY) / "local.json").write_text(json.dumps(result), encoding="ascii")
    print("Validated", len(values), "local responses")


def make(rows, archive, original, repeat):
    y = [paired.zone_at(config(row), *row.target) for row in rows]
    arms = dict(
        survey=survey_labels(archive["choices"]),
        original=original,
        repeat=repeat,
        local=archive["local"]["choices"],
        original_local=archive["original_local"],
    )
    cameras = []
    for c in [0, 1]:
        ix = [i for i, row in enumerate(rows) if row.camera == c]
        cameras.append({k: counts([y[i] for i in ix], [p[i] for i in ix]) for k, p in arms.items()})
    per = {}
    for item, a, b, truth in zip(rows, arms["survey"], original, y, strict=True):
        change = per.setdefault(item.subject, [0, 0])
        change[0] += (a != "unknown") - (b != "unknown")
        change[1] += (a == truth) - (b == truth)
    blocks = sorted(per.values())
    return dict(
        version=review.VERSION,
        labels=LABELS,
        invalid=archive["choices"].count("invalid"),
        scores=summary(cameras, blocks),
        confusion=cameras,
        person_deltas=blocks,
        shared={k: shared_cells(y, arms["survey"], v) for k, v in arms.items() if k != "survey"},
    )


def collect():
    base = latest_inputs(STUDY)
    choices = []
    digest = hashlib.sha256()
    answer_digest = hashlib.sha256()
    for folder, _, layout, _, check, jpeg, png, prompt in files():
        for data in (jpeg, png, prompt.encode()):
            digest.update(hashlib.sha256(data).digest())
        data = (folder / "answer.json").read_bytes()
        answer_digest.update(hashlib.sha256(data).digest())
        try:
            raw = data.decode("utf-8-sig")
            review.parse(layout, check, raw)
            choices.append(json.loads(raw)["choice"])
        except (AnalysisError, UnicodeError):
            choices.append("invalid")
    from scripts.diagnostics import align

    observations, pilot_size = align(
        paired.read_results(CACHE / "test.jsonl"),
        json.loads((ROOT / "docs/blind-choices.json").read_bytes()),
        json.loads((ROOT / "docs/extension-choices.json").read_bytes()),
    )
    archive = dict(
        original_local=[r.gaze for r in observations[:pilot_size]],
        choices=choices,
        local=json.loads((base / "local.json").read_bytes()),
        input_sha256=digest.hexdigest(),
        reply_sha256=answer_digest.hexdigest(),
        browser=(base / "normalized/version.txt").read_text(),
    )
    save(base / "survey-choices.json", archive)
    print(
        "Collected all responses. Invalid count",
        choices.count("invalid"),
        "digest",
        record_digest(archive),
    )


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def recompute():
    path = ROOT / "docs" / "survey-choices.json"
    choices = json.loads(path.read_bytes())
    verify_record(path, choices)
    report = make(panel(), choices, *paired.pilot_choices())
    save(ROOT / "docs" / "survey-results.json", report)
    verify(ROOT)
    print(json.dumps(report["scores"]["all"], indent=2), report["scores"]["difference_vs_original"])


if __name__ == "__main__":
    commands = {"prepare": prepare, "local": local, "collect": collect, "score": recompute}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=list(commands))
    commands[parser.parse_args().command]()
