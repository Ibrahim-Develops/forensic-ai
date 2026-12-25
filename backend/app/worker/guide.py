"""Draws the face outline as the picture ControlNet expects: white lines on black."""

from typing import Any

from PIL import Image, ImageDraw

from ..services.face_outline import face_outline

_SCALE = 4  # drawn larger and reduced, which gives smooth lines


def draw_guide(attributes: dict[str, Any], size: int, everything: bool = False) -> Image.Image:
    canvas = size * _SCALE
    image = Image.new("L", (canvas, canvas), 0)
    draw = ImageDraw.Draw(image)
    for line in face_outline(attributes):
        if line.guide or everything:
            draw.line([(x * canvas, y * canvas) for x, y in line.points], fill=255, joint="curve",
                      width=max(1, round(line.width * canvas)))
    return image.resize((size, size), Image.Resampling.LANCZOS).convert("RGB")
