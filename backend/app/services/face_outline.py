"""A line drawing of a face looking straight ahead, shaped by the attributes.

The same geometry has three uses:

* ControlNet follows it, which keeps every sketch centred and frontal (FR-GEN-03);
* the worker finds the area of a feature with it, so a refinement changes only that area;
* the interface draws it while a description is typed, so the investigator can see which
  features the witness has not described yet (FR-DESC-03).

The proportions are the classic ones of portrait drawing: hairline to brows, brows to
nose and nose to chin are equally high, and the eyes lie in the middle of the head.

All positions are fractions of the picture size.
"""

import math
from dataclasses import dataclass
from typing import Any

Point = tuple[float, float]
Attributes = dict[str, Any]

CROWN, HAIRLINE = 0.085, 0.185

# Half-width of the face at fixed heights, from the temples (0) down to the chin (1)
_LEVELS = (0.00, 0.18, 0.36, 0.54, 0.70, 0.83, 0.93, 1.00)
_SHAPES: dict[str, tuple[float, float, tuple[float, ...]]] = {
    # name: (half width, chin height, relative half-widths at the levels above)
    "oval": (0.225, 0.845, (0.94, 1.00, 0.99, 0.94, 0.81, 0.61, 0.36, 0.0)),
    "round": (0.247, 0.820, (0.93, 1.00, 1.00, 0.98, 0.90, 0.72, 0.45, 0.0)),
    "square": (0.236, 0.835, (0.96, 1.00, 1.00, 0.99, 0.94, 0.80, 0.50, 0.0)),
    "long": (0.202, 0.885, (0.95, 1.00, 1.00, 0.97, 0.87, 0.69, 0.42, 0.0)),
    "heart": (0.236, 0.845, (1.00, 1.01, 0.96, 0.85, 0.67, 0.46, 0.25, 0.0)),
}


@dataclass(frozen=True)
class Line:
    feature: str
    points: list[Point]
    width: float = 0.006
    # Whether the image model should follow this line. Beards, wrinkles and some details of the
    # hair are left to the prompt, because the model would copy such rough lines as they are.
    guide: bool = True


def smooth(points: list[Point], steps: int = 10) -> list[Point]:
    """A smooth line through all points (Catmull-Rom spline)."""
    p = [points[0], *points, points[-1]]
    out: list[Point] = []
    for i in range(1, len(p) - 2):
        a, b, c, d = p[i - 1:i + 3]
        for s in range(steps):
            t = s / steps
            out.append(tuple(
                0.5 * (2 * b[k] + (c[k] - a[k]) * t + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * t * t
                       + (3 * b[k] - a[k] - 3 * c[k] + d[k]) * t ** 3) for k in (0, 1)))
    return [*out, points[-1]]


def _evenly(points: list[Point], step: float) -> list[Point]:
    """The same line with its points at equal distances."""
    out, left = [points[0]], step
    for a, b in zip(points, points[1:]):
        length = math.dist(a, b)
        while left <= length:
            out.append((a[0] + (b[0] - a[0]) * left / length, a[1] + (b[1] - a[1]) * left / length))
            left += step
        left -= length
    return out


def _ripple(points: list[Point], curls: bool) -> list[Point]:
    """Turn a hair line, which runs over the head from left to right, into curls or waves."""
    step = 0.004
    line, out = _evenly(points, step), []
    number, turn, wave = 0, 0.0, 0.0
    for i, (x, y) in enumerate(line):
        a, b = line[max(0, i - 1)], line[min(len(line) - 1, i + 1)]
        size = math.dist(a, b) or 1.0
        along = ((b[0] - a[0]) / size, (b[1] - a[1]) / size)
        away = (along[1], -along[0])
        if turn >= 1 or not number:  # the next curl. Each has another size: even ones look like lace
            number, turn = number + 1, turn % 1
            wave = (0.048 if curls else 0.150) * (1 + (0.42 if curls else 0.15) * math.sin(2.4 * number))
        if curls:
            size, angle = wave / (2 * math.pi), math.pi + 2 * math.pi * turn
            up, side = size * (1 + math.cos(angle)), size * math.sin(angle)
        else:
            # Waves start below the crown: a notch on top would look like a centre parting
            up = 0.011 * min(1.0, max(0.0, (y - 0.12) / 0.15)) * math.sin(2 * math.pi * turn)
            side = 0.0
        out.append((x + up * away[0] + side * along[0], y + up * away[1] + side * along[1]))
        turn += step / wave
    return out


