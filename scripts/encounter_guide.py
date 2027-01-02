# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["reportlab==4.4.9", "pypdf==6.21.4", "fonttools[woff]==4.69.1", "pillow==13.0.0"]
# ///
"""Build the illustrated owner walkthrough from public measurements and verified film frames."""

import argparse
import json
import math
from pathlib import Path

from PIL import Image
from pypdf import PdfReader
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen.canvas import Canvas

if __package__:
    from .brief import register_fonts
else:
    from brief import register_fonts

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo/encounters"
DOC = ROOT / "docs"
CAPTURE = ROOT / ".local/encounter-tour"
OUT = ROOT / "output/pdf/Sightline-walkthrough.pdf"
W, H = A4
L, R = 38, W - 38
WIDTH = R - L
INK, TEXT, MUTED = "#0B1932", "#334563", "#506382"
BLUE, TEAL, ORANGE = "#334BD5", "#007A70", "#AC4806"
TINT, MINT, LINE, WHITE = "#EEF2FF", "#E9F8F4", "#DCE3F1", "#FFFFFF"
COUNT = 11


def load(path):
    return json.loads(path.read_bytes())


class Page:
    def __init__(self, out):
        register_fonts()
        out.parent.mkdir(exist_ok=True, parents=True)
        self.c = Canvas(str(out), pagesize=A4, pageCompression=1, invariant=1, lang="en")
        self.c.setTitle("Sightline | A visual guide to the shopper report")
        self.c.setSubject("From a shelf video to evidence, timing and the limits of a prediction")
        self.c.setAuthor("Sightline")
        self.page = 0

    def text(self, x, y, s, size=10.5, font="Body", ink=INK, align="left", limit=None):
        width = pdfmetrics.stringWidth(s, font, size)
        if limit and width > limit + 0.5:
            raise ValueError(f"Line too wide on page {self.page}: {s} ({width:.1f})")
        x -= width * {"left": 0, "right": 1, "center": 0.5}[align]
        if x < L - 1 or x + width > R + 1 or y > H - 19:
            raise ValueError(f"Outside page {self.page}: {s}")
        self.c.setFillColor(HexColor(ink))
        self.c.setFont(font, size)
        self.c.drawString(x, H - y, s)
        return x + width

    def para(self, x, y, width, s, size=10.6, leading=15.5, ink=TEXT, font="Body", end=776):
        line = ""
        for word in s.split():
            chunk = (line + " " + word).strip()
            if pdfmetrics.stringWidth(chunk, font, size) > width:
                self.text(x, y, line, size, font, ink, limit=width)
                y += leading
                line = word
            else:
                line = chunk
        self.text(x, y, line, size, font, ink, limit=width)
        if y > end:
            raise ValueError(f"Long paragraph on page {self.page}, {y} > {end}: {s}")
        return y

    def rect(self, x, y, w, h, ink=TINT, r=7):
        self.c.setFillColor(HexColor(ink))
        self.c.roundRect(x, H - y - h, w, h, r, stroke=0, fill=1)

    def line(self, x, y, x2, y2, ink=LINE, weight=0.7):
        self.c.setLineWidth(weight)
        self.c.setStrokeColor(HexColor(ink))
        self.c.line(x, H - y, x2, H - y2)

    def image(self, path, x, y, width, area=None):
        with Image.open(path) as pic:
            u, v, w, h = area or (0, 0, pic.width, pic.height)
            if u < 0 or v < 0 or u + w > pic.width or v + h > pic.height:
                raise ValueError("Image panel is outside the source")
            scale = width / w
            c = self.c
            c.saveState()
            p = c.beginPath()
            p.roundRect(x, H - y - h * scale, width, h * scale, 6)
            c.clipPath(p, stroke=0, fill=0)
            source = str(path) if path.suffix == ".jpg" else ImageReader(pic)
            c.drawImage(
                source,
                x - u * scale,
                H - y - (pic.height - v) * scale,
                width=pic.width * scale,
                height=pic.height * scale,
            )
            c.restoreState()
            return y + h * scale

    def start(self, section, title, lede):
        if self.page:
            self.c.showPage()
        self.page += 1
        c = self.c
        c.bookmarkPage(f"p{self.page}")
        c.addOutlineEntry(title, f"p{self.page}", 0)
        x, y = L + 10, H - 38
        c.setStrokeColor(HexColor(BLUE))
        c.setLineWidth(3.1)
        c.arc(x - 8, y - 7, x + 8, y + 7, 50, 155)
        c.arc(x - 8, y - 7, x + 8, y + 7, 230, 155)
        c.setFillColor(HexColor(BLUE))
        c.circle(x, y, 2.85, fill=1, stroke=0)
        self.text(L + 26, 43, "Sightline", 15, "Title")
        self.text(R, 42, section.upper(), 9.1, "Strong", BLUE, "right")
        self.line(L, 58, R, 58)
        self.text(L, 96, title, 23.3, "Title", limit=WIDTH)
        self.para(L, 120, WIDTH, lede, 11.5, 16.5, end=154)
        self.line(L, 789, R, 789)
        self.text(L, 808, "SIGHTLINE    /    SHOPPER VIDEO GUIDE", 8.1, "Strong", MUTED)
        self.text(R, 808, f"{self.page:02}    /    {COUNT}", 8.7, "Strong", BLUE, "right")

    def source(self, s):
        self.text(L, 774, s, 8.35, "Body", MUTED, limit=WIDTH)

    def heading(self, y, s, x=L):
        self.text(x, y, s, 14.4, "Title")

    def note(self, y, h, title, s, color=BLUE):
        self.rect(L, y, WIDTH, h, MINT if color == TEAL else TINT)
        self.text(L + 14, y + 21, title, 11.4, "Strong", color)
        self.para(L + 14, y + 39, WIDTH - 28, s, 10.2, 14, end=y + h - 9)

    def columns(self, y, first, second):
        w = (WIDTH - 20) / 2
        for i, (title, s) in enumerate([first, second]):
            x = L + i * (w + 20)
            self.text(x, y, title, 12.2, "Strong", [BLUE, TEAL][i], limit=w)
            self.para(x, y + 20, w, s, 10.3, 14.8)

    def row(self, y, cols, labels, header=False):
        if header:
            self.rect(L, y - 16, WIDTH, 23, TINT, 4)
        else:
            self.line(L, y + 9, R, y + 9)
        for i, (x, s) in enumerate(zip(cols, labels, strict=True)):
            self.text(
                x,
                y,
                s,
                9.3 if header else 10.6,
                "Strong" if header or i == 0 else "Body",
                MUTED if header else INK,
                "right" if i else "left",
            )

    def takeaway(self, num, y, name, detail):
        x = L + 36
        self.rect(L, y - 14, 24, 24, TINT, 12)
        self.text(L + 12, y + 1, str(num), 10.6, "Title", BLUE, "center")
        self.text(x, y, name, 11.8, "Strong")
        return self.para(x, y + 18, R - x, detail, 10.4, 14.6)

    def finish(self):
        assert self.page == COUNT
        self.c.showPage()
        self.c.save()


