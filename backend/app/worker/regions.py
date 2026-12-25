"""Where a feature is in the picture, so that a refinement changes only that part (FR-REF-01).

With the front-face guide on, every face follows a known outline. The area of the nose,
for example, is then simply the area around the nose of that outline, before and after
the change. Everything outside the area is kept from the version being refined.
"""

from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from ..services.face_outline import Line, face_outline

Attributes = dict[str, Any]

# How far around its lines a feature may reach, as a fraction of the picture
_MARGIN = {
    "nose": 0.030, "eyes": 0.022, "eyebrows": 0.020, "lips": 0.022, "facial_hair": 0.045,
    "ears": 0.030, "glasses": 0.035, "marks": 0.030, "hair": 0.070,
    "age": 0.010, "wrinkles": 0.010, "face_shape": 0.060,
}
_SOFT_EDGE = 0.012
_FULL_BEARD = {"facial_hair": ["full beard", "moustache"]}
_FOREHEAD = 0.235  # height of the hairline
_SHOULDERS = 0.72  # above this height there is only hair or paper beside the head


def feature_region(feature: str, before: Attributes, after: Attributes, parent: Image.Image) -> Image.Image:
    """A soft mask the size of the parent sketch: white may change, black stays exactly."""
    size = parent.width
    if feature == "hair":
        mask = _hair(before, after, parent)
    elif feature in ("age", "wrinkles", "face_shape"):
        mask = _blank(size)
        for attributes in (before, after):
            _fill(mask, _face(attributes, _FOREHEAD))
        mask = _grow(mask, _MARGIN[feature])
    else:
        mask = _blank(size)
        looks = [before, after]
        if feature == "facial_hair":
            # A drawn beard can be larger than its outline, so the area is always that of a full one
            looks = [{**before, **_FULL_BEARD}]
        elif feature == "marks":
            # A scar that stays must not be drawn again because a mole was added
            old, new = before.get("marks") or [], after.get("marks") or []
            looks = [{**before, "marks": [m for m in old if m not in new]},
                     {**after, "marks": [m for m in new if m not in old]}]
        for attributes in looks:
            _fill_feature(mask, feature, attributes)
        mask = _grow(mask, _MARGIN[feature])
        if feature == "facial_hair":
            lips = _blank(size)
            _fill_feature(lips, "lips", before)
            mask = ImageChops.subtract(mask, lips)
    return mask.filter(ImageFilter.GaussianBlur(_SOFT_EDGE * size))


def soft_inside(mask: Image.Image) -> Image.Image:
    """FR-REF-02: soften the edge of the user's brush area inwards only.

    The new drawing then blends in without a hard line, while no pixel outside the marked
    area can change.
    """
    edge = max(2, round(0.010 * mask.width))
    inner = mask.filter(ImageFilter.GaussianBlur(edge)).point(lambda v: max(0, min(255, (v - 110) * 2)))
    return ImageChops.darker(inner, mask)


# --------------------------------------------------------------------------
# Shapes
# --------------------------------------------------------------------------
def _blank(size: int) -> Image.Image:
    return Image.new("L", (size, size), 0)


def _fill(mask: Image.Image, points: list[tuple[float, float]], value: int = 255) -> None:
    if len(points) > 2:
        ImageDraw.Draw(mask).polygon([(x * mask.width, y * mask.width) for x, y in points], fill=value)


def _grow(mask: Image.Image, margin: float) -> Image.Image:
    """Widen the white area evenly in every direction."""
    # Blurring, and then keeping everything that is not fully black, widens the shape like a brush
    radius = max(1.0, margin * mask.width)
    return mask.filter(ImageFilter.GaussianBlur(radius / 2)).point(lambda v: 255 if v > 5 else 0)


def _lines(attributes: Attributes, feature: str) -> list[Line]:
    return [line for line in face_outline(attributes) if line.feature == feature]


def _face(attributes: Attributes, top: float) -> list[tuple[float, float]]:
    """The face from the chin up to the given height. Its sides continue straight upwards."""
    points = _lines(attributes, "face_shape")[0].points
    left, right = points[0][0], points[-1][0]
    inset = 0.15 * (right - left)
    return [*points, (right, (points[0][1] + top) / 2), (right - inset, top), (left + inset, top),
            (left, (points[0][1] + top) / 2)]


def _fill_feature(mask: Image.Image, feature: str, attributes: Attributes) -> None:
    """Fill the outer shape of each part: the left eye and the right eye are separate parts."""
    size = mask.width
    parts: dict[Any, list[tuple[float, float]]] = {}
    for index, line in enumerate(_lines(attributes, feature)):
        middle = sum(x for x, _ in line.points) / len(line.points)
        if feature == "marks":
            part = index  # marks can be anywhere, so each of their lines counts on its own
        elif feature in ("eyes", "eyebrows", "ears") and abs(middle - 0.5) > 0.02:
            part = middle < 0.5
        else:
            part = "middle"
        parts.setdefault(part, []).extend(line.points)
        ImageDraw.Draw(mask).line([(x * size, y * size) for x, y in line.points], fill=255,
                                  width=max(2, round(line.width * size)))
    for points in parts.values():
        _fill(mask, _hull(points))


def _hair(before: Attributes, after: Attributes, parent: Image.Image) -> Image.Image:
    """Everything around the head, because curls can stand out far, but not the face and neck."""
    size = parent.width
    mask = _blank(size)
    for attributes in (before, after):  # long hair falls over the shoulders
        _fill(mask, _hull([p for line in _lines(attributes, "hair") for p in line.points]))
    mask = _grow(mask, _MARGIN["hair"])
    ImageDraw.Draw(mask).rectangle((0, 0, size, _SHOULDERS * size), fill=255)

    lines = face_outline(before)
    face = next(line.points for line in lines if line.feature == "face_shape")
    if before.get("hair_length") in ("medium", "long"):
        # Strands of longer hair hang over the cheeks and have to go as well, so only the middle
        # of the face is kept. The cheeks come out the same: their outline and seed are the same
        reach = 0.72 * (0.5 - min(x for x, _ in face))
        inner = [(min(max(x, 0.5 - reach), 0.5 + reach), y) for line in lines for x, y in line.points
                 if line.feature in ("eyebrows", "eyes", "nose", "lips", "facial_hair", "glasses")]
        middle = _blank(size)
        _fill(middle, _hull(inner))
        mask = ImageChops.subtract(mask, _grow(middle, 0.018))
    else:
        brows = min(y for line in lines if line.feature == "eyebrows" for _, y in line.points)
        _fill(mask, [(x, max(y, brows - 0.03)) for x, y in face], 0)
    left, right = (line.points[:12] for line in lines if line.feature == "body")
    _fill(mask, [*left, *reversed(right)], 0)
    return mask


def _hull(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Convex hull (Andrew's monotone chain)."""
    points = sorted(set(points))
    if len(points) < 3:
        return points

    def half(sequence):
        out: list[tuple[float, float]] = []
        for p in sequence:
            while len(out) > 1 and ((out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                                    - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]

    return half(points) + half(reversed(points))