def _mirror(points: list[Point]) -> list[Point]:
    return [(1 - x, y) for x, y in points]


def _whole(points: list[Point]) -> list[Point]:
    """Continue a line that ends in the middle of the face on the other side."""
    return points + _mirror(points[:-1])[::-1]


def _ellipse(x: float, y: float, rx: float, ry: float, n: int = 24) -> list[Point]:
    return [(x + rx * math.cos(2 * math.pi * i / n), y + ry * math.sin(2 * math.pi * i / n))
            for i in range(n + 1)]


class _Face:
    """Positions of the parts of one face. "x" values are for the left half of the picture."""

    def __init__(self, a: Attributes):
        self.half, self.chin, self.widths = _SHAPES[a.get("face_shape") or "oval"]
        third = (self.chin - HAIRLINE) / 3
        nose, eyes, lips = a.get("nose") or [], a.get("eyes") or [], a.get("lips") or []
        self.brow_y = HAIRLINE + third
        self.temple_y = self.brow_y - 0.045
        self.eye_x = 0.5 - 0.45 * self.half
        self.eye_y = self.brow_y + 0.25 * third
        self.eye_w = 0.205 * self.half * (1.10 if "large" in eyes else 0.85 if "small" in eyes else 1.0)
        self.nose_y = HAIRLINE + 2 * third + (0.022 if "long" in nose else -0.018 if "short" in nose else 0.0)
        self.nose_w = 0.205 * self.half * (1.38 if "broad" in nose else 0.74 if "thin" in nose else 1.0)
        self.mouth_y = HAIRLINE + 2.36 * third
        self.mouth_w = 0.34 * self.half * (1.20 if "wide" in lips else 0.78 if "small" in lips else 1.0)
        self.side = 0.5 - 0.94 * self.half
        self.lines: list[Line] = []

    def add(self, feature: str, points: list[Point], width: float = 0.006, *, both: bool = False,
            guide: bool = True, curve: bool = True) -> None:
        drawn = smooth(points) if curve else points
        self.lines.append(Line(feature, drawn, width, guide))
        if both:
            self.lines.append(Line(feature, _mirror(drawn), width, guide))


def face_outline(attributes: Attributes) -> list[Line]:
    f = _Face(attributes)
    for part in (_contour, _ears, _eyes, _eyebrows, _nose, _mouth, _neck, _hair, _beard, _glasses,
                 _wrinkles, _marks):
        part(f, attributes)
    return f.lines


# --------------------------------------------------------------------------
# The face itself
# --------------------------------------------------------------------------
def _contour(f: _Face, a: Attributes) -> None:
    height = f.chin - f.temple_y
    f.add("face_shape", _whole([(0.5 - f.half * w, f.temple_y + height * t)
                                for w, t in zip(f.widths, _LEVELS)]))


def _ears(f: _Face, a: Attributes) -> None:
    ears = a.get("ears") or []
    scale = 1.18 if "large" in ears else 0.76 if "small" in ears else 1.0
    middle = (f.brow_y + f.nose_y) / 2
    tall = 0.082 * scale
    out = 0.034 * scale * (1.45 if "protruding" in ears else 1.0)
    lift = 0.030 if "pointed" in ears else 0.0
    edge = 0.5 - f.half * 0.985
    covered = a.get("hair_length") in ("medium", "long") and not ears
    f.add("ears", [(edge, middle - tall * 0.70), (edge - out * 0.85, middle - tall - lift),
                   (edge - out * 1.1, middle - tall * 0.25), (edge - out * 0.75, middle + tall * 0.5),
                   (edge - out * 0.35, middle + tall), (edge + 0.008, middle + tall * 0.95)], both=True, guide=not covered)


