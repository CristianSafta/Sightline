"""Seeded shot list. All frame ranges are half-open, at 12 Hz."""

from dataclasses import dataclass
from hashlib import sha256
from math import cos, exp, pi, radians, sin
from pathlib import Path
from random import Random

import numpy as np

from tools.scene.transfer.motion import ease, opening

FPS = 12
SIZE = (960, 540)
ROOT = Path(__file__).resolve().parents[3]
CACHE = ROOT / ".local/shopbench"
DATA = ROOT / "demo/shopbench"
ROWS = ("upper", "lower")
HEIGHT = (1.432, 1.22)
BASKET = np.array([0.335, 0.237, 1.008])
FLAVORS = ("apple", "orange", "berry")
COLORS = ("green", "orange", "red")
# Least-squares correction to the transfer rig's 61 mm grip on the larger
# skeleton. Fit the radial distance of each finger segment, thumb and palm.
LARGE_GRIP = np.array(
    [
        -1.054,
        -0.149,
        -0.583,
        0.181,
        -3.175,
        -0.424,
        -2.083,
        0.043,
        -0.773,
        -14.627,
        2.005,
        -3.091,
        -7.442,
        -4.152,
        2.907,
        -7.748,
        -4.829,
        5.542,
        -8.759,
        -2.559,
        1.227,
    ]
)
# 0 is the first hand destination, 1 the other slot.
STORIES = {
    "browse": (),
    "look_away": (),
    "stop_short": (("short", 0),),
    "two_misses": (("short", 0), ("short", 1)),
    "seated_grip": (("touch", 0),),
    "straighten": (("adjust", 0),),
    "quick_return": (("quick", 0),),
    "lift_and_replace": (("return", 0),),
    "take": (("hold", 0),),
    "turn_and_return": (("inspect", 0),),
    "turn_and_keep": (("study", 0),),
    "change_shelf": (("move", 0),),
    "into_basket": (("basket", 0),),
    "retry": (("short", 0), ("hold", 0)),
    "switch_after_miss": (("short", 0), ("return", 1)),
    "touch_then_take_other": (("touch", 0), ("hold", 1)),
    "return_then_grip": (("inspect", 0), ("touch", 1)),
    "return_then_take": (("inspect", 0), ("hold", 1)),
    "return_then_basket": (("return", 0), ("basket", 1)),
    "revisit_same_unit": (("return", 0), ("return", 0)),
    "two_returns": (("inspect", 0), ("return", 1)),
    "miss_grip_take": (("short", 0), ("touch", 1), ("hold", 0)),
    "two_misses_return": (("short", 0), ("short", 0), ("return", 0)),
    "two_misses_grip": (("short", 0), ("short", 0), ("touch", 0)),
}
PAIRS = {
    "return_then_take": "return_then_grip",
    "two_misses_grip": "two_misses_return",
    "take": "seated_grip",
    "turn_and_keep": "turn_and_return",
}
CAST = tuple(
    x
    for pair in zip(
        (f"Female_Adult_{i:02}" for i in (11, 4, 8, 1, 9, 15, 12, 5, 7, 14, 2, 3)),
        (f"Male_Adult_{i:02}" for i in (3, 8, 16, 6, 20, 1, 10, 2, 9, 12, 4, 11)),
        strict=True,
    )
    for x in pair
)


def identifier(*parts):
    return sha256("|".join(map(str, ("shopbench-1", *parts))).encode()).hexdigest()[:12]


def ms(frame):
    return round(frame * 1000 / FPS)


def seat(row):
    return np.array([0.40, -0.046, HEIGHT[row]])