def overview(p):
    p.start(
        "01   /   Start here",
        "A shelf visit, explained",
        "Look at the red patch on the upper shelf. From the heatmap alone, which drink would you expect to see in the shopper’s hand at the end?",
    )
    p.image(DOC / "images/encounter-report.png", L, 160, WIDTH, (40, 84, 1240, 846))
    p.heading(550, "The answer is in the sequence.")
    p.para(
        L,
        572,
        WIDTH,
        "The shopper picks up the red can and puts it back. The green can is still in hand when the clip ends. The heatmap tells us where several estimated looks land. Following the cans tells us what the shopper actually did.",
    )
    p.columns(
        647,
        (
            "To see it in one minute",
            "Open Sightline.html in Chrome or Edge. Play the example, choose Put back, then switch to Gaze-LLE. All of these results are saved.",
        ),
        (
            "To understand the implementation",
            "Pages 2 to 5 walk through a report. Pages 6 and 7 explain the models and data flow. Pages 8 to 11 cover the evidence and the demo.",
        ),
    )
    p.source(
        "Shown above    /    Film A, a 12-second 3D animation with recorded GPT-6.3 Astra API results."
    )


def submitting(p):
    p.start(
        "02   /   Using the installed app",
        "Run a video without marking frames",
        "On Windows, open Start Sightline.cmd in the project folder and keep its window open. The installed dashboard starts on Analyze.",
    )
    p.image(DOC / "images/encounter-analyze.png", L, 159, WIDTH, (30, 84, 1260, 600))
    p.takeaway(
        1,
        438,
        "Choose a video or drop it on the left.",
        "Use an MP4, MOV or WebM lasting 1 to 45 seconds and up to 80 MiB. A fixed view of one shopper works best. Record the eyes, hands and shelf before the reach and through the end.",
    )
    p.takeaway(
        2,
        511,
        "Check the silent preview and choose your models.",
        "Give the report a short name. Choose Gaze-LLE to process on this computer. To add product actions, connect OpenAI and select Astra. Choose Native video for the full clip.",
    )
    p.takeaway(
        3,
        585,
        "Approve any external processing, then run.",
        "Select “Run both models” to start two independent jobs. You can leave the page and return through History. Replays are free. “Analyze again” opens a fresh preview.",
    )
    p.note(
        648,
        89,
        "Before sending a video",
        "Only use footage you have permission to share. Removing sound still leaves faces in the frames. The API is metered. Start with the saved example if you only want to explore the report.",
    )
    p.source(
        "A browser-only copy of Sightline.html can replay the examples. New reports require the installed dashboard."
    )


