# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["reportlab==4.4.9", "pypdf==6.21.4", "fonttools[woff]==4.69.1", "pillow==13.0.0"]
# ///
"""Build the one-page reviewer brief from the deposited measurements and scripted frames."""

import argparse
import hashlib
import io
import json
from pathlib import Path

from fontTools.ttLib import TTFont as SourceFont
from fontTools.varLib.instancer import instantiateVariableFont
from PIL import Image
from pypdf import PdfReader
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "pdf" / "Sightline-brief.pdf"
BLUE, TEAL = "#2151DF", "#047C73"
INK, SHADE, MUTED = "#111D33", "#36455E", "#55637D"
PALE, LINE = "#EFF4FF", "#DCE3F0"
W, H = A4
L, R = 36, W - 36


def register_fonts():
    fonts = ROOT / "node_modules" / "@fontsource-variable" / "inter" / "files"
    for name, weight in (("Body", 440), ("Strong", 635), ("Title", 715)):
        # Preserve the distributed font timestamp so rebuilding the same page
        # does not change its PDF hash or the reviewer archive.
        face = SourceFont(fonts / "inter-latin-wght-normal.woff2", recalcTimestamp=False)
        static = instantiateVariableFont(face, {"wght": weight})
        static.flavor = None
        # ReportLab de-duplicates faces by PostScript name. The three static
        # instances of the variable font otherwise collapse to the first.
        for item in static["name"].names:
            if item.nameID in {1, 4, 6}:
                item.string = ("ShelfInter-" + name).encode(item.getEncoding())
        buf = io.BytesIO()
        static.save(buf)
        buf.seek(0)
        pdfmetrics.registerFont(TTFont(name, buf))


