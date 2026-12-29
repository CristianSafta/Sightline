from zipfile import ZipFile, ZipInfo

import pytest

from scripts.package import ROOT, allowed_files, archive, check_links, valid_path, verify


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
    for name in names:
        valid_path(name)
        assert not name.endswith(
            (".parquet", ".sqlite3", ".pt", ".pth", ".onnx", ".env", ".pkl", ".blend")
        )
        if name.endswith((".jpg", ".mp4", ".webp")):
            assert name.startswith("demo/")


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
