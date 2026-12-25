"""Turns a request into exactly what the engine needs to draw it."""

from typing import Any

from PIL import Image

from ..services.prompts import feature_phrases
from .engine import Drawing
from .finish import drawn_by_hand
from .guide import draw_guide
from .regions import feature_region, soft_inside


def plan_drawing(request: dict[str, Any], attributes: dict[str, Any], seed: int, parent: Image.Image | None = None,
                 before: dict[str, Any] | None = None, brush: Image.Image | None = None) -> Drawing:
    """`before` are the attributes of the parent sketch, `brush` is the area the user marked."""
    feature, size, guide = request.get("feature"), request["size"], request["front_face_guide"]
    prompt, outline, mask = request["prompt"], None, None
    if parent and brush:
        mask = soft_inside(brush)
    elif parent and guide:
        # Without the guide nobody knows where the feature is, so the whole face is drawn again
        mask = feature_region(feature, before, attributes, parent)
    if guide:
        outline = draw_guide(attributes, size)
        for words in drawn_by_hand(attributes):
            prompt = prompt.replace(f", {words}", "")
    return Drawing(
        prompt=prompt, negative=request["negative_prompt"], seed=seed, size=size, steps=request["steps"],
        guidance=request["guidance"], outline=outline, parent=parent, mask=mask,
        emphasis=tuple(w for key, w in feature_phrases(attributes) if key == feature and w in prompt))