def make(out: Path):
    register_fonts()
    out.parent.mkdir(exist_ok=True, parents=True)
    c = Canvas(str(out), pagesize=A4, pageCompression=1, invariant=1, lang="en")
    c.setTitle("Sightline | What happens after a look?")
    c.setAuthor("Sightline")
    c.setSubject("An independent retail vision prototype with GPT-6.3 Astra, React and SQLite.")

    def load(name):
        return json.loads((ROOT / "docs" / f"{name}.json").read_bytes())

    study = load("customer")
    trips = load("visit-counts")
    results = study["summary"]
    motion = load("triage")
    methods = motion["methods"]
    pairs = load("turn-pairs")["rows"]
    timing = load("virtual-shelf")["settings"][0]
    cues = load("glance")["summary"]
    assert study["frames"] == [12, 55, 68, 100, 162]
    assert results["split"]["links"] == 4 and results["joint"]["unresolved"] == 3
    assert results["unique"]["look"] == 2 and results["unique"]["action"] == 7
    assert trips["total"] == 14 and len(trips["counts"]) == 10
    assert sum(v["n"] for v in trips["counts"] if v["item"] == "R") == 4
    assert motion["totals"]["people"] == 18 and motion["totals"]["eligible"] == 268
    assert methods["matched"]["offers"] == methods["gate"]["offers"] == 73
    assert [methods[k]["hits"] for k in ("strongest", "gate", "matched")] == [51, 50, 37]
    assert len(pairs) == 150 and len({r["group"] for r in pairs}) == 50
    right = unclear = reported = 0
    for pair in pairs:
        code = pair["answers"]["visible"]
        key = "BA" if pair["earlierLeft"] else "AB"
        right += sum(x == y for x, y in zip(code[1:3], key, strict=True))
        unclear += code[1:3].count("U")
        reported += sum(code[i] in "AB" for i in (0, 3))
    assert (right, unclear, reported) == (268, 32, 117)
    assert cues["pairs"]["eyes"]["tracks"] == 0 and cues["total"]["upper"] == 36
    assert timing["n"] == 15516 and timing["lead_ms"] == 250 and timing["people"] == 48
    assert [timing["methods"][k]["matches"] for k in ("first", "last")] == [3897, 9951]

    def txt(x, y, text, size=10, font="Body", color=INK, align="left"):
        text = str(text)
        width = pdfmetrics.stringWidth(text, font, size)
        x -= width * {"left": 0, "right": 1, "center": 0.5}[align]
        if x < L - 1 or x + width > R + 1 or y > H - 20:
            raise ValueError(f"Text overflows page: {text}")
        c.setFont(font, size)
        c.setFillColor(HexColor(color))
        c.drawString(x, H - y, text)
        return x + width

    def rule(y, left=L, right=R):
        c.setStrokeColor(HexColor(LINE))
        c.setLineWidth(0.65)
        c.line(left, H - y, right, H - y)

    def rect(x, y, w, h, fill, r=0):
        c.setFillColor(HexColor(fill))
        c.roundRect(x, H - y - h, w, h, r, stroke=0, fill=1)

    def link(x, y, title, url):
        end = txt(x, y, title, 8.5, "Strong", BLUE)
        c.linkURL(url, (x, H - y - 1.5, end, H - y + 10), relative=0, thickness=0)
        return end

    def prose(x, y, width, text, leading=14, size=10, color=SHADE):
        line = ""
        for word in text.split():
            candidate = line + " " + word if line else word
            if pdfmetrics.stringWidth(candidate, "Body", size) > width:
                txt(x, y, line, size, color=color)
                y += leading
                line = word
            else:
                line = candidate
        txt(x, y, line, size, color=color)
        return y

    # The wordmark is drawn with editable vectors.
    x, y = L + 10, H - 40
    c.setStrokeColor(HexColor(BLUE))
    c.setLineWidth(3.3)
    c.arc(x - 8, y - 7, x + 8, y + 7, 50, 155)
    c.arc(x - 8, y - 7, x + 8, y + 7, 230, 155)
    c.setFillColor(HexColor(BLUE))
    c.circle(x, y, 2.75, stroke=0, fill=1)
    txt(L + 26, 45, "Sightline", 15, "Title")

    txt(R, 44, "RETAIL VISION    /    INDEPENDENT PROTOTYPE", 8.2, "Strong", MUTED, "right")
    rule(60)
    txt(L, 95, "What happens after a look?", 26, "Title")
    txt(
        L,
        116,
        "She looks at Berry, pulls out Apple and puts it back. Can a heatmap capture that sequence?",
        11.1,
        "Body",
        SHADE,
    )

    gap = 7
    width = (R - L - 2 * gap) / 3
    height = width * 9 / 16
    pics = study["inputs"]["A"] + study["inputs"]["reachB"]
    for i, (frame, label) in enumerate(
        ((0, "Looks at Berry"), (3, "Pulls out Apple"), (4, "Puts it back"))
    ):
        image = study["views"][pics[frame]]
        picture = ROOT / "demo/customer" / image["file"]
        assert hashlib.sha256(picture.read_bytes()).hexdigest() == image["sha256"]
        left = L + i * (width + gap)
        # Store all original pixels at high JPEG quality in the PDF. The study
        # and walkthrough continue to use the original lossless pictures.
        embedded = io.BytesIO()
        with Image.open(picture) as original:
            original.convert("RGB").save(embedded, "JPEG", quality=93, optimize=True, subsampling=0)
        embedded.seek(0)
        c.drawImage(ImageReader(embedded), left, H - 132 - height, width, height)
        txt(left, 244, f"{study['frames'][frame] / 24:.2f} s", 9.15, "Strong", BLUE)
        txt(left + 40, 244, label, 9.15, "Strong")
    txt(
        L,
        261,
        "One seven-second animation. The first look and product movement are scripted.",
        8.75,
        "Body",
        MUTED,
    )

    rect(L, 277, R - L, 137, PALE, 9)
    txt(L + 14, 299, "What the heatmap leaves out", 14.6, "Title")
    txt(
        L + 14,
        316,
        "Both pairs give each row one look, one reach and one return. Only the pairings change.",
        9.65,
        "Body",
        SHADE,
    )

    def pairing(left, switched):
        red = "#BB2757"
        txt(
            left,
            339,
            "PAIR 2    /    CROSSED" if switched else "PAIR 1    /    SAME ROW",
            8.05,
            "Strong",
            MUTED,
        )
        for j, (name, col) in enumerate([("Berry", red), ("Apple", TEAL)]):
            line = 357 + 23 * j
            dest = 357 + 23 * (1 - j if switched else j)
            txt(left, line, name, 10, "Strong", col)
            txt(left + 111, line, name, 10, "Strong", col)
            x1, x2 = left + 37, left + 103
            c.setStrokeColor(HexColor(col))
            c.setLineWidth(1.65)
            c.bezier(x1, H - line + 3, x1 + 23, H - line + 3, x2 - 23, H - dest + 3, x2, H - dest + 3)
            c.line(x2 - 4, H - dest + 6, x2, H - dest + 3)
            c.line(x2 - 4, H - dest, x2, H - dest + 3)
        txt(left, 400, "First look", 8.15, "Body", MUTED)
        txt(left + 111, 400, "Reached for", 8.15, "Body", MUTED)
        txt(left + 172, 366, "0 / 2" if switched else "2 / 2", 18.2, "Title", BLUE)
        txt(left + 172, 382, "same row", 8.6, "Strong", SHADE)

    pairing(L + 15, False)
    pairing(L + R / 2 - 4, True)
    c.setLineWidth(0.7)
    c.setStrokeColor(HexColor("#C2D4F7"))
    c.line(W / 2, H - 330, W / 2, H - 399)

    txt(L, 439, "What Astra could distinguish", 14.5, "Title")
    y = prose(
        L,
        457,
        R - L,
        "GPT-6.3 Astra in Codex recovered all four links above. One reader saw the opening. Another saw four later views. Nine replies covered 14 combinations of two openings and seven endings. In a separate test that varied head, eyes and hand independently, Astra chose Berry in all 36 pictures.",
        13.2,
        9.8,
    )
    if y > 498:
        raise ValueError("Study paragraph overflow.")
    rule(509)
    txt(L, 532, "Three checks with real participants", 14, "Title")
    txt(R, 532, "Each tests a different part of the question.", 9.1, "Body", MUTED, "right")
    for i, (metric, label, detail) in enumerate(
        [
            (
                "268 of 300",
                "Astra · Gaze4HRI",
                "Across 50 people and different head poses, Astra picked the steeper of two instructed looks 268 times and declined 32. It also chose a direction in 117 of 300 pairs with the same target.",
            ),
            (
                "50 vs 37",
                "Astra · MERL Shopping",
                "At the same 73 reviews, Astra kept 50 correctly timed reaches and withdrawals. Ranking by movement kept 37. With 268 eligible gestures at one staged shelf, both missed most of them.",
            ),
            (
                "25.1% vs 64.1%",
                "Eye tracking · Virtual shop",
                "Across 15,516 virtual pickups by 48 people, the last stable look matched the chosen product more often than the first. We stopped 250 ms before each pickup. The timing came from the controller.",
            ),
        ]
    ):
        row = 555 + i * 47
        txt(L, row, metric, 12.5, "Title", BLUE)
        txt(L, row + 14, label, 8.35, "Strong", MUTED)
        y = prose(L + 134, row - 4, R - L - 134, detail, 11.9, 9.2)
        if y > row + 21:
            raise ValueError("Check overflow.")
        if i != 2:
            rule(row + 30)

    rect(L, 690, R - L, 72, "#112747", 8)
    txt(L + 14, 710, "Try Sightline-pairs.html", 11.8, "Title", "#FFFFFF")
    txt(
        R - 14,
        710,
        "React   /   TypeScript   /   FastAPI   /   SQLite",
        8.3,
        "Strong",
        "#BED8FF",
        "right",
    )
    y = prose(
        L + 14,
        727,
        R - L - 28,
        "Choose Play both, then Apple first. In the full app, open Compare reports under Counts. The installed version saved 14 visits as counts and exported the same 1,480 bytes after a restart.",
        12,
        9.25,
        "#F1F6FF",
    )
    if y > 752:
        raise ValueError("Demo instructions overflow.")

    txt(L, 782, "Sources", 8.6, "Strong", MUTED)
    right = link(
        L + 46,
        782,
        "Auki’s shelf demo",
        "https://www.auki.com/community/news/auki-community-update-recap-sep-18-2026",
    )
    right = link(
        right + 19,
        782,
        "MERL Shopping",
        "https://www.merl.com/research/highlights/merl-shopping-dataset",
    )
    right = link(right + 19, 782, "Gaze4HRI", "https://gazeforhri.github.io/")
    link(
        right + 19,
        782,
        "Virtual shop",
        "https://doi.org/10.1371/journal.pcbi.1012529",
    )
    txt(L, 803, "Next test", 8.6, "Strong", MUTED)
    txt(
        L + 46,
        803,
        "One real display with volunteers, an eye tracker and an independent side camera.",
        8.65,
        "Body",
        SHADE,
    )
    txt(R, 803, "1 / 1", 8.3, "Strong", MUTED, "right")
    c.showPage()
    c.save()
    if out.stat().st_size > 1_800_000:
        raise ValueError("Brief is too large for the review handout.")
    doc = PdfReader(out)
    if len(doc.pages) != 1 or len(doc.pages[0].get("/Annots", [])) != 4:
        raise ValueError("Unexpected brief structure.")
    body = " ".join(doc.pages[0].extract_text().split())
    for phrase in (
        "What happens after a look?",
        "Puts it back",
        "0 / 2",
        "2 / 2",
        "14 combinations",
        "50 vs 37",
        "268 of 300",
        "117 of 300",
        "Sightline-pairs.html",
        "25.1% vs 64.1%",
        "all 36 pictures",
        "1,480 bytes",
    ):
        if phrase not in body:
            raise ValueError("PDF text layer missing " + phrase)
    print(f"Verified a one-page brief with four links at {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    make(parser.parse_args().output)
