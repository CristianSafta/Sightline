"""Original wrap, carton, cap and price strip artwork for the demo bay."""

from math import cos, sin, tau
from random import Random

import resvg_py
from design import CACHE, NAMES

CREAM = "#fff8db"
INK = "#141e26"
DISPLAY = "DM Serif Display"
BLOCK = "Anton"
FRUIT = [
    ("#299364", "#c9ec68", "#123c27", "APPLE"),
    ("#ec5529", "#ffb823", "#8c2009", "ORANGE"),
    ("#b01c40", "#fa7188", "#670d33", "BERRY"),
]
CARTON = [
    ("#9fcad7", "#214476", "#dea14c", "Oat"),
    ("#f1ce91", "#8c4026", "#f88755", "Almond"),
    ("#8ccdbb", "#15463f", "#67a444", "Coconut"),
]


def draw(name, w, h, fill, body):
    markup = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}">'
        f'<rect width="{w}" height="{h}" fill="{fill}"/>{body}</svg>'
    )
    (CACHE / f"{name}.png").write_bytes(
        resvg_py.svg_to_bytes(
            svg_string=markup,
            skip_system_fonts=True,
            font_files=[str(f) for f in sorted(CACHE.glob("*.ttf"))],
        )
    )


def text(x, y, s, size, color, family="Barlow Condensed", spacing=0, anchor="middle"):
    return (
        f'<text x="{x}" y="{y}" fill="{color}" text-anchor="{anchor}" '
        f'font-family="{family}" font-size="{size}" letter-spacing="{spacing}">{s}</text>'
    )


def box(x, y, w, h, color):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}"/>'


def code(seed, x, y, width, height, color=INK):
    rng = Random(seed)
    return "".join(
        box(x + i * width / 89, y, width / 89, height, color) for i in range(89) if rng.random() < 0.54
    )


def fruit_motif(index, radius, x, y):
    shade, peel, ink, _ = FRUIT[index]
    shapes = [f'<g transform="translate({x} {y}) scale({radius / 100}) rotate(-16)">']
    shapes.append(f'<path fill="{ink}" d="M4 -80 Q-10 -154 -87 -141 Q-69 -76 4 -80 Z"/>')
    shapes.append('<path fill="#19572e" d="M-10 -80 Q19 -167 89 -152 Q81 -87 -10 -80 Z"/>')
    if index == 2:
        for row in range(5):
            for col in range(6 - row):
                shapes.append(
                    f'<circle fill="{ink}" cx="{(col - 2.5 + 0.5 * row) * 30}" cy="{row * 34 - 75}" r="25"/>'
                )
                shapes.append(
                    f'<circle fill="{peel}" cx="{(col - 2.5 + 0.5 * row) * 30}" cy="{row * 34 - 78}" r="21"/>'
                )
                shapes.append(
                    f'<circle fill="{CREAM}" cx="{(col - 2.5 + 0.5 * row) * 30 - 3}" cy="{row * 34 - 84}" r="4"/>'
                )
    elif index == 1:
        shapes.append(f'<circle r="99" fill="{peel}"/><circle r="90" fill="{CREAM}"/>')
        for i in range(10):
            shapes.append(
                f'<path transform="rotate({36 * i})" fill="{shade}" d="M0 -3 L-21 -77 Q-2 -85 21 -77Z"/>'
            )
    else:
        shapes.append(
            f'<path fill="{peel}" d="M0 -76 C-111 -134 -130 12 -62 83 Q-40 99 0 84 Q34 100 60 82 C125 24 114 -121 0 -76 Z"/>'
        )
        shapes.append(
            f'<path fill="{CREAM}" d="M0 -65 C-83 -87 -92 10 -45 66 Q-19 79 0 70 Q35 86 51 57 C100 -12 75 -91 0 -65 Z"/>'
        )
        for d in (-1, 1):
            shapes.append(
                f'<ellipse fill="{ink}" rx="7" ry="16" cx="{d * 14}" cy="0" transform="rotate({d * 22})"/>'
            )
    return "".join(shapes) + "</g>"