def gaze(p, film, reference, metrics):
    p.start(
        "03   /   Attention",
        "The head is the starting point",
        "A detector finds the shopper’s head. The gaze model then estimates a location in the whole picture. Those are two different positions.",
    )
    i = 2
    head = film["local"]["gaze"][i]
    target = reference["gaze"][i]
    astra = film["video"]["result"]["gaze"][i]
    assert (
        head["ms"]
        == target["ms"]
        == astra["ms"]
        == film["video"]["result"]["video"]["gaze_ms"][i]
        == 2167
    )
    frame = round(head["ms"] * 24 / 1000)
    x, y, w, h = L, 160, WIDTH, WIDTH * 720 / 1280
    p.image(CAPTURE / f"motion-{frame:03}.jpg", x, y, w)
    x1, y1, x2, y2 = head["head"]
    for color, stroke in [(INK, 3), (WHITE, 1.6)]:
        p.c.setLineWidth(stroke)
        p.c.setStrokeColor(HexColor(color))
        p.c.roundRect(x + x1 * w, H - y - y2 * h, (x2 - x1) * w, (y2 - y1) * h, 3, fill=0, stroke=1)

    def label(left, top, width, s, color):
        p.rect(left, top, width, 21, color, 4)
        p.text(left + width / 2, top + 14, s, 9.1, "Strong", WHITE, "center", width - 4)

    label(L + w * x1 - 5, y + 5, 94, "Detected head", INK)
    u, v = L + w * head["x"], y + h * head["y"]
    p.line(u + 6, v - 5, u + 46, v - 37, WHITE, 2)
    label(u + 36, v - 52, 119, "Gaze-LLE estimate", TEAL)
    p.c.setStrokeColor(HexColor(WHITE))
    p.c.setLineWidth(2)
    p.c.setFillColor(HexColor(TEAL))
    p.c.circle(u, H - v, 6, fill=1, stroke=1)
    p.text(
        L,
        469,
        "Film A    /    Sample 3 at 2.17 seconds    /    Original frame with annotations from the saved local result",
        8.85,
        "Body",
        MUTED,
    )
    p.heading(507, "Check this estimate yourself")

    def error(item):
        return round(math.hypot((item["x"] - target["x"]) * 1280, (item["y"] - target["y"]) * 720))

    p.para(
        L,
        529,
        WIDTH,
        f"Open film A, select Gaze-LLE and press 3. The app adds a diamond at the target used to animate the eyes. The local estimate lands {error(head)} pixels away in a 1,280 by 720 image. Switch to Astra video and the gap on this same frame is {error(astra)} pixels. Lower means closer to the scripted target.",
    )
    shared = metrics["films"]["A"]["gaze"]
    p.note(
        600,
        94,
        "One frame can give the opposite impression",
        f"Across the {shared['common']} exact frames in A where all three methods placed a point, the average gap was {shared['methods']['local']['same_frame_mean_px']:.1f} pixels for Gaze-LLE, {shared['methods']['video']['same_frame_mean_px']:.1f} for Astra video and {shared['methods']['stills']['same_frame_mean_px']:.1f} for Astra stills. These are seven related moments from one animation.",
        TEAL,
    )
    p.para(
        L,
        721,
        WIDTH,
        "In an ordinary recording there is no scripted target. A clear-looking point can still be wrong. When the camera moves, the app can withhold the heatmap and show individual samples.",
        10.1,
        14.2,
    )
    p.source(
        "Sources    /    Film A script and video-study.json    /    Head and point overlays use the stored coordinates."
    )


