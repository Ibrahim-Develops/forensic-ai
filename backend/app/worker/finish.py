"""Finishing touches on a drawn sketch. Nothing here needs the graphics card.

* White paper: image models rarely leave the background plain white.
* Scars, moles and birthmarks. The image model cannot tell "left cheek" from "right cheek"
  and spreads such marks over the whole face. The outline knows where each place is, so
  they are drawn there with a few pencil strokes, as a police artist would do it.
* The parent's own pixels outside the changed area (FR-REF-01, FR-REF-02).
"""

import math
import random
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from ..nlp.schema import describe_mark
from ..services.face_outline import mark_places
from .engine import Drawing

_BY_HAND = ("scar", "mole", "birthmark")  # freckles are drawn well by the model itself


def drawn_by_hand(attributes: dict[str, Any]) -> list[str]:
    """The words of the prompt that are not given to the image model, because they are drawn here."""
    return [describe_mark(m) for m in attributes.get("marks") or [] if m["type"] in _BY_HAND and m["position"]]


def finish(sketch: Image.Image, drawing: Drawing, attributes: dict[str, Any]) -> Image.Image:
    sketch = white_paper(sketch.convert("L"))
    if drawing.outline:  # without the guide nobody knows where the cheek is
        sketch = draw_marks(sketch, attributes, drawing.seed)
    if drawing.parent and drawing.mask:
        # Where the mask is black these are the parent's pixels, unchanged to the last bit
        sketch = Image.composite(sketch, drawing.parent.convert("L"), drawing.mask.convert("L"))
    return sketch


# --------------------------------------------------------------------------
# Paper
# --------------------------------------------------------------------------
def white_paper(sketch: Image.Image) -> Image.Image:
    """Even out a grey or unevenly lit background, so that every sketch is on plain white paper."""
    flat = np.asarray(sketch, dtype=np.float32)
    level = _paper_level(sketch)
    if level is not None:
        surface = Image.fromarray(level.astype(np.float32)).resize(sketch.size, Image.Resampling.BICUBIC)
        flat = flat * (254.0 / np.asarray(surface))
    # What is almost white becomes white, which also removes faint specks and smudges
    flat = np.interp(np.clip(flat, 0, 255), [0, 224, 245, 255], [0, 224, 254, 255])
    return Image.fromarray(flat.round().astype(np.uint8))


def _paper_level(sketch: Image.Image) -> np.ndarray | None:
    """Brightness of the bare paper all over the picture, or None if there is no light background."""
    small = np.asarray(sketch.resize((64, 64), Image.Resampling.BOX), dtype=np.float64)
    y, x = np.mgrid[0:64, 0:64] / 63.0
    terms = np.stack([np.ones_like(x), x, y, x * y, x**2, y**2], axis=-1)
    # Start with the edges of the upper half, where paper is certain to be visible, and then
    # keep only the points that agree: hair that reaches the edge is dropped this way
    paper = ((x < 0.1) | (x > 0.9) | (y < 0.05)) & (y < 0.6)
    paper &= small > np.median(small[paper]) - 25
    if paper.sum() < 40 or np.median(small[paper]) < 120:
        return None
    for _ in range(3):
        fit, *_ = np.linalg.lstsq(terms[paper], small[paper], rcond=None)
        level = terms @ fit
        paper &= np.abs(small - level) < 8
        if paper.sum() < 40:
            return None
    return np.clip(level, 170, 255)


# --------------------------------------------------------------------------
# Marks
# --------------------------------------------------------------------------
_FINE = 4  # drawn larger and reduced, which gives soft pencil edges


class _Pencil:
    """A small piece of paper around one mark, with a dark and a light layer to draw on."""

    def __init__(self, size: int, x: float, y: float, reach: float, rng: random.Random):
        self.size, self.rng = size, rng
        self.width = max(8, round(2 * reach * size))
        self.left, self.top = round(x * size - self.width / 2), round(y * size - self.width / 2)
        self.x, self.y = x, y
        big = (self.width * _FINE, self.width * _FINE)
        self.dark, self.light = Image.new("L", big, 0), Image.new("L", big, 0)

    def at(self, dx: float, dy: float) -> tuple[float, float]:
        """Distance from the middle of the mark, in picture sizes, to a point on this paper."""
        return (((self.x + dx) * self.size - self.left) * _FINE, ((self.y + dy) * self.size - self.top) * _FINE)

    def stroke(self, layer: Image.Image, points: list[tuple[float, float]], width: float, strength: float) -> None:
        ImageDraw.Draw(layer).line([self.at(*p) for p in points], fill=round(255 * strength), joint="curve",
                                   width=max(1, round(width * self.size * _FINE)))

    def area(self, points: list[tuple[float, float]], strength: float) -> None:
        ImageDraw.Draw(self.dark).polygon([self.at(*p) for p in points], fill=round(255 * strength))

    def apply(self, sketch: Image.Image) -> None:
        box = (self.left, self.top, self.left + self.width, self.top + self.width)
        paper = np.asarray(sketch.crop(box), dtype=np.float32)

        def layer(image: Image.Image) -> np.ndarray:
            soft = image.filter(ImageFilter.GaussianBlur(_FINE * self.size / 900))
            return np.asarray(soft.resize((self.width, self.width), Image.Resampling.BOX), dtype=np.float32) / 255

        paper = paper + (246 - paper) * layer(self.light)
        paper = paper * (1 - layer(self.dark))
        sketch.paste(Image.fromarray(np.clip(paper, 0, 255).round().astype(np.uint8)), box)