@dataclass
class Action:
    kind: str
    row: int
    start: int
    close: int
    pull: int
    out: int
    back: int
    seat: int
    release: int
    end: int
    turn: float
    arc: float

    @property
    def destination(self):
        return 1 - self.row if self.kind == "move" else self.row

    def movement(self, f):
        """Rigid origin and hand yaw. Clear the rail before changing levels."""
        k = self.kind
        start, dest = seat(self.row), seat(self.destination)
        initial = 13 + 4 * self.row
        if k in ("short", "touch"):
            return start, initial
        if k == "adjust":
            return start, initial + 26 * ease((f - self.pull) / (self.seat - self.pull))
        out = ease((f - self.pull) / (self.out - self.pull))
        slide = ease((f - self.pull - 0.65) / (self.out - self.pull - 0.65))
        turn = ease((f - self.out) / (self.back - self.out))
        pos = start.copy()
        pos[1] += 0.164 * slide
        pos[2] += 0.014 * ease((f - self.pull) / 2.4)
        beta = initial - 13 * out
        if f >= self.out:
            if k == "basket":
                down = ease((f - self.out) / (self.seat - self.out))
                across = ease((f - self.out) / ((self.seat - self.out) * 0.61))
                pos[:2] += (BASKET[:2] - pos[:2]) * across
                pos[2] += (BASKET[2] - pos[2]) * down
                beta += 9 * down
            elif k in ("inspect", "study", "hold"):
                show = k != "hold"
                phase = (f - self.out) / (self.back - self.out)
                w = ease(phase / (0.36 if show else 0.67)) - (
                    ease(phase * 3.2 - 2.2) if k == "inspect" else 0
                )
                pos[0] -= (0.024 + 0.006 * sin(0.47 * f)) * w
                pos[1] += (0.073 if show else 0.079) * w
                pos[2] += ((1.353 if show else 1.167) - pos[2] + 0.006 * sin(0.38 * f)) * w
                beta += ((-11 + self.turn * ease((phase - 0.26) / 0.4)) if show else 12) * w
            elif k == "move":
                pos[2] += (dest[2] - start[2]) * turn
                beta += (self.destination - self.row) * 4 * turn
            else:
                pos[1] += 0.008 * sin(turn * pi)
        if f >= self.back and k not in ("hold", "study", "basket"):
            put = ease((f - self.back) / (self.seat - self.back - 1.2))
            pos[1] -= 0.164 * put
            pos[2] -= 0.014 * ease((f - self.seat + 2.8) / 2.8)
            beta += 13 * put
        return pos, beta

    def events(self):
        a, c, p, b, s = self.start, self.close, self.pull, self.back, self.seat
        if self.kind == "short":
            yield "attempt", a + (c - a) // 2, self.release + 2
            return
        yield "reach", a, c + 1
        yield "touch", c, p + 1 if self.kind != "touch" else self.release + 1
        if self.kind == "touch":
            return
        if self.kind == "adjust":
            yield "adjust", p + 1, self.release + 2
            return
        yield "lift", p + 1, self.out + 2
        if self.kind in ("study", "inspect"):
            yield "inspect", self.out + 2, b + 1
        if self.kind not in ("study", "hold"):
            outcome = {"move": "misplaced", "basket": "basket"}.get(self.kind, "return")
            yield outcome, s, self.end + 1


