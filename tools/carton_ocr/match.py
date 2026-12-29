"""Frozen word matcher. Inputs contain only the supplied options and OCR lines."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal

from .reader import Line

GOD = "God Morgon juice"
TROP = "Tropicana juice"
MILK = "Arla milk"
YOGHURT = "Arla yoghurt"
LEXICON = {
    GOD: "apple äpple|orange apelsin|red röd|grapefruit grapefrukt|only enbart",
    TROP: "pressed|apple|golden|grapefruit|smooth|orange|mandarin|morning",
    MILK: "organic ekologisk eko|laktosfri lactosefree|regular vanlig|standardmjölk",
    YOGHURT: "mild|vanilla vanilj|plain naturell",
}
ALIASES = {
    family: {word: group.split()[0] for group in groups.split("|") for word in group.split()}
    for family, groups in LEXICON.items()
}


@dataclass(frozen=True)
class Choice:
    guess: str
    accept: bool
    rank: float
    tie: bool


def options(prompt: bytes) -> tuple[str, list[set[str]]]:
    paragraph = prompt.decode("ascii").split("\n\n")[0]
    family = paragraph.removeprefix("The photograph is about one carton of ").split(".")[0]
    if family not in ALIASES:
        raise ValueError("Unsupported family")
    answers = paragraph.split("missing from this list. ")[-1].removesuffix(".").split(" | ")
    if len(answers) != (2 if family == YOGHURT else 3):
        raise ValueError("Missing option")
    names = []
    for letter, answer in zip("ABC"[: len(answers)], answers, strict=True):
        code, name = answer.split(" = ")
        required = cues(family, name)
        if family == GOD and {"red", "grapefruit"} <= required:
            required = (required - {"red", "grapefruit"}) | {"red grapefruit"}
        if family == MILK and required == {"regular", "3%"}:
            required = {"standardmjölk", "3%"}
        if code != letter or len(required) < 2 or required in names:
            raise ValueError("Invalid option")
        names.append(required)
    return family, names


def cues(family: str, text: str) -> set[str]:
    text = unicodedata.normalize("NFC", text).casefold()
    text = re.sub(r"(?<=\d)\s*([,.])\s*(?=\d)", ".", text)
    words = re.findall(r"[^\W\d_]+", text)
    dictionary = ALIASES[family]
    found = set()
    i = 0
    while i < len(words):
        compound = "".join(words[i : i + 2])
        if i + 1 < len(words) and compound in dictionary:
            found.add(dictionary[compound])
            i += 2
        else:
            if words[i] in dictionary:
                found.add(dictionary[words[i]])
            i += 1
    if family in (MILK, YOGHURT):
        for value in re.findall(r"(?<![\d.,])\d+(?:\.\d+)?(?=\s*%)", text):
            found.add(f"{Decimal(value).normalize():f}%")
    if family == GOD and re.search(r"(?<![\d.,])100\s*%\s*(apple|äpple|orange|apelsin|red|röd)\b", text):
        found.add("only")
    if family == MILK and any(w in {"mellanmjölk", "mellanmjölkdryck"} for w in words):
        found.add("medium")
    if found and {"ej", "inte", "not"}.intersection(words):
        found.add("negated")
    return found


@dataclass(frozen=True)
class Evidence:
    left: int
    top: int
    right: int
    bottom: int
    keys: set[str]
    score: float


def _aligned(a: Evidence, b: Evidence) -> bool:
    overlap = min(a.right, b.right) - max(a.left, b.left)
    return 2 * overlap >= min(a.right - a.left, b.right - b.left)


def _groups(family: str, width: int, height: int, lines: list[Line]):
    kept = []
    for line in lines:
        xs, ys = zip(*line.polygon, strict=True)
        box = Evidence(min(xs), min(ys), max(xs), max(ys), cues(family, line.text), line.score)
        x, y = (box.left + box.right) / (2 * width), (box.top + box.bottom) / (2 * height)
        if box.score >= 0.60 and 0.25 <= x <= 0.75 and 0.10 <= y <= 0.90 and box.keys:
            kept.append(box)

    def adjacent(a, b):
        gap = max(a.top, b.top) - min(a.bottom, b.bottom)
        return _aligned(a, b) and gap <= max(a.bottom - a.top, b.bottom - b.top)

    groups = []
    while kept:
        group = [kept.pop()]
        for item in group:
            for index in reversed(range(len(kept))):
                if adjacent(item, kept[index]):
                    group.append(kept.pop(index))
        groups.append(group)

    # A yoghurt name and the percentage near its base can be far apart.
    if len(groups) == 2:
        for first, other in (groups, groups[::-1]):
            if (
                len(first) == 1
                and len(first[0].keys) == 1
                and next(iter(first[0].keys)).endswith("%")
                and all(not k.endswith("%") for b in other for k in b.keys)
                and any(_aligned(first[0], b) for b in other)
            ):
                return [first + other]
    return groups


def _combine(family: str, group: list[Evidence]) -> dict[str, float]:
    signals = {}
    for item in group:
        for key in item.keys:
            signals[key] = max(item.score, signals.get(key, 0.0))
    if family == GOD and "red" in signals and "grapefruit" in signals:
        signals["red grapefruit"] = min(signals.pop("red"), signals.pop("grapefruit"))
    return signals


def choose(prompt: bytes, width: int, height: int, lines: list[Line]) -> Choice:
    family, names = options(prompt)
    observations = [_combine(family, group) for group in _groups(family, width, height, lines)]
    if not observations:
        return Choice("A", False, 0.0, True)
    scores = [
        max(sum(group.get(k, 0.0) for k in sorted(name)) / len(name) for group in observations)
        for name in names
    ]
    first, second = sorted(range(len(names)), key=scores.__getitem__, reverse=True)[:2]
    gap = scores[first] - scores[second]
    group = observations[0]
    winner = names[first]
    compatible = winner | ({"medium"} if family == MILK and "1.5%" in winner else set())
    conflict = len(observations) > 1 or not group.keys() <= compatible
    accept = not conflict and gap > 0 and all(group.get(k, 0.0) >= 0.80 for k in winner)
    tier = 2 if accept else 0 if conflict or scores[first] == 0 else 1
    return Choice("ABC"[first], accept, (2 * tier + gap) / 5, gap == 0)