def _eyes(f: _Face, a: Attributes) -> None:
    eyes = a.get("eyes") or []
    x, y, w = f.eye_x, f.eye_y, f.eye_w
    h = w * (0.28 if "narrow" in eyes else 0.50 if "large" in eyes else 0.42)
    droop = 0.4 * h if "droopy" in eyes else 0.0
    f.add("eyes", [(x - w, y + 0.002 + droop), (x - w * 0.3, y - h), (x + w * 0.45, y - h * 0.85),
                   (x + w, y + 0.003)], both=True)
    f.add("eyes", [(x - w, y + 0.002 + droop), (x, y + h * 0.75), (x + w, y + 0.003)], 0.004, both=True)
    f.add("eyes", _ellipse(x, y, h * 0.85, h * 0.85), 0.0045, both=True, curve=False)


def _eyebrows(f: _Face, a: Attributes) -> None:
    brows = a.get("eyebrows") or []
    x, w = f.eye_x, 0.205 * f.half
    y = f.brow_y + (0.010 if "deep-set" in (a.get("eyes") or []) else 0.0)
    thick = 0.018 if "thick" in brows else 0.005 if "thin" in brows else 0.010
    arch = 0.020 if "arched" in brows else 0.001 if "straight" in brows else 0.009
    f.add("eyebrows", [(x - w * 1.35, y + 0.007), (x - w * 0.5, y - arch), (x + w * 0.5, y - arch * 0.7),
                       (x + w * 1.2, y + 0.005)], thick, both=True)
    if "joined" in brows:
        f.add("eyebrows", [(x + w * 1.0, y + 0.002), (0.5, y + 0.006), (1 - x - w * 1.0, y + 0.002)],
              max(0.010, thick * 0.9))


def _nose(f: _Face, a: Attributes) -> None:
    nose = a.get("nose") or []
    w, y = f.nose_w, f.nose_y
    tip = 0.017 if "hooked" in nose else 0.004 if "flat" in nose else 0.009
    f.add("nose", [(0.5 - w * 0.45, f.eye_y + 0.025), (0.5 - w * 0.48, y - 0.057), (0.5 - w * 1.02, y - 0.020),
                   (0.5 - w * 0.85, y + 0.005), (0.5 - w * 0.40, y + 0.002)], 0.005, both=True)
    f.add("nose", [(0.5 - w * 0.42, y + 0.001), (0.5, y + tip), (0.5 + w * 0.42, y + 0.001)], 0.005)


def _mouth(f: _Face, a: Attributes) -> None:
    lips = a.get("lips") or []
    w, y = f.mouth_w, f.mouth_y
    full = 0.025 if "full" in lips else 0.009 if "thin" in lips else 0.016
    f.add("lips", _whole([(0.5 - w, y), (0.5 - w * 0.3, y + 0.002), (0.5, y + 0.004)]))
    f.add("lips", _whole([(0.5 - w, y), (0.5 - w * 0.25, y - full), (0.5, y - full * 0.72)]), 0.004)
    f.add("lips", _whole([(0.5 - w * 0.75, y + full * 0.6), (0.5, y + full * 1.35)]), 0.004)


def _neck(f: _Face, a: Attributes) -> None:
    half = f.half * 0.62
    f.add("body", [(0.5 - half, f.chin - 0.075), (0.5 - half, f.chin + 0.035), (0.5 - half * 1.25, f.chin + 0.075),
                   (0.5 - half * 2.1, f.chin + 0.110)], both=True)