class Visit:
    def __init__(self, person, story):
        self.person, self.scenario = person, story
        self.shopper = f"S{person + 1:02}"
        self.split = "dev" if person < 6 else "test"
        self.rig = CAST[person]
        self.id = identifier(person, story)
        family = PAIRS.get(story, story)
        self.pair = identifier(person, family, "pair") if family in PAIRS.values() else None
        i = list(STORIES).index(family)
        rand = Random(identifier(person, family))
        self.phase = rand.uniform(0, 2 * pi)
        self.style = rand.uniform(0.78, 1.18)
        self.lean = rand.uniform(1.8, 4.7)
        self.mirror = bool((person // 3 + i) % 2)
        self.camera = (person + i * 5) % 6
        self.yaw = (38, 51, 60, 44, 55, 41)[self.camera] + rand.uniform(-3, 3)
        self.elevation = (4, 11, 17, 24, 5, 13)[self.camera] + rand.uniform(-1.5, 1.5)
        self.light = ("daylight", "warm", "cool", "dim")[(person // 2 + i) % 4]
        self.decor = (person + i) % 3
        self.basket = "basket" in story
        self.crowded = (person + i) % 5 == 0 and story != "change_shelf"
        self.oblique = (person + 2 * i) % 7 == 0
        self.steady = (person + i * 2) % 5 == 1
        self.first = (person // 2 + person + i // 2) % 2
        self.opening = self.first ^ ((person // 2 + i) % 2) if story != "change_shelf" else self.first
        flavors = rand.sample(range(3), 2)
        self.products = {}
        for row, flavor in enumerate(flavors):
            if story == "change_shelf" and row != self.first:
                continue
            bottle = (i + person + row) % 3 == 1
            color, key = COLORS[flavor], FLAVORS[flavor]
            pack = "bottle" if bottle else "can"
            self.products[row] = dict(
                id=key,
                name=key.title() + " " + pack,
                aliases=sorted(
                    {
                        key,
                        key + " " + pack,
                        color,
                        color + " " + pack,
                        color + " drink",
                        color + " " + key + " " + pack,
                    }
                ),
                initial=ROWS[row],
                final=ROWS[row],
                package=pack,
                color=color,
            )
        self.actions = []
        self.events = []
        self.looks = [(0, self.opening)]
        self.fork = None
        start = rand.randint(12, 22)
        for j, (kind, relative) in enumerate(STORIES[story]):
            row = relative ^ self.first
            speed = rand.uniform(0.82, 1.20)

            def duration(n, speed=speed):
                return max(2, round(n * speed))

            arc = rand.uniform(0.017, 0.036)
            turn = rand.uniform(26, 35)
            close = start + duration(rand.randint(13, 18))
            pull = close + rand.randint(3, 6)
            out = pull + duration(5 if kind == "quick" else 9)
            back = out + duration(
                {"inspect": 22, "study": 22, "basket": 7, "move": 11, "hold": 12}.get(kind, 4)
            )
            seated = back + duration(5 if kind == "quick" else 10)
            if kind == "short":
                seated = close + rand.randint(1, 4)
            if kind == "touch":
                seated = pull + rand.randint(1, 6)
            if kind == "adjust":
                seated = pull + duration(9)
            release = seated + rand.randint(2, 4)
            end = release + duration(13)
            if kind in ("hold", "study"):
                end = back + rand.randint(2, 5)
                release = end + 30
            action = Action(kind, row, start, close, pull, out, back, seated, release, end, turn, arc)
            self.actions.append(action)
            gaze_at = start + (
                1 + int(self.phase * 2) % 5 if j == 0 and self.opening != row and person % 3 else -4
            )
            if self.looks[-1][1] != row:
                self.looks.append((gaze_at, row))
            if self.pair and j == len(STORIES[story]) - 1:
                self.fork = action.out + 1 if family == "turn_and_return" else pull + 1
            for label, a, b in action.events():
                self.events.append(dict(kind=label, product=self.key(row), start_ms=ms(a), end_ms=ms(b)))
            if kind in ("hold", "study", "basket", "move"):
                self.products[row]["final"] = {"basket": "basket", "move": ROWS[1 - row]}.get(
                    kind, "hand"
                )
            start = end + rand.randint(4, 10)
        self.frames = start + rand.randint(3, 8)
        if self.pair:
            # Counterfactuals keep their duration and first decision point.
            # Do not let a model identify the ending by counting input frames.
            self.frames = self.fork + int(40 * self.style) + (29 if family == "turn_and_return" else 23)
            if self.actions[-1].kind in ("hold", "study"):
                self.actions[-1].release = self.frames + 1
        if not self.actions:
            self.frames = rand.randint(58, 87)
            self.looks.extend(
                [
                    (15, 1 - self.opening),
                    (31, None if story == "look_away" else self.opening),
                    (self.frames - 13, self.opening if story == "look_away" else 1 - self.opening),
                ]
            )
        elif self.actions[-1].kind in ("hold", "study"):
            self.events.append(
                dict(
                    kind="held",
                    product=self.key(self.actions[-1].row),
                    start_ms=ms(self.frames - 1),
                    end_ms=ms(self.frames),
                )
            )
        elif len(self.products) > 1 and not self.basket and person % 2:
            self.looks.append((self.actions[-1].end, 1 - self.actions[-1].row))
        self.blinks = [
            17 + (person * 3 + i) % 14,
            55 + (person + i) % 17,
            111 + i % 18,
            157 + person % 15,
        ]
        self.tags = [
            self.light,
            "mirrored" if self.mirror else "standard",
            "high_view" if self.elevation > 15 else "side_view",
        ]
        if self.actions:
            self.tags += [
                "look_matches" if self.opening == self.first else "look_crosses",
                ROWS[self.first],
            ]
        for flag, tag in (
            (self.oblique, "partial_occlusion"),
            (self.crowded, "rear_duplicate"),
            (self.steady, "small_head_turn"),
            (self.pair, "paired"),
            (len(self.actions) > 1, "multi_action"),
            (not any(e["kind"] == "lift" for e in self.events), "no_lift"),
            (any(p["package"] == "bottle" for p in self.products.values()), "bottle"),
        ):
            if flag:
                self.tags.append(tag)

    def key(self, row):
        return self.products[row]["id"] if row is not None else None

    def target(self, frame, objects, head=False):
        def point(row):
            if row is None:
                return np.array([-1.2, 0.53, 1.86])
            return objects[row][0] + np.array([0.021, 0.021, 0.096])

        row = self.opening
        for tick, dest in self.looks[1:]:
            start = tick - 1
            if frame < start:
                break
            n = 6 if head else 2
            if frame < start + n:
                w = ease((frame - start) / n)
                return (1 - w) * point(row) + w * point(dest), "ignore", None
            row = dest
        return point(row), ("away" if row is None else "target"), self.key(row)

    def rest_wrist(self, f):
        t = f / FPS
        return np.array(
            [
                0.428 + 0.011 * sin(2 * t + self.phase),
                0.322 + 0.012 * sin(1.5 * t),
                1.121 + 0.009 * sin(2 * t),
            ]
        )

    def pose(self, f):
        """Use one control stream for rigid bodies, fingers and the answer key."""
        objects = {r: (seat(r), 27.0 - r * 4) for r in self.products}
        active = None
        for a in self.actions:
            if f < a.start:
                break
            pos, beta = a.movement(f)
            objects[a.row] = (pos, 40 - beta)
            active = a if f <= a.end or a.kind in ("hold", "study") else None
        rest = self.rest_wrist(f)
        if self.basket and f > self.actions[-1].release:
            # Recover above the rim, keeping the fingers away from the unit
            # once it has been set down. The cart occupies the old rest pose.
            rest += [0.085, 0.02, 0.112]
        params = opening(1.0)
        params[9:] *= 1.6
        wrist, angle, pole, effort = rest, 20.0, 40.0, 0.0
        if active:
            a = active
            incoming = f <= a.close
            span = a.close - a.start if incoming else max(1, a.end - a.release)
            track = ease((f - a.start) / span) if incoming else 1 - ease((f - a.release) / span)
            short = a.kind == "short"
            effort = track * (0.83 if short else 1.0)
            pos, beta = a.movement(f)
            opening_amount = (1 - effort) ** 0.79
            p = opening(opening_amount)
            if self.rig.startswith("Male"):
                p += LARGE_GRIP * (1 - opening_amount)
            w = 1 - (1 - track) ** 1.65
            params = (1 - w) * params + w * p
            angle = (1 - w) * angle + w * (beta - opening_amount * 10)
            pole += (13 + 7 * a.row) * track - 6 * max(0, (pos[1] + 0.046) / 0.24)
            u = radians(angle)
            x, y = p[:2] / 1000
            grip = pos + [cos(u) * x + sin(u) * y, -sin(u) * x + cos(u) * y, 0.052]
            if short:
                grip[1] += 0.126 + 0.014 * sin(self.phase)
            # Distinct approach and recovery arcs.
            arc = 4 * track * (1 - track)
            grip[0] -= a.arc * arc * (1 if incoming else 0.44)
            grip[2] += arc * (0.043 if incoming else -0.006)
            if a.kind == "basket" and f > a.release:
                grip[2] += arc * 0.18
                grip[0] -= arc * 0.019
            wrist = (1 - w) * rest + w * grip
        point, state, key = self.target(f, objects)
        head = self.target(f, objects, True)[0]
        blink = max(exp(-(((f - b) / 0.85) ** 2)) for b in self.blinks)
        if blink > 0.24:
            state, key = "ignore", None
        return dict(
            objects=objects,
            wrist=wrist,
            angle=angle,
            pole=pole,
            params=params,
            effort=effort,
            point=point,
            head=head,
            state=state,
            key=key,
            blink=blink,
        )


def visits():
    for i in range(len(CAST)):
        for story in STORIES:
            yield Visit(i, story)
