"""Two-dimensional box overlap is not a contact measurement."""


def fraction(hand, can):
    x, y, a, b = can
    left, top, right, bottom = hand
    if not (x < a and y < b and left < right and top < bottom):
        raise ValueError("Inverted projection")
    width = max(0, min(a, right) - max(x, left))
    height = max(0, min(b, bottom) - max(y, top))
    return width * height / ((a - x) * (b - y))


def samples(boxes):
    """The callback receives a slot and a zero-based combined film frame."""
    return {
        "measure": "Area of hand box intersected with can box divided by can box area",
        "by_film_frame": {
            str(i): {slot: fraction(*boxes(slot, i)) for slot in ("A", "B")} for i in (49, 55, 68, 100)
        },
    }