# --------------------------------------------------------------------------
# Hair, beard and everything that can be added to a face
# --------------------------------------------------------------------------
def _hair(f: _Face, a: Attributes) -> None:
    length, kind, style = a.get("hair_length"), a.get("hair_type"), a.get("hair_style")
    half, side, temple = f.half, f.side, f.temple_y
    if length == "bald":
        f.add("hair", _whole([(side, temple + 0.005), (0.5 - half * 0.90, 0.235),
                              (0.5 - half * 0.52, CROWN + 0.028), (0.5, CROWN)]))
        return

    falls = {"medium": 0.74, "long": 0.96}.get(length)
    puff = 0.010 if style == "crew cut" else 0.045 if kind == "curly" else 0.028
    ring = [(side - puff * 0.6, temple), (0.5 - half * 0.95 - puff, 0.235),
            (0.5 - half * 0.52 - puff * 0.4, CROWN + 0.010 - puff * 0.6), (0.5, CROWN - puff)]
    if falls:
        # No pinch at the temples: the model would draw a hair clip there
        ring = [(side - puff * 1.6, falls), (side - puff * 2.0, (falls + temple) / 2 + 0.05),
                (side - puff * 1.5, temple), *ring[1:]]
    drawn = smooth(_whole(ring))
    if kind in ("curly", "wavy"):
        drawn = _ripple(drawn, curls=kind == "curly")
    # The model takes a long row of curls for a braid, so longer curls are left to the prompt
    f.add("hair", drawn, curve=False, guide=length is not None and not (falls and kind == "curly"))

    if style == "fringe":
        f.add("hair", _whole([(side, temple), (0.5 - half * 0.6, f.brow_y - 0.055), (0.5, f.brow_y - 0.045)]),
              guide=False)
    elif style in ("side part", "centre part"):
        x = 0.5 if style == "centre part" else 0.5 - half * 0.38
        # In short hair the model would draw this line as it is, like a needle in the head
        f.add("hair", [(x, CROWN - puff + 0.01), (x, HAIRLINE - 0.015)], guide=falls is not None)
        for end in (side, 1 - side):
            f.add("hair", [(x, HAIRLINE - 0.015), ((x + end) / 2, HAIRLINE + 0.025), (end, temple)],
                  guide=falls is not None)
    else:
        dip = 0.060 if style == "receding" else 0.0
        f.add("hair", _whole([(side, temple), (0.5 - half * 0.74, HAIRLINE + 0.040 - dip * 1.3),
                              (0.5 - half * 0.36, HAIRLINE - dip * 0.4), (0.5, HAIRLINE)]), guide=False)
    if style == "bun":
        f.add("hair", _ellipse(0.5, CROWN - puff - 0.02, 0.06, 0.035), guide=False, curve=False)


def _beard(f: _Face, a: Attributes) -> None:
    beard = a.get("facial_hair") or []
    half, chin, mouth_y, mouth_w = f.half, f.chin, f.mouth_y, f.mouth_w
    if "moustache" in beard or "goatee" in beard:
        y = (f.nose_y + mouth_y) / 2 - 0.004
        for i in range(9):  # hairs that fall from the middle of the upper lip to both sides
            t = i / 8
            x = 0.5 - mouth_w * (0.06 + 0.84 * t)
            f.add("facial_hair", [(x, y + 0.012 * t), (x - 0.008 - 0.010 * t, y + 0.020 + 0.008 * t)], 0.006,
                  both=True, guide=False, curve=False)
    below = {"stubble": 0.0, "goatee": 0.012, "short beard": 0.022, "full beard": 0.07}
    kind = next((v for v in beard if v in below), None)
    if kind is None:
        return
    top = mouth_y + 0.01 if kind == "goatee" else f.nose_y - 0.02
    wide = mouth_w * 0.9 if kind == "goatee" else half * 0.93
    rows = {"stubble": 4, "goatee": 4, "short beard": 6, "full beard": 8}[kind]
    stroke = {"stubble": 0.007, "full beard": 0.022}.get(kind, 0.015)
    for r in range(rows):  # short strokes that follow the jaw
        t = (r + 0.6) / rows
        y = top + (chin - top) * t
        reach = wide * math.sqrt(1 - t ** 2.4)
        for i in range(13):
            x = 0.5 - reach + 2 * reach * i / 12
            if abs(x - 0.5) < mouth_w * 1.05 and y < mouth_y + 0.03:
                continue
            f.add("facial_hair", [(x, y), (x + (x - 0.5) * 0.03, y + stroke)], 0.003, guide=False, curve=False)
    if below[kind]:
        small = kind == "goatee"
        f.add("facial_hair", _whole([(0.5 - half * (0.33 if small else 0.95), chin - (0.06 if small else 0.20)),
                                     (0.5 - half * (0.3 if small else 0.78), chin - 0.04 + below[kind] * 0.5),
                                     (0.5, chin + below[kind])]), guide=False)


def _glasses(f: _Face, a: Attributes) -> None:
    if a.get("glasses") not in ("glasses", "sunglasses"):
        return
    w = 0.205 * f.half
    rx, ry, x, y = w * 1.5, w * 1.05, f.eye_x, f.eye_y + 0.006
    f.add("glasses", _ellipse(x, y, rx, ry), 0.009, both=True, curve=False)
    f.add("glasses", [(x + rx, y - 0.004), (0.5, y - 0.012), (1 - x - rx, y - 0.004)], 0.008)
    f.add("glasses", [(x - rx, y - 0.004), (0.5 - f.half, y - 0.012)], 0.007, both=True)
    if a["glasses"] == "sunglasses":
        for k in (0.75, 0.5, 0.25):
            f.add("glasses", _ellipse(x, y, rx * k, ry * k), 0.013, both=True, curve=False, guide=False)


