"""Public shelf scenes and credited research crops. No user files are served by this route."""

REACH_FILES = tuple(
    f"{gaze}_{arm}.webp" for gaze in ("upper", "lower") for arm in ("rest", "upper", "lower")
)
MOVIES = tuple(f"route-{name}.mp4" for name in ("AA", "AB", "BA", "BB"))
TRANSFER_STILLS = tuple(
    f"{label}-{frame:03}.webp"
    for label in ("berry", "apple", "orange")
    for frame in (0, 13, 19, 32, 46, 56, 66, 76, 86, 100, 113, 119, 132)
)
MEDIA = {name: ("demo/reach/" + name, "image/webp") for name in REACH_FILES}
MEDIA.update({name: ("demo/transfer/" + name, "video/mp4") for name in MOVIES})
MEDIA["table.mp4"] = ("demo/workcell/table.mp4", "video/mp4")
SCALE = tuple(
    f"snack-{t:05d}.png" for t in (2000, 3100, 3600, 4000, 5900, 8000, 9100, 9600, 10000, 11900)
)
MEDIA.update({name: ("demo/shelf-scale/" + name, "image/png") for name in SCALE})
MEDIA["route-cycle.mp4"] = ("demo/transfer/route-cycle.mp4", "video/mp4")
MEDIA.update({name: ("demo/transfer/" + name, "image/webp") for name in TRANSFER_STILLS})
PATH_STILLS = tuple(f"{i:03}.webp" for i in range(133) if i <= 56 or i >= 76)
MEDIA.update({name: ("demo/path/" + name, "image/webp") for name in PATH_STILLS})
FINDER = ("soup-ref.webp",) + tuple(
    f"soup-{group}-{n:02}.webp"
    for group, count in (("solo", 16), ("held", 96))
    for n in range(1, count + 1)
)
MEDIA.update({name: ("demo/finder/" + name, "image/webp") for name in FINDER})
AISLE = tuple(f"aisle-{n:02d}.webp" for n in range(1, 73))
MEDIA.update({name: ("demo/aisle/" + name, "image/webp") for name in AISLE})
REVISIT = ("front-a", "front-b", "side-a", "side-b", "blocked")
MEDIA.update({name + ".webp": (f"demo/revisit/{name}.webp", "image/webp") for name in REVISIT})
ANGLES = tuple(
    f"angle-{case}-{camera}-{when}.webp"
    for case in ("edge", "rim", "fold", "pot", "wait")
    for camera in (1, 2)
    for when in ("before", "after", "earlier")
    if (case, when) != ("pot", "earlier")
)
MEDIA.update({name: ("demo/angles/" + name, "image/webp") for name in ANGLES})
ROBOT = ("L515-0012.png", "L515-0157.png")
MEDIA.update({name: ("demo/robot/" + name, "image/png") for name in ROBOT})
CUSTOMER_PICTURES = tuple(f"moment-{i:02d}.webp" for i in range(1, 17))
MEDIA.update({name: ("demo/customer/" + name, "image/webp") for name in CUSTOMER_PICTURES})
CUSTOMER_CLIPS = tuple(
    f"visit-{k}-{ending}.mp4"
    for k in ("A", "B")
    for ending in ("approachA", "approachB", "gripA", "gripB", "reachA", "reachB", "idle")
)
MEDIA.update({name: ("demo/customer/" + name, "video/mp4") for name in CUSTOMER_CLIPS})
GLANCE_STILLS = tuple(f"cues-{i:02d}.webp" for i in range(1, 39))
MEDIA.update({name: ("demo/glance/" + name, "image/webp") for name in GLANCE_STILLS})