def evidence(p, film):
    p.start(
        "04   /   Actions",
        "Read the product path",
        "Select Put back, then move through the evidence pictures. Watch the can relative to the edge of the shelf. A hand in front of the can is not enough to establish a pickup.",
    )
    events = film["video"]["result"]["events"]
    returned = next(e for e in events if e["kind"] == "return")
    held = next(e for e in events if e["kind"] == "held")
    assert returned["evidence_ms"] == [5250, 6000, 6500, 7000, 7250, 7500] and held["ms"] == 11917
    views = [
        (5250, "Red is out in front."),
        (6500, "The hand brings it back."),
        (7500, "Red is on the shelf."),
        (11917, "Green remains in hand."),
    ]
    w = (WIDTH - 14) / 2
    for i, (ms, s) in enumerate(views):
        x = L + (i % 2) * (w + 14)
        y = 160 + i // 2 * 184
        bottom = p.image(CAPTURE / f"motion-{round(ms * 24 / 1000):03}.jpg", x, y, w)
        p.text(x, bottom + 18, f"{ms / 1000:.2f} s", 9.3, "Strong", BLUE)
        p.text(x + 48, bottom + 18, s, 9.8, "Strong", limit=w - 48)
    p.heading(548, "What the report counted")
    p.columns(
        578,
        (
            "2 pickups    /    1 put-back",
            "The red can left its opening and returned. The green can left a different opening. A newly visible gap is a separate observation.",
        ),
        (
            "1 item held at the end",
            "Only the last displayed frame can support this label. A clip that ends with the hand hidden should leave the outcome unresolved.",
        ),
    )
    p.note(
        670,
        79,
        "An inspection is a model interpretation",
        "Astra also described the shopper inspecting the green can. The script marks the last action as a hold. Review the movement before treating it as a separate inspection.",
    )
    p.source(
        "Film A    /    First three frames from the return evidence. The last comes from the separate final-hold observation."
    )


def controls(p, films):
    p.start(
        "05   /   An experiment",
        "Can the same ending hide a pickup?",
        "In Experiments, choose End and compare films C and D. Then select 15.25 s. Look for the empty opening behind the red can.",
    )
    w = (WIDTH - 14) / 2
    for i, (key, title) in enumerate(
        [("c", "Film C    /    Taken out and returned"), ("d", "Film D    /    Gripped in place")]
    ):
        x = L + i * (w + 14)
        p.text(x, 176, title, 11.4, "Strong", BLUE if i == 0 else TEAL, limit=w)
        for j, (view, t, s) in enumerate(
            [
                ("end", "17.92 s", "Back on the shelf" if not i else "Still on the shelf"),
                ("grasp", "15.25 s", "The can clears the shelf" if not i else "The can stays seated"),
            ]
        ):
            y = 189 + j * 177
            bottom = p.image(DEMO / f"repeat-{key}-{view}.webp", x, y, w)
            p.text(x, bottom + 16, t, 9.4, "Strong", MUTED)
            p.text(x + 49, bottom + 16, s, 9.7, "Strong", limit=w - 49)
    p.heading(565, "The hand also fell short twice.")
    events = films["C"]["video"]["result"]["events"]
    ticks = [e["ms"] for e in events if e["kind"] == "attempt"]
    assert ticks == [2250, 8000]
    p.para(
        L,
        586,
        WIDTH,
        "Open Video under C. Select Reached short at 2.25 s and 8.00 s. Each label needs an extended hand and a separate withdrawal. Counting successive frames would count the same effort more than once.",
    )
    p.note(
        646,
        97,
        "What would be useful to a retailer?",
        "Repeated short reaches could prompt a check of the display height or clearance. The pictures do not show why someone stopped. Check the shelf and camera view before making any change.",
        TEAL,
    )
    p.source(
        "Both films use the same camera, display and early movements. These two visits are scripted controls."
    )