def _wrinkles(f: _Face, a: Attributes) -> None:
    if not a.get("wrinkles"):
        return
    for i in range(3 if a["wrinkles"] == "deep wrinkles" else 2):
        y = f.brow_y - 0.050 - i * 0.026
        f.add("wrinkles", _whole([(0.5 - f.half * 0.5, y + 0.003), (0.5, y - 0.004)]), 0.0035, guide=False)
    f.add("wrinkles", [(0.5 - f.nose_w * 1.3, f.nose_y - 0.012), (0.5 - f.mouth_w * 1.25, f.mouth_y - 0.01)],
          0.0035, both=True, guide=False)


# --------------------------------------------------------------------------
# Scars, moles and other marks
# --------------------------------------------------------------------------
def mark_places(mark: dict[str, Any], attributes: Attributes) -> list[Point]:
    """The middle of a mark. "Left" is the person's own left, on the right of the picture.

    The list is empty when the witness did not say where the mark was. It is then not drawn,
    because any place would be invented. Only freckles have a usual place: both cheeks.
    """
    position = mark.get("position") or ("cheeks" if mark["type"] == "freckles" else None)
    f = _Face(attributes)
    left, right = 1 - f.eye_x, f.eye_x
    beside = 0.5 + f.half * 0.60
    cheek_y = (f.eye_y + f.mouth_y) / 2 + 0.015
    if position == "cheeks":
        return [(beside, cheek_y), (1 - beside, cheek_y)]
    place = {
        "forehead": (0.545, (HAIRLINE + f.brow_y) / 2 + 0.01),
        "left eyebrow": (left, f.brow_y), "right eyebrow": (right, f.brow_y),
        "near left eye": (left + f.eye_w * 1.25, f.eye_y + 0.032),
        "near right eye": (right - f.eye_w * 1.25, f.eye_y + 0.032),
        "nose": (0.5 + f.nose_w * 0.35, f.nose_y - 0.035),
        "left cheek": (beside, cheek_y), "right cheek": (1 - beside, cheek_y),
        "upper lip": (0.5 + f.mouth_w * 0.45, (f.nose_y + f.mouth_y) / 2 + 0.004),
        "chin": (0.525, f.chin - 0.050), "jaw": (0.5 + f.half * 0.66, f.mouth_y + 0.035),
        "neck": (0.545, f.chin + 0.055),
    }.get(position)
    return [place] if place else []


def _marks(f: _Face, a: Attributes) -> None:
    """Never part of the guide: the worker draws marks itself, exactly at their place."""
    for kind, x, y in [(m["type"], *place) for m in a.get("marks") or [] for place in mark_places(m, a)]:
        if kind == "scar":
            f.add("marks", [(x - 0.022, y - 0.020), (x + 0.018, y + 0.022)], 0.005, guide=False, curve=False)
            for k in (-0.4, 0.1, 0.6):
                cx, cy = x + 0.02 * k, y + 0.021 * k
                f.add("marks", [(cx - 0.009, cy + 0.008), (cx + 0.009, cy - 0.008)], 0.0035, guide=False,
                      curve=False)
        elif kind == "freckles":
            for i in range(7):
                dx, dy = 0.024 * math.cos(i * 2.4) * (0.4 + i / 8), 0.016 * math.sin(i * 2.4) * (0.4 + i / 8)
                f.add("marks", _ellipse(x + dx, y + dy, 0.002, 0.002, 6), 0.003, guide=False, curve=False)
        else:
            r = 0.006 if kind == "mole" else 0.015
            f.add("marks", _ellipse(x, y, r, r * 0.9, 12), 0.006, guide=False, curve=False)


def outline_as_dict(attributes: Attributes) -> list[dict[str, Any]]:
    """Compact form for the interface."""
    return [{"feature": line.feature, "width": round(line.width, 4),
             "points": [[round(x, 4), round(y, 4)] for x, y in line.points]}
            for line in face_outline(attributes)]
