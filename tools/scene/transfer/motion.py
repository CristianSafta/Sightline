"""A short take/return motion with identical contacts at two shelf levels."""

import numpy as np

FPS = 24
SIZE = (1280, 720)
SAMPLES = 8
SEED = 417
ANCHORS = (0, 132, 32, 100, 56, 76, 66, 19, 113, 46, 86)
# Include approach and retreat. This set is closed under all four route maps.
VARIANT_FRAMES = (0, 13, 19, 32, 46, 56, 66, 76, 86, 100, 113, 119, 132)
VARIANT_ORDER = (0, 132, 32, 100, 66, 56, 76, 13, 119, 19, 113, 46, 86)
PRODUCTS = ("apple", "orange", "berry")
SPIN = 40.0
# Fixed contact solution for the pinned right hand and 61 mm can.
# First two components are x/y offset in millimetres. The remaining
# angles in degrees control the thumb and four fingers in hand.py.
GRIP = np.array(
    [
        -48.279073999942405,
        90.00554629705451,
        -10.098356914103684,
        -10.444891422516656,
        46.63653914317988,
        1.3019077804335715,
        -20.39037033890225,
        -5.517185990327052,
        -14.886374572512013,
        30.382919661060548,
        31.495859021057523,
        25.430388936035822,
        36.90187884745364,
        26.3294354892062,
        31.33131301726126,
        31.95434380231252,
        17.756738018642494,
        25.89572697050152,
        5.488551878735692,
        20.095284563114294,
        24.939644130447615,
    ]
)
ROOT = (0.70, 0.25)
SLOT_X = 0.40
SEATED = -0.046
WITHDRAW = 0.094
GRIP_Z = 0.052
BASE_Z = (1.432, 1.242)
LIFT = 0.0065


# Release path in millimetres in the hand basis. The fingers open before
# the palm backs away so the thumb and fingertips do not pass through stock.
def open_params(d, q, thumb, fold):
    a = GRIP.copy()
    a[:2] = GRIP[:2] - [d, q]
    a[2:9] = thumb
    a[9:] *= fold
    return a


PATH = np.array(
    [
        GRIP,
        open_params(6, -4, (-10, -10, 54, 1, -25, -5, -12), 0.77),
        open_params(29, -16, (-8, -7, 56, 0, -24, -3, -9), 0.45),
        open_params(58, -50, (-4, -4, 36, 0, -15, 0, -8), 0.25),
        open_params(64, -115, (-3, -3, 26, 0, -9, 0, -5), 0.18),
        open_params(35, -190, (-2, -2, 18, 0, -6, 0, -4), 0.28),
    ]
)


def opening(t):
    x = np.clip(t, 0, 1) * (len(PATH) - 1)
    i = min(int(x), len(PATH) - 2)
    f = x - i
    slopes = np.diff(PATH, axis=0)
    m = np.zeros_like(PATH)
    m[0] = slopes[0]
    m[-1] = slopes[-1]
    a, b = slopes[:-1], slopes[1:]
    np.divide(2 * a * b, a + b, where=(a * b) > 0, out=m[1:-1])
    return (
        (1 - f * f * (3 - 2 * f)) * PATH[i]
        + f * f * (3 - 2 * f) * PATH[i + 1]
        + f * (1 - f) * ((1 - f) * m[i] - f * m[i + 1])
    )


def ease(t):
    t = max(0, min(t, 1))
    return t * t * t * (10 - 15 * t + 6 * t * t)


LAST = 132
KEYS = {
    "ready": 0,
    "approach": 19,
    "grip": 32,
    "out": 56,
    "carry": 66,
    "insert": 86,
    "seat": 100,
    "release": 113,
    "clear": 132,
}


def sample(frame, route="AB"):
    """Hold, approach, close, lift, pull, cross, insert, settle and release."""
    if route not in ("AB", "AA", "BA", "BB") or not (0 <= frame <= LAST):
        raise ValueError((frame, route))

    def transition(a, b):
        return ease((frame - a) / (b - a))

    drop = 1 - transition(3, 13) + transition(119, 129)
    opening_fraction = 1 - transition(13, 31) + transition(101, 119)
    lift = transition(35, 40) - transition(92, 97)
    out = transition(40, 56) - transition(76, 92)
    level = "AB".index(route[0]) * (1 - transition(56, 76)) + "AB".index(route[1]) * transition(56, 76)
    base = BASE_Z[0] + (BASE_Z[1] - BASE_Z[0]) * level + LIFT * lift
    can = np.array((SLOT_X, SEATED + (WITHDRAW - SEATED) * out, base))
    controls = opening(opening_fraction)
    pull = 2 * out - out * out
    pole = (53 - 5 * out) * (1 - level) + (61 - 6 * out) * level
    beta = (13 - 14 * pull) * (1 - level) + (17 - 11 * pull) * level
    spin = SPIN - beta
    beta -= opening_fraction**1.5 * (13 - 3 * level)
    pole -= opening_fraction**2 * (4 + level)
    pole -= drop * (2 + 14 * level)
    wrist_offset = np.array((0, 0.03, -0.105)) * drop
    return dict(
        frame=frame,
        route=route,
        drop=drop,
        openness=opening_fraction,
        level=level,
        out=out,
        lift=lift,
        can=can,
        params=controls,
        pole=pole,
        beta=beta,
        spin=spin,
        wrist_offset=wrist_offset,
    )


def reference(route, frame):
    """All four conditions use exactly the same sampled poses where they overlap."""
    if route == "AB":
        return frame
    if route == "BA":
        return LAST - frame
    if route == "AA":
        return min(frame, LAST - frame, 56)
    if route == "BB":
        return max(frame, LAST - frame, 76)
    raise ValueError(route)


def controls(p):
    return np.r_[p["can"], p["spin"], p["params"], p["beta"], p["pole"], p["wrist_offset"]]


def poses():
    order = list(dict.fromkeys((*ANCHORS, *range(LAST + 1))))
    seen = {}
    sources = {}
    for i in order:
        key = tuple(controls(sample(i)))
        sources[i] = seen.setdefault(key, i)
    return order, sources


def routes():
    """Check that replaying the source gives the same rig and can controls."""
    routes = {}
    for route in ("AA", "AB", "BA", "BB"):
        refs = []
        for frame in range(LAST + 1):
            k = reference(route, frame)
            x = controls(sample(frame, route))
            y = controls(sample(k))
            if np.max(abs(x - y)) > 1e-8:
                raise ValueError((route, frame, k))
            refs.append(k)
        routes[route] = refs
    return routes