def clock(p, film):
    p.start(
        "06   /   Native video",
        "Twelve samples or twelve per second?",
        "Sightline prepares 12 frames per second of video. It asks about apparent gaze at 12 moments across the whole visit, regardless of the clip’s length.",
    )
    times = film["video"]["result"]["video"]
    ticks = film["video"]["result"]["gaze"]
    assert len(times["full_ms"]) == 59 and times["reads"] == 4 and len(ticks) == 12
    left = L + 120
    right = R - 14
    p.rect(L, 163, WIDTH, 179, "#F5F7FD")
    for j, (title, ms, color) in enumerate(
        [
            ("144 video frames", [i * 1000 / 12 for i in range(144)], MUTED),
            ("59 frames read", times["full_ms"], BLUE),
            ("12 gaze samples", [s["ms"] for s in ticks], TEAL),
        ]
    ):
        y = 200 + j * 44
        p.text(L + 13, y + 3, title, 9.55, "Strong", color)
        p.line(left, y, right, y, "#D2D9E8", 1)
        for t in ms:
            x = left + (right - left) * t / 12000
            p.line(x, y - 9, x, y + 9, color, 0.85 if j == 0 else 1.55 if j == 1 else 2.9)
    for n in (0, 3, 6, 9, 12):
        p.text(left + (right - left) * n / 12, 323, f"{n} s", 8.35, "Strong", MUTED, "center")
    p.text(
        L,
        360,
        "Film A    /    The middle row shows distinct full frames across four reads in one metered request.",
        9.15,
        "Body",
        MUTED,
    )
    p.heading(398, "What Astra receives")
    p.para(
        L,
        420,
        WIDTH,
        "With Native video, the server uploads one silent MP4. Astra can inspect the visit at different sampling rates and revisit uncertain moments, up to eight reads. It has access to the whole movie. The middle row shows the full frames that the video reader returned.",
    )
    p.heading(504, "What Sightline checks")
    p.para(
        L,
        526,
        WIDTH,
        "For gaze, each requested time needs its own confirmed full frame within 125 milliseconds. For actions, Astra can cite any verified moment. A small timing tolerance allows the report to find the supporting image. A final hold still needs a last-frame citation.",
    )
    p.note(
        608,
        108,
        "How Selected stills works",
        "The server samples up to 36 small previews, mixing regular times with movement. Astra selects ten interior moments. The action reader gets those pictures plus the first and last. Another request estimates gaze from twelve shuffled images. Up to three calls can send 60 pictures, including repeats.",
    )
    p.source(
        "Sources    /    Film A video reads, full-frame confirmations and scheduled gaze times in video-study.json."
    )


def architecture(p):
    p.start(
        "07   /   Engineering",
        "Two models, one saved visit",
        "The local server prepares a single silent recording. Each model works independently, so neither can copy the other model’s answer.",
    )
    mid = W / 2
    w = (WIDTH - 20) / 2

    def block(x, y, width, h, title, s, color=INK, fill="#F2F5FA"):
        p.rect(x, y, width, h, fill)
        p.text(x + 14, y + 22, title, 12.1, "Strong", color, limit=width - 28)
        p.para(x + 14, y + 41, width - 28, s, 9.95, 14, end=y + h - 9)

    def branch(x, top, y2):
        p.line(x, top, x, y2, "#8394BB", 1.2)
        p.line(x - 3.2, y2 - 4, x, y2, "#8394BB", 1.2)
        p.line(x + 3.2, y2 - 4, x, y2, "#8394BB", 1.2)

    block(
        L,
        160,
        WIDTH,
        72,
        "React dashboard and local FastAPI server",
        "Choose the models and preview the recording. PyAV decodes the clip and creates the silent H.264 copy, up to 1,280 pixels on its longer side.",
    )
    a, b = L + w / 2, R - w / 2
    p.line(mid, 232, mid, 246, "#8394BB", 1.2)
    p.line(a, 246, b, 246, "#8394BB", 1.2)
    for x in [a, b]:
        branch(x, 246, 260)
        p.line(x, 395, x, 410, "#8394BB", 1.2)
    p.line(a, 410, b, 410, "#8394BB", 1.2)
    branch(mid, 410, 425)
    block(
        L,
        262,
        w,
        133,
        "On this device  /  Gaze-LLE",
        "Tinylens looks for a head in each sample. Gaze-LLE estimates a point or an offscreen target. Weak or ambiguous estimates stay off the map. OpenCV checks for camera movement.",
        TEAL,
        MINT,
    )
    block(
        R - w,
        262,
        w,
        133,
        "With approval  /  Astra",
        "One video request or a sequence of still-image requests returns structured readings. The server checks timestamps, frame references and conflicting actions before saving.",
        BLUE,
        TINT,
    )
    block(
        L,
        427,
        WIDTH,
        72,
        "SQLite and local video storage",
        "One record holds the visit. Each model has its own status and result. The report points to a shared silent movie on disk. Reopening a saved result makes no new model call.",
    )
    p.heading(537, "What if something fails?")
    p.para(
        L,
        558,
        WIDTH,
        "A Partial report preserves usable evidence from the other task. A blank pickup count means unassessed. Zero means no pickup was reported in the reviewed material. A stopped request may still cost money. An interrupted paid request does not restart automatically.",
    )
    p.heading(640, "What stays private?")
    p.para(
        L,
        661,
        WIDTH,
        "A key entered in the dashboard lives in server memory. Your browser may separately save it. The local library is unencrypted. Use a trusted computer. For video requests the app requests one-hour file expiry and attempts deletion after the call. Check the upload status in the report. Deleting the last local report for a clip releases its saved media.",
    )
    p.source(
        "Read the technical notes in docs/architecture.md, docs/api.md and SECURITY.md in the local package."
    )