def drink(i, tall):
    base, alt, ink, name = FRUIT[i]
    w, h = 1024, 640
    bits = []
    for x in (233, 745):
        for k in range(12):
            y = 367 + int(73 * sin(k * tau / 12))
            bits.append(
                f'<circle cx="{x + 110 * cos(k * tau / 12)}" cy="{y}" r="{4 + k % 4}" fill="{alt}"/>'
            )
        bits.extend(
            (
                text(x, 56, "COLD  PRESSED" if not tall else "S P A R K L I N G", 22, CREAM, spacing=2),
                text(x, 164, "pulp.", 146, CREAM, DISPLAY, -4),
                text(x, 250, name, 39, ink if tall else CREAM, BLOCK, 5),
                fruit_motif(i, 100, x, 424),
                text(x, 582, "REAL FRUIT   •   330 mL", 23, CREAM, spacing=1),
            )
        )
    bits.append(box(456, 60, 93, 474, CREAM))
    bits.append(text(502, 97, "INFO", 27, ink, BLOCK))
    bits.append(code(i, 465, 445, 71, 62, ink))
    bits += [box(465, 120 + j * 9, 65 - (j % 5) * 3, 3, ink) for j in range(34)]
    bits.append(box(0, 0, w, 13, alt))
    bits.append(box(0, h - 18, w, 18, ink))
    draw(f"fruit{i}_{int(tall)}", w, h, base, "".join(bits))


def carton(i):
    bg, fg, accent, label = CARTON[i]
    body = "".join(
        (
            box(0, 0, 430, 18, fg),
            text(215, 83, "DAIRY FREE", 28, fg, spacing=6),
            text(215, 213, label, [178, 111, 99][i], fg, DISPLAY, -5),
            text(215, 275, "M I L K", 43, fg, BLOCK),
            f'<circle fill="{accent}" cx="212" cy="475" r="168"/>',
            '<path fill="#fffae6" d="M0 473 C135 301 182 503 321 382 Q425 298 446 260 L440 720 L0 720Z"/>',
            f'<path fill="{fg}" d="M0 655 Q129 730 403 571 L435 550 L435 880 L0 880Z"/>',
            text(219, 563, "field", 153, fg, DISPLAY, -4),
            text(140, 598, "ORIGINAL", 24, fg, spacing=4),
            text(215, 756, "BARISTA SERIES", 44, CREAM, BLOCK, 2),
            text(215, 821, "500 mL    •    PLANT BASED", 23, CREAM, spacing=3),
        )
    )
    draw(f"carton{i}", 430, 870, bg, body)
    side = [
        box(22, 28, 386, 817, CREAM),
        text(215, 120, "field", 92, fg, DISPLAY),
        text(215, 192, "NUTRITION", 53, fg, BLOCK, 2),
    ]
    for row in range(12):
        y = 235 + row * 34
        side.extend(
            (
                box(52, y, 308, 2, fg),
                box(52, y + 11, 75 + 17 * (row % 6), 8, fg),
                box(296, y + 11, 64, 9, fg),
            )
        )
    side.append(code(i, 83, 684, 264, 108))
    draw(f"side{i}", 430, 870, bg, "".join(side))


def tag(i, name):
    amount = [16, 18, 19, 23, 24, 25][i]
    draw(
        f"tag{i}",
        400,
        128,
        "#faf9eb",
        "".join(
            (
                text(17, 39, name.upper(), 32, INK, anchor="start"),
                text(17, 64, "CHILLED  /  01", 17, INK, spacing=4, anchor="start"),
                code(21 * i, 16, 76, 138, 38),
                text(267, 109, f"${amount}", 93, INK, BLOCK),
                text(368, 79, "50", 42, INK, BLOCK),
                box(344, 89, 49, 5, INK),
            )
        ),
    )


def margin(index):
    # Use different packaging outside the measured bay so the reference
    # products are easy to distinguish from stock on the neighbouring shelves.
    bg, ink, flavor = [
        ("#e4d5b3", "#413423", "LATTE"),
        ("#294234", "#fff7d4", "MATCHA"),
        ("#582f1d", "#fff3cd", "COCOA"),
    ][index]
    bits = []
    for x in (233, 745):
        bits.extend(
            (
                text(x, 93, "CHILLED BREW", 34, ink, spacing=4),
                text(x, 300, "drip", 170, ink, DISPLAY, -3),
                box(x - 106, 371, 212, 3, ink),
                text(x, 481, flavor, 87, ink, BLOCK, 4),
                text(x, 570, "250 mL", 27, ink),
            )
        )
    bits.extend((box(475, 40, 60, 528, CREAM), code(index, 482, 406, 46, 100)))
    draw(f"margin{index}", 1024, 640, bg, "".join(bits))


def build():
    for index in range(3):
        drink(index, True)
        drink(index, False)
        carton(index)
        margin(index)
    for index, name in enumerate(NAMES.values()):
        tag(index, name)


if __name__ == "__main__":
    build()
