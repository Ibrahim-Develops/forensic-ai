"""Puts the AI notice on every image that leaves the system (FR-REP-02)."""

import io

from PIL import Image, ImageDraw, ImageFont
from PIL.PngImagePlugin import PngInfo

from ..config import AI_NOTICE


def _fit_font(draw: ImageDraw.ImageDraw, text: str, width: int, size: int) -> ImageFont.ImageFont:
    while size > 9 and draw.textlength(text, font=ImageFont.load_default(size)) > width:
        size -= 1
    return ImageFont.load_default(size)


def label_image(sketch: Image.Image, caption: str) -> Image.Image:
    """The sketch with a notice below it. The drawing itself is not covered."""
    width, height = sketch.size
    band = max(54, width // 9)
    margin = width // 40
    out = Image.new("RGB", (width, height + band), "white")
    out.paste(sketch.convert("RGB"), (0, 0))
    draw = ImageDraw.Draw(out)
    draw.rectangle((0, height, width, height + band), fill="#16191d")
    notice_font = _fit_font(draw, AI_NOTICE, width - 2 * margin, width // 28)
    caption_font = _fit_font(draw, caption, width - 2 * margin, width // 36)
    draw.text((margin, height + band * 0.33), AI_NOTICE, font=notice_font, fill="white", anchor="lm")
    draw.text((margin, height + band * 0.73), caption, font=caption_font, fill="#b9c0c8", anchor="lm")
    return out


def labelled_png(sketch: Image.Image, caption: str, details: dict[str, str]) -> bytes:
    info = PngInfo()
    info.add_itxt("Description", AI_NOTICE)
    info.add_itxt("Software", "Forensic AI")
    for key, value in details.items():
        info.add_itxt(key, value)
    buffer = io.BytesIO()
    label_image(sketch, caption).save(buffer, "PNG", pnginfo=info)
    return buffer.getvalue()