def experiment(p, metrics):
    p.start(
        "08   /   Results",
        "Was full video better than stills?",
        "For product outcomes, the two workflows tied. Video needed fewer requests and cost less in this run. Selected pictures finished faster.",
    )
    video, stills = (metrics["totals"][k] for k in ["video", "stills"])
    cols = [L + 9, L + 387, R - 10]
    p.row(183, cols, ["Four generated clips per workflow", "Video", "Stills"], True)
    for i, (label, k, fmt) in enumerate(
        [
            ("Main product outcomes correct", "product_outcomes", lambda x: f"{x} / 4"),
            ("Action times inside the script interval", "matched", lambda x: f"{x} / 16"),
            ("Within 0.2 s of the interval", "tolerant", lambda x: f"{x} / 16"),
            ("Metered requests per clip", "requests", lambda x: str(x // 4)),
            ("Average processing time per clip", "elapsed_ms", lambda x: f"{x / 4000:.0f} s"),
            ("Estimated total for all four", "cost_usd", lambda x: f"${x:.2f}"),
        ]
    ):
        p.row(209 + i * 26, cols, [label, fmt(video[k]), fmt(stills[k])])
    p.para(
        L,
        371,
        WIDTH,
        "We checked product and release descriptions by hand. Only films A and B have the 16 timing labels. The four films reuse movements, a single shopper and one camera.",
        9.6,
        13.7,
        ink=MUTED,
    )
    p.heading(422, "A correct outcome with a late timestamp")
    start, end = 5.833, 6.875
    scale = (WIDTH - 56) / 3

    def pt(sec):
        return L + 28 + (sec - 5) * scale

    p.rect(L, 438, WIDTH, 109, "#F4F7FD")
    p.line(pt(5), 494, pt(8), 494, "#D5DFED", 6)
    p.line(pt(start), 494, pt(end), 494, BLUE, 7)
    p.line(pt(7.5), 478, pt(7.5), 505, ORANGE, 2)
    p.text((pt(start) + pt(end)) / 2, 469, "Scripted return", 10, "Strong", BLUE, "center")
    p.text(pt(7.5), 469, "Astra citation", 10, "Strong", ORANGE, "center")
    for time in [start, end, 7.5]:
        p.text(pt(time), 524, f"{time:.2f} s", 10.1, "Strong", BLUE if time != 7.5 else ORANGE, "center")
    p.para(
        L,
        572,
        WIDTH,
        "Film A shows the red can returning before 6.88 seconds. The picture at 7.50 seconds confirms it is back. A reviewer can understand the outcome from this evidence. A system that must trigger at the instant of return would be late.",
    )
    total = video["cost_usd"] + stills["cost_usd"]
    p.note(
        641,
        104,
        "How to explain the cost",
        f"The eight completed reports total about ${total:.2f} before credits. Earlier integration work included four failed video attempts with unknown charges. Their costs are excluded. Time, picture resolution, prompts and call count also differ between methods.",
    )
    p.source(
        "Sources    /    docs/encounter-results.md and docs/encounter-video.json    /    Estimates are not invoices."
    )


def limits(p):
    p.start(
        "09   /   Real footage",
        "Which numbers answer which question?",
        "Three checks use real people. They measure different things. The Astra results on this page came from still pictures in Codex, separate from the paid video runs.",
    )
    rows = load(DOC / "encounter-checks.json")["rows"]
    a, g = (sum(r[k]["target"] for r in rows) for k in ("astra", "local"))
    assert (len(rows), a, g) == (4, 4, 28)
    p.heading(181, "1. How often did a model place a point?")
    p.para(
        L,
        203,
        WIDTH,
        f"We selected four short clips and asked about 12 moments per clip. Gaze-LLE placed {g} of 48 points. Astra placed {a}. No eye tracker recorded the correct targets.",
    )
    for i, (x, title, color) in enumerate([(L + 170, "Astra", BLUE), (L + 348, "Gaze-LLE", TEAL)]):
        p.text(x, 252, title, 10.1, "Strong", color)
        for j, row in enumerate(rows):
            y = 277 + 24 * j
            if i == 0:
                p.text(L, y, row["scene"], 10.2, "Strong")
            n = row["astra" if i == 0 else "local"]["target"]
            for k in range(12):
                p.rect(x + k * 9.6, y - 9, 7.5, 10, color if k < n else LINE, 1.5)
            p.text(x + 123, y, f"{n}/12", 9.2, "Strong", MUTED)
    p.para(
        L,
        379,
        WIDTH,
        "Astra described a blue bag leaving the snack display even though it placed no gaze points in that scene. A visible action can be useful when the eyes are obscured.",
        10.15,
        14.4,
    )
    p.line(L, 416, R, 416)
    p.heading(447, "2. Was the predicted target correct?")
    p.para(
        L,
        469,
        WIDTH,
        "GOO-Real has annotated targets. Both methods answered 395 of 512 retail photos from 30 people. The test supplied head locations. Score only those shared answers and the result depends on the question.",
    )
    cols = [L + 10, R - 126, R - 10]
    p.row(533, cols, ["Decision on the same 395 photos", "Astra", "Gaze-LLE"], True)
    p.row(561, cols, ["Inside the marked shelf area or outside", "88.9%", "80.0%"])
    p.row(588, cols, ["Exact one of six cells or outside", "70.6%", "60.5%"])
    p.heading(638, "3. Can we locate a real reach in time?")
    long = load(DOC / "encounter-selection.json")
    picked, even = (long[s]["exact"]["matched"] for s in ["chosen", "even"])
    assert picked == 9 and even == 3 and long["labeled"] == 20
    p.para(
        L,
        660,
        WIDTH,
        f"In eight 18-second MERL Shopping clips, the selected pictures produced matches for {picked} of 20 labeled reaches. Even spacing found {even}. Selection helped, yet 11 reaches still went unmatched. This was a staged store. A reach label says nothing about a sale.",
    )
    p.source(
        "Sources    /    docs/encounter-checks.json, docs/findings.md and docs/encounter-selection.md."
    )


def native_reach(p):
    trial = load(DOC / "encounter-native-reach.json")
    stills = load(DOC / "encounter-selection.json")
    count = trial["labeled"]
    assert (trial["clips"], count) == (8, 20)
    workflows = [
        ("Full video", trial["native"], BLUE),
        ("Selected pictures", stills["chosen"], TEAL),
        ("Even spacing", stills["even"], TEAL),
    ]
    p.start(
        "10   /   Real video",
        "What did the pictures miss?",
        "Eight people shopped in a staged store. Researchers marked 20 reaches in the footage. We gave Astra the same eight 18-second clips three ways.",
    )
    p.heading(181, "How many labeled reaches did Astra find?")
    for i, (name, data, color) in enumerate(workflows):
        y = 215 + 34 * i
        hits = data["exact"]["matched"]
        p.text(L, y, name, 10.8, "Strong")
        for j in range(count):
            p.rect(L + 130 + j * 15, y - 11, 12, 13, color if j < hits else LINE, 2)
        p.text(R, y, f"{hits} of {count}", 12.3, "Strong", color, "right")
    p.para(
        L,
        314,
        WIDTH,
        "Each block represents one reach. A report counts once if the frame Astra cited falls inside the researcher’s time interval. A late frame can miss a real gesture.",
        end=349,
    )
    cols = [L + 10, R - 278, R - 200, R - 118, R - 10]
    p.row(376, cols, ["Workflow", "Missed", "Unmatched", "F1", "With ±0.2 s"], True)
    for i, (name, data, _) in enumerate(workflows):
        score = data["exact"]
        p.row(
            403 + 26 * i,
            cols,
            [
                name,
                str(score["missed"]),
                str(score["unmatched"]),
                f"{score['f1']:.2f}",
                f"{data['tolerant']['matched']} of {count}",
            ],
        )
    p.para(
        L,
        486,
        WIDTH,
        "Video reported 19 reaches. Five had no matching label. F1 balances missed reaches and extra reports. A perfect score is 1. The last column allows an extra 0.2 seconds on either side.",
        end=521,
    )
    p.columns(
        553,
        (
            "Where video helped",
            "Six reaches happened between the selected pictures. Video caught four of those. Even with a view of all 20 reaches, it still missed six under the original timing rule.",
        ),
        (
            "What the camera hid",
            "Astra left all 96 gaze samples unclear in the overhead videos. The reach reports still give us moments worth reviewing. No eye tracker recorded the shoppers’ gaze.",
        ),
    )
    p.note(
        650,
        98,
        "What this comparison supports",
        "I would start with video for actions that can happen quickly. The API answered gaze and action questions together. The Codex sessions judged actions from 12 pictures. The questions, tools and frame counts differed. We need more camera angles to see how well this transfers.",
        TEAL,
    )
    p.source(
        "MERL Shopping Dataset © 2016 Mitsubishi Electric Research Laboratories   /   Singh et al., CVPR 2016"
    )


def pitch(p):
    p.start(
        "11   /   Presenting the work",
        "A two-minute demo for Auki",
        "Start with the problem a store operator can recognize. Show one product changing position. Then show the evidence that could change your mind.",
    )
    p.rect(L, 158, WIDTH, 97, INK, 9)
    p.para(
        L + 16,
        185,
        WIDTH - 32,
        "“If a product attracts attention, what happens next? I wanted to see whether a short clip could distinguish a touch, a pickup and a return, and let someone check the answer.”",
        14.1,
        19.2,
        WHITE,
        "Strong",
        end=241,
    )
    for i, (time, title, s) in enumerate(
        [
            (
                "0:00",
                "Play film A.",
                "Ask which can is held at the end. Select Put back and show the supporting frames, including the late timestamp.",
            ),
            (
                "0:30",
                "Switch to Gaze-LLE.",
                "The local model gives a second attention map. The action fields go blank. Show one sample against its scripted target.",
            ),
            (
                "0:55",
                "Open Experiments.",
                "Compare films C and D at the end, then at 15.25 seconds. The same shelf state hides a different handling sequence.",
            ),
            (
                "1:25",
                "Explain the engineering.",
                "Both workers use one clock. A failed request can leave a useful partial report. History reopens it without running the models again.",
            ),
            (
                "1:45",
                "Show the real footage results.",
                "Video matched 14 of 20 labeled reaches. Five reports had no match. All eight visits shared one overhead camera.",
            ),
        ]
    ):
        y = 289 + i * 66
        p.text(L, y, time, 11.7, "Strong", BLUE)
        p.text(L + 57, y, title, 11.7, "Strong")
        p.para(L + 57, y + 17, WIDTH - 57, s, 10.15, 14.3, end=y + 47)
    p.note(
        611,
        103,
        "Your contribution and the role of AI",
        "Describe the product choices you made, why you insisted on testing full video, and how you challenged the evidence. Codex and its agents helped with design, implementation, research and tests. The project uses public Auki tools in its earlier photo studies. It has no private store data.",
    )
    p.text(L, 744, "For more detail", 10, "Strong", BLUE)
    p.text(
        L + 89,
        744,
        "docs/encounters.md    /    docs/encounter-results.md    /    docs/engineering.md",
        9.3,
        "Body",
        TEXT,
    )
    p.source(
        "A standalone prototype for a technical review. Use only recordings you have permission to process."
    )


def make(path):
    p = Page(path)
    films = load(DEMO / "video-study.json")["films"]
    reference = load(DEMO / "script.json")
    metrics = load(DOC / "encounter-video.json")
    assert films["A"]["sha256"] == reference["sha256"]
    overview(p)
    submitting(p)
    gaze(p, films["A"], reference, metrics)
    evidence(p, films["A"])
    controls(p, films)
    clock(p, films["A"])
    architecture(p)
    experiment(p, metrics)
    limits(p)
    native_reach(p)
    pitch(p)
    p.finish()
    pdf = PdfReader(path)
    assert len(pdf.pages) == len(pdf.outline) == COUNT
    for page, phrase in zip(
        pdf.pages,
        [
            "A shelf visit",
            "marking frames",
            "starting point",
            "Read the product path",
            "hide a pickup",
            "Twelve samples",
            "one saved visit",
            "0.2 s",
            "88.9%",
            "14 of 20",
            "demo for Auki",
        ],
        strict=True,
    ):
        assert phrase in " ".join(page.extract_text().split())
    print(f"Verified {COUNT} numbered pages and bookmarks. {path.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    make(parser.parse_args().output)
