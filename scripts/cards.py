# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["reportlab==4.4.9", "pypdf==6.21.4", "fonttools[woff]==4.69.1", "pillow==13.0.0"]
# ///
"""Print-ready A4 targets for the separate QR calibration view."""

from pathlib import Path

from brief import BLUE, INK, LINE, MUTED, register_fonts
from PIL import Image
from pypdf import PdfReader
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "demo" / "registration"
TARGETS = ("TL", "TR", "BR", "BL")
LABELS = ("Top left", "Top right", "Bottom right", "Bottom left")


def main():
    folder = ROOT / ".local" / "marker-input"
    FOLDER.mkdir(parents=True, exist_ok=True)
    out = FOLDER / "Sightline-cards.pdf"
    register_fonts()
    canvas = Canvas(str(out), pagesize=A4, invariant=True, pageCompression=1, lang="en")
    canvas.setTitle("Sightline · Four shelf markers")
    canvas.setAuthor("Sightline")
    _, height = A4

    # Millimetres from the top left. Each QR module is six millimetres wide.
    def text(x, y, body, size=10, weight="Body", colour=INK, right=False):
        canvas.setFillColor(HexColor(colour))
        canvas.setFont(weight, size)
        write = canvas.drawRightString if right else canvas.drawString
        write(x * mm, height - y * mm, body)

    for index, (tag, name) in enumerate(zip(TARGETS, LABELS, strict=True)):
        text(18, 16, "Sightline", 16, "Title", BLUE)
        text(192, 16, f"Shelf calibration    /    {index + 1} of 4", 10, "Strong", MUTED, True)
        canvas.setStrokeColor(HexColor(LINE))
        canvas.line(18 * mm, height - 21 * mm, 192 * mm, height - 21 * mm)
        text(18, 33, name, 22, "Title")
        text(18, 40, "Mount facing the camera with this edge up.", 11, "Body", MUTED)
        for i, (col, row) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            canvas.setFillColor(HexColor(BLUE if i == index else "#D6DEED"))
            canvas.roundRect(
                (166 + col * 13) * mm,
                height - (32 + row * 8) * mm,
                11 * mm,
                6 * mm,
                1 * mm,
                fill=1,
                stroke=0,
            )
        canvas.setLineWidth(0.55)
        left, top, side = 18, 49, 174
        canvas.setStrokeColor(HexColor("#9AA9BC"))
        canvas.setDash(3, 3)
        canvas.rect(left * mm, height - (top + side) * mm, side * mm, side * mm)
        canvas.setDash()
        # Alignment ticks fall outside the trim box and never enter the quiet zone.
        canvas.setStrokeColor(HexColor(BLUE))
        for sign in (-1, 1):
            canvas.line(
                (105 + sign * 88) * mm, height - 136 * mm, (105 + sign * 92) * mm, height - 136 * mm
            )
            canvas.line(
                105 * mm, height - (136 + sign * 88) * mm, 105 * mm, height - (136 + sign * 92) * mm
            )
        image = Image.open(folder / (tag + ".png")).convert("L")
        assert image.size == (696, 696)
        canvas.setFillColor(HexColor("#000000"))
        for y in range(29):
            for x in range(29):
                if image.getpixel((24 * x + 12, 24 * y + 12)) < 128:
                    canvas.rect(
                        (left + x * 6) * mm,
                        height - (top + (y + 1) * 6) * mm,
                        6 * mm,
                        6 * mm,
                        stroke=0,
                        fill=1,
                    )
        text(18, 237, f"{tag}   /   {name} corner", 13, "Strong", BLUE)
        text(192, 237, "174 × 174 mm", 10, "Strong", MUTED, True)
        directions = [
            "Print on matte A4 paper at 100%. Check the 50 mm line. Cut along the dashed square.",
            "Place the centre of each card exactly over its shelf corner. Keep all four cards flat.",
            "Capture one empty setup photo with every code in view. Remove the cards before",
            "recording the study. Keep the camera, zoom and crop unchanged.",
        ]
        for i, body in enumerate(directions):
            text(18, 246 + i * 5.4, body, 10, "Body", INK)
        canvas.setStrokeColor(HexColor(INK))
        canvas.setLineWidth(1.3)
        canvas.line(18 * mm, height - 277 * mm, 68 * mm, height - 277 * mm)
        for x in (18, 68):
            canvas.line(x * mm, height - 275.5 * mm, x * mm, height - 278.5 * mm)
        text(73, 278.2, "50 mm", 10, "Strong")
        text(192, 278.2, "Code contains a corner label only.", 9, "Body", MUTED, True)
        canvas.showPage()
    canvas.save()
    pages = PdfReader(out).pages
    assert len(pages) == len(TARGETS)
    for page, name in zip(pages, LABELS, strict=True):
        assert name in page.extract_text()
    print(out.name, "·", len(pages), "verified pages")


if __name__ == "__main__":
    main()
