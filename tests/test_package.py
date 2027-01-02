import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import pytest

from scripts import package
from scripts.encounter_demo import validate_report
from scripts.package import (
    ROOT,
    allowed_files,
    archive,
    check_links,
    production_files,
    valid_path,
    verify,
)


def test_deterministic_clean_package_and_independent_validation(tmp_path):
    path = tmp_path / "sample.zip"
    data = {"README.md": b"Review", "dist/assets/style.css": b".dot{}"}
    archive(path, data)
    first = path.read_bytes()
    archive(path, dict(reversed(list(data.items()))))
    assert path.read_bytes() == first
    assert verify(path) == set(data)
    # A file with a valid zip CRC must still match the package manifest.
    with ZipFile(path, "a") as output:
        info = ZipInfo("Sightline/extra.txt")
        info.external_attr = 0o100644 << 16
        output.writestr(info, b"unexpected")
    with pytest.raises(ValueError, match="checksum"):
        verify(path)


@pytest.mark.parametrize(
    "bad",
    [
        "..",
        "../bad",
        "/root",
        r"a\file",
        "x:y",
        "embedded/.local/data",
        "ui/node_modules/cache",
        "docs//test",
        "row\n2",
        ".git/HEAD",
    ],
)
def test_distribution_paths(bad):
    with pytest.raises(ValueError):
        valid_path(bad)


def test_allowlist_never_distributes_local_artifacts():
    names = list(allowed_files())
    assert len(names) == len(set(names))
    assert {
        "demo/encounters/report.json",
        "demo/encounters/qr/berry-return.mp4",
        "demo/encounters/qr/apple-return.mp4",
        "demo/encounters/qr/berry-hold.mp4",
        "demo/encounters/density-study.json",
        "docs/encounter-density-protocol.md",
        "docs/encounter-density.md",
        "docs/encounter-density.json",
        "scripts/encounter_density.py",
        "scripts/run_encounter_density.py",
        "ui/encounters/DensityStudy.tsx",
        "demo/encounters/two-drinks.mp4",
        "demo/encounters/two-drinks-control.mp4",
        "demo/encounters/two-drinks.webp",
        "demo/encounters/script.json",
        "demo/encounters/script-secondary.json",
        "demo/encounters/scene-grip.webp",
        "demo/encounters/scene-carry.webp",
        "demo/encounters/scene-release.webp",
        "demo/encounters/control-readings.json",
        "ui/encounters/Report.tsx",
        "ui/encounters/heat.ts",
        "ui/encounters/studio.css",
        "sightline/encounters/routes.py",
        "tools/scene/encounter/build.py",
        "docs/encounter-checks.json",
        "docs/encounter-pair.json",
        "docs/encounter-retail.json",
        "docs/encounter-native-reach.json",
        "docs/encounter-native-reach-protocol.md",
        "docs/encounter-native-reach.md",
        "scripts/encounter_native_reach.py",
        "scripts/encounter_retail.py",
        "scripts/verify_encounter_local.py",
        "docs/encounters.md",
    } <= set(names)
    for name in names:
        valid_path(name)
        assert not name.endswith(
            (".parquet", ".sqlite3", ".pt", ".pth", ".onnx", ".env", ".pkl", ".blend")
        )
        if name.endswith((".jpg", ".mp4", ".webp")):
            assert name.startswith("demo/")


def test_packager_rejects_raw_visits_bad_tallies_and_private_fields():
    data = (ROOT / "demo/encounters/report.json").read_bytes()
    report = json.loads(data)
    assert validate_report(data) == report
    for invalid in (
        {"media_id": "a" * 32},
        {"created": 1},
        {"approved": True},
        {"request_key": "private-value"},
        {"title": "sk-" + "x" * 38},
        {"title": "C:/Users/private-value/clip.mp4"},
        {"lanes": {"local": report["lanes"]["local"]}},
    ):
        with pytest.raises(ValueError, match="sanitized") as error:
            validate_report(json.dumps(report | invalid).encode())
        assert "private-value" not in str(error.value)
    for invalid in (
        {"gaze_count": 13},
        {"event_count": 24 + 1},
        {"mapped": 13},
        {"headers": {}},
        {"status": "running"},
    ):
        changed = json.loads(data)
        changed["lanes"]["astra"].update(invalid)
        with pytest.raises(ValueError, match="sanitized"):
            validate_report(json.dumps(changed).encode())