def draw_marks(sketch: Image.Image, attributes: dict[str, Any], seed: int) -> Image.Image:
    """Draw every scar, mole and birthmark at its place. The seed varies the strokes a little."""
    out = sketch.copy()
    for number, mark in enumerate(attributes.get("marks") or []):
        if mark["type"] not in _BY_HAND:
            continue
        for place in mark_places(mark, attributes):
            pencil = _Pencil(out.width, *place, 0.06, random.Random(f"{seed}/{number}"))
            {"scar": _scar, "mole": _mole, "birthmark": _birthmark}[mark["type"]](pencil, mark["position"])
            pencil.apply(out)
    return out


def _scar(p: _Pencil, position: str) -> None:
    """A healed cut: a pale raised line, darker along its sides, with a few traces of stitches."""
    angle = math.radians({"neck": 12, "upper lip": 80, "chin": 60}.get(
        position, 78 if "eyebrow" in position else 52) + p.rng.uniform(-8, 8))
    if p.x < 0.5:
        angle = math.pi - angle
    length = 0.026 if position in ("upper lip", "nose") or "eyebrow" in position else 0.042
    bend = p.rng.uniform(0.003, 0.006) * p.rng.choice((-1, 1))
    along, across = (math.cos(angle), math.sin(angle)), (-math.sin(angle), math.cos(angle))

    def point(t: float, offset: float = 0.0) -> tuple[float, float]:
        """t runs from -1 to 1 along the scar."""
        side = offset + bend * (1 - t * t)
        return along[0] * length * t + across[0] * side, along[1] * length * t + across[1] * side

    steps = [i / 8 - 1 for i in range(17)]
    p.stroke(p.light, [point(t) for t in steps], 0.0065, 0.55)
    p.stroke(p.dark, [point(t, 0.0034) for t in steps], 0.0026, 0.72)
    p.stroke(p.dark, [point(t, -0.0030) for t in steps[2:-2]], 0.0016, 0.45)
    for t in (-0.7, -0.35, 0.0, 0.35, 0.7):
        t += p.rng.uniform(-0.06, 0.06)
        reach = p.rng.uniform(0.008, 0.011)
        p.stroke(p.dark, [point(t, -reach), point(t + 0.04, reach)], 0.0016, 0.50)


def _blob(p: _Pencil, radius: float, uneven: float) -> list[tuple[float, float]]:
    waves = [(p.rng.uniform(0, 2 * math.pi), p.rng.uniform(0.4, 1.0) * uneven / k) for k in (2, 3, 5)]
    out = []
    for i in range(40):
        a = 2 * math.pi * i / 40
        r = radius * (1 + sum(w * math.sin(k * a + phase) for k, (phase, w) in zip((2, 3, 5), waves)))
        out.append((r * math.cos(a), 0.85 * r * math.sin(a)))
    return out


def _mole(p: _Pencil, position: str) -> None:
    radius = p.rng.uniform(0.0058, 0.0070)
    p.area(_blob(p, radius * 1.35, 0.1), 0.30)
    p.area(_blob(p, radius, 0.1), 0.86)


def _birthmark(p: _Pencil, position: str) -> None:
    """A patch with an uneven edge, shaded with short parallel pencil strokes."""
    edge = _blob(p, 0.024, 0.35)
    p.area(edge, 0.16)
    inside = Image.new("L", p.dark.size, 0)
    ImageDraw.Draw(inside).polygon([p.at(*q) for q in edge], fill=255)
    shading = p.dark.copy()
    for i in range(13):
        offset = -0.036 + 0.072 * i / 12 + p.rng.uniform(-0.0006, 0.0006)
        p.stroke(shading, [(offset - 0.024, 0.024), (offset + 0.024, -0.024)], 0.0026, p.rng.uniform(0.38, 0.52))
    p.dark.paste(shading, mask=inside)
