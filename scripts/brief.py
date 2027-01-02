# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["reportlab==4.4.9", "pypdf==6.21.4", "fonttools[woff]==4.69.1", "pillow==13.0.0"]
# ///
"""Build the one-page reviewer brief from the deposited measurements and scripted frames."""

import argparse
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
    c.setTitle("Sightline | What happened after the look?")
    c.setAuthor("Sightline")
    c.setSubject("An independent retail vision prototype with GPT-6.3 Astra, React and SQLite.")

    def load(name):
        return json.loads((ROOT / "docs" / f"{name}.json").read_bytes())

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

    metrics = load("encounter-video")
    films = metrics["films"]
    video, stills = (metrics["totals"][key] for key in ("video", "stills"))
    real = load("encounter-native-reach")
    reach = real["native"]["exact"]
    assert (len(films), real["clips"], real["labeled"]) == (4, 8, 20)
    selected = load("encounter-selection")
    chosen, even = (selected[key]["exact"]["matched"] for key in ("chosen", "even"))
    assert video["tolerant"] == stills["tolerant"] == 12
    assert video["labeled"] == stills["labeled"] == 16
    assert video["requests"] == 4 and stills["requests"] == 12
    assert video["product_outcomes"] == stills["product_outcomes"] == 4
    txt(R, 44, "RETAIL VISION    /    ENGINEERING BRIEF", 8.2, "Strong", MUTED, "right")
    rule(60)
    txt(L, 94, "What happened after the look?", 25.8, "Title")
    prose(
        L,
        116,
        R - L,
        "A shopper looks at two cans. Which one stays in their hand? Sightline turns a short video into an attention heatmap and a timeline of actions. Select an action to see its evidence.",
        14.5,
        10.6,
    )

    # Show the recorded report's heatmap at the exact aspect ratio of the player.
    y, scale = 150, 302 / 774
    with Image.open(ROOT / "docs/images/encounter-report.png") as pic:
        assert pic.width == 1320 and pic.height >= 746
        c.saveState()
        mask = c.beginPath()
        mask.roundRect(L, H - y - 436 * scale, 302, 436 * scale, 7)
        c.clipPath(mask, stroke=0, fill=0)
        c.drawImage(
            ImageReader(pic),
            L - 54 * scale,
            H - y - (pic.height - 310) * scale,
            width=pic.width * scale,
            height=pic.height * scale,
        )
        c.restoreState()
    col = L + 320
    txt(col, 160, "FILM A    /    SCRIPTED 3D VISIT    /    12 S", 8.3, "Strong", BLUE)
    txt(col, 184, "The red can goes back.", 14, "Title")
    prose(
        col,
        201,
        R - col,
        "In the frame Astra cites at 7.50 s, the red can is back on the shelf.",
        13,
        9.8,
    )
    txt(col, 241, "The green can stays out.", 14, "Title")
    prose(
        col,
        258,
        R - col,
        "At 11.92 s, the shopper is still holding it. No purchase is visible.",
        13,
        9.8,
    )
    rule(284, col)
    prose(
        col,
        299,
        R - col,
        "The colors show where gaze estimates overlap across 12 samples.",
        12.2,
        9.1,
        MUTED,
    )

    txt(L, 351, "Does giving Astra the full video help?", 17.3, "Title")
    prose(
        L,
        369,
        R - L,
        "We ran GPT-6.3 Astra twice per film, once with the full video and once with selected pictures. Both methods identified the main outcome on all four films. Video used fewer requests but took longer.",
        13,
        9.9,
    )
    rect(L, 396, R - L, 23, PALE, 4)
    columns = [L + 10, L + 202, L + 313, L + 425, R - 11]
    for i, label in enumerate(["Input", "Outcomes", "Within interval", "Avg. per clip", "Total cost"]):
        txt(columns[i], 411, label, 9.1, "Strong", SHADE, "right" if i else "left")
    for y, label, row in [(435, "Full video", video), (458, "Selected pictures", stills)]:
        txt(columns[0], y, label, 10, "Strong", BLUE if row is video else TEAL)
        values = [
            f"{row['product_outcomes']} / 4",
            f"{row['matched']} / 16",
            f"{row['elapsed_ms'] / 4000:.0f} s",
            f"${row['cost_usd']:.2f}",
        ]
        for x, value in zip(columns[1:], values, strict=True):
            txt(x, y, value, 10, "Strong", INK, "right")
        rule(y + 7)
    prose(
        L,
        481,
        R - L,
        "We checked product descriptions by hand. Timing uses the scripted intervals in films A and B. Allowing 0.2 s either side gave both methods 12 of 16. All four films share one shopper and one display.",
        12.3,
        9.1,
        MUTED,
    )
    prose(
        L,
        511,
        R - L,
        "Costs are estimates before credits for eight completed runs. Charges for four earlier failed tests are unknown.",
        11.8,
        8.8,
        MUTED,
    )

    txt(L, 542, "How does this translate to real footage?", 15.1, "Title")
    prose(
        L,
        560,
        R - L,
        f"On eight MERL Shopping clips, Astra matched {reach['matched']} of 20 labeled reaches with video and made {reach['unmatched']} unmatched reports. With stills in Codex, it matched {chosen} from selected pictures and {even} from evenly spaced ones. One overhead camera captured all eight visits. Video left all 96 gaze samples unclear.",
        13.4,
        9.8,
    )
    rect(L, 608, R - L, 86, PALE, 8)
    txt(L + 13, 628, "Inside the app", 12.1, "Title", BLUE)
    prose(
        L + 13,
        645,
        R - L - 26,
        "A React dashboard sends the clip to a local FastAPI service. OpenCV checks camera motion and Gaze-LLE estimates gaze. With approval, Astra reviews a silent copy in parallel. Sightline checks the cited frames and saves each result in SQLite. If one model fails, the other report remains available.",
        13.6,
        9.8,
    )

    txt(L, 723, "Try it in Sightline.html", 14.2, "Title")
    prose(
        L,
        742,
        R - L,
        "Choose Put back to inspect the red can. Switch to Gaze-LLE to see what the local model provides. In Experiments, compare films C and D at 15.25 s, then at the end. Both finish with the can on the shelf. The can leaves the shelf only in film C.",
        13.6,
        9.8,
    )
    rule(789)
    x = link(
        L,
        807,
        "OpenAI video reader",
        "https://developers.openai.com/api/docs/guides/tools-video-understanding",
    )
    x = link(x + 18, 807, "Gaze-LLE", "https://github.com/fkryan/gazelle")
    x = link(x + 18, 807, "Rocketbox rig", "https://github.com/microsoft/Microsoft-Rocketbox")
    link(x + 18, 807, "MERL Shopping", "https://doi.org/10.1109/CVPR.2016.216")
    txt(R, 807, "Sightline     /     1 of 1", 8.4, "Strong", MUTED, "right")
    c.showPage()
    c.save()
    if out.stat().st_size > 1_800_000:
        raise ValueError("Brief is too large for the review handout.")
    doc = PdfReader(out)
    if len(doc.pages) != 1 or len(doc.pages[0].get("/Annots", [])) != 4:
        raise ValueError("Unexpected brief structure.")
    body = " ".join(doc.pages[0].extract_text().split())
    for phrase in (
        "What happened after the look?",
        "7.50 s",
        "11.92 s",
        "10 / 16",
        "11 / 16",
        "$0.79",
        "$0.99",
        "14 of 20",
        "Sightline.html",
        "15.25 s",
    ):
        if phrase not in body:
            raise ValueError("PDF text layer missing " + phrase)
    print(f"Verified a one-page brief with four links at {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    make(parser.parse_args().output)