def test_all_review_documents_resolve_against_release_contents():
    embedded = {n: (ROOT / n).read_bytes() if n.endswith(".md") else b"" for n in allowed_files()}
    check_links(embedded)
    embedded["docs/a.md"] = b"[bad case](../Readme.md)"
    with pytest.raises(ValueError, match="Missing local link"):
        check_links(embedded)
    embedded["docs/a.md"] = b"[outside](../../file)"
    with pytest.raises(ValueError, match="Invalid release"):
        check_links(embedded)


def test_installed_asset_references_and_bytes(tmp_path):
    from scripts.verify_package import check_assets

    (tmp_path / "assets").mkdir()
    (tmp_path / "mark.svg").write_bytes(b"<svg/>")
    files = {
        "/assets/v.js": b"start()",
        "/assets/v.css": b"@font-face{src:url(/assets/f.woff2)}",
        "/assets/f.woff2": b"type",
    }
    for route, data in files.items():
        (tmp_path / route[1:]).write_bytes(data)
    html = (
        '<link rel="icon" href="data:image/svg+xml;base64,PHN2Zy8+">'
        '<link rel="stylesheet" href="/assets/v.css"><script src="/assets/v.js"></script>'
    )
    check_assets(html, tmp_path, files.get)
    with pytest.raises(ValueError, match="icon"):
        check_assets(html.replace("PHN2Zy8+", "AA=="), tmp_path, files.get)
    with pytest.raises(ValueError, match="JavaScript"):
        check_assets(html.split("<script")[0], tmp_path, files.get)
    with pytest.raises(ValueError, match="Different asset bytes"):
        check_assets(html, tmp_path, {**files, "/assets/f.woff2": b"wrong"}.get)
    with pytest.raises(ValueError, match="Unexpected app asset"):
        check_assets(html.replace("v.js", "../v.js"), tmp_path, files.get)


def test_installed_archive_builds_fresh_ui_away_from_dist(monkeypatch):
    def build(command, *, cwd, check, timeout):
        node, entry, destination, mode = command
        assert (node, entry, mode) == ("node", "scripts/web-site.mjs", "--installed")
        assert cwd == ROOT and check and timeout > 0
        folder = Path(destination)
        assert folder != ROOT / "dist" and not any(folder.iterdir())
        (folder / "assets").mkdir()
        (folder / "assets/app.js").write_bytes(b"current()")
        (folder / "assets/style.css").write_bytes(b".current{}")
        (folder / "index.html").write_bytes(b"current")
        (folder / "mark.svg").write_bytes(b"<svg/>")
        graph = {
            "index.html": {"file": "assets/app.js", "isEntry": True},
            "style.css": {"file": "assets/style.css"},
        }
        (folder / "assets.json").write_text(json.dumps(graph))

    monkeypatch.setattr(package.subprocess, "run", build)
    assert not any(name.startswith("dist/") for name in allowed_files(include_dist=False))
    files = package.installed_ui()
    assert files["dist/assets/app.js"] == b"current()" and len(files) == 5


def test_production_manifest_covers_dynamic_imports_and_rejects_unexpected_files(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    for filename in ["index.html", "mark.svg", "assets/app.js", "assets/extra.js", "assets/style.css"]:
        (tmp_path / filename).write_bytes(b"fixture")
    manifest = tmp_path / "assets.json"
    graph = {
        "index.html": {"file": "assets/app.js", "isEntry": True, "dynamicImports": ["extra"]},
        "extra": {"file": "assets/extra.js", "imports": ["index.html"]},
        "style.css": {"file": "assets/style.css"},
    }
    manifest.write_text(json.dumps(graph))
    assert "assets/extra.js" in production_files(tmp_path)
    graph["index.html"]["dynamicImports"] = []
    manifest.write_text(json.dumps(graph))
    with pytest.raises(ValueError, match="Unreferenced"):
        production_files(tmp_path)
    graph["index.html"]["dynamicImports"] = ["missing"]
    manifest.write_text(json.dumps(graph))
    with pytest.raises(ValueError, match="Missing module"):
        production_files(tmp_path)
    graph["index.html"]["dynamicImports"] = ["extra"]
    graph["extra"]["assets"] = ["assets/missing.woff2"]
    manifest.write_text(json.dumps(graph))
    with pytest.raises(ValueError, match="Missing asset declaration"):
        production_files(tmp_path)
    graph["assets/private.webp"] = {"file": "assets/private.webp", "src": "personal.webp"}
    manifest.write_text(json.dumps(graph))
    with pytest.raises(ValueError, match="Unexpected production asset"):
        production_files(tmp_path)
    del graph["extra"]["assets"], graph["assets/private.webp"]
    manifest.write_text(json.dumps(graph))
    (tmp_path / "unreviewed.mp4").write_bytes(b"private")
    with pytest.raises(ValueError, match="differs"):
        production_files(tmp_path)
