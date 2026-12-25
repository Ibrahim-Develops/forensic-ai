"""Prompt builder (FR-GEN-01, SRS 5.6).

The frame is always the same, so every sketch looks like a forensic composite and only
the facial features change. Only values from the attribute schema are turned into words:
nothing a user types reaches the image model as it is.
"""

from dataclasses import dataclass
from typing import Any

from ..nlp.schema import describe_mark

STYLE = (
    "forensic pencil sketch, police composite drawing, front view portrait, neutral expression, "
    "plain white background, monochrome graphite"
)
NEGATIVE = "colour, photo, cartoon, anime, text, watermark, blurry, side view, extra faces"


@dataclass(frozen=True)
class Prompt:
    prompt: str
    negative: str


def _age_words(a: dict[str, Any]) -> str | None:
    if a.get("age"):
        return f"about {a['age']} years old"
    return {
        "under 20": "about 18 years old",
        "20-30": "in the twenties, about 25 years old",
        "30-40": "in the thirties, about 35 years old",
        "40-50": "in the forties, about 45 years old",
        "50+": "over 50 years old",
    }.get(a.get("age_range"))


def _person_words(a: dict[str, Any]) -> str:
    noun = {"male": "man", "female": "woman"}.get(a.get("gender"), "person")
    age = a.get("age") or 0
    if a.get("age_range") == "under 20":
        return f"young {noun}"
    if age >= 60:
        return f"elderly {noun}"
    if a.get("age_range") == "50+":
        return f"older {noun}"
    if a.get("age_range") == "40-50":
        return f"middle-aged {noun}"
    return f"adult {noun}"


def _hair_words(a: dict[str, Any]) -> list[str]:
    if a.get("hair_length") == "bald":
        return ["bald head"]
    length = {"medium": "medium length"}.get(a.get("hair_length"), a.get("hair_length"))
    parts = [p for p in (length, a.get("hair_type"), a.get("hair_colour")) if p]
    look, style = " ".join([*parts, "hair"]), a.get("hair_style")
    # One phrase, because hair that is named twice comes out longer than it was described
    worn = {
        "side part": f"{look} with a side part",
        "centre part": f"{look} with a centre part",
        "fringe": f"{look} with a fringe",
        "ponytail": f"{look} in a ponytail",
        "bun": f"{look} in a bun",
        "back-combed": f"{look}, combed back",
        "spiky": f"spiky {look}",
        "messy": f"messy {look}",
        "crew cut": f"{look}, crew cut" if parts else "crew cut",
        "receding": f"{look}, receding hairline" if parts else "receding hairline",
    }
    if style:
        return [worn[style]]
    return [look] if parts else []


_FACIAL_HAIR = {
    "clean-shaven": "clean-shaven",
    "stubble": "light stubble beard",
    "goatee": "goatee",
    "short beard": "short beard",
    "full beard": "full beard",
    "moustache": "moustache",
}


def _beard(a: dict[str, Any]) -> list[str]:
    """Nobody mentioned a beard, so there should not be one. Image models give most men one."""
    unknown_man = a.get("gender") == "male" and not a.get("facial_hair")
    return ["clean-shaven"] if unknown_man else a.get("facial_hair") or []


def feature_phrases(a: dict[str, Any]) -> list[tuple[str, str]]:
    """(feature, words) for every attribute that is set, in a fixed order."""
    out: list[tuple[str, str]] = [("gender", _person_words(a))]

    def add(feature: str, words: str | None) -> None:
        if words:
            out.append((feature, words))

    add("age_range", _age_words(a))
    if a.get("face_shape"):
        shape = {"heart": "heart-shaped"}.get(a["face_shape"], a["face_shape"])
        add("face_shape", f"{shape} face")
    for words in _hair_words(a):
        add("hair", words)
    if a.get("eyebrows"):
        add("eyebrows", " ".join(a["eyebrows"]) + " eyebrows" + (", unibrow" if "joined" in a["eyebrows"] else ""))
    if a.get("eyes"):
        add("eyes", " ".join(a["eyes"]) + " eyes")
    if a.get("nose"):
        add("nose", " ".join(a["nose"]) + " nose")
    fullness = [v for v in a.get("lips") or [] if v in ("thin", "full")]
    width = [v for v in a.get("lips") or [] if v in ("small", "wide")]
    add("lips", f"{fullness[0]} lips" if fullness else None)
    add("lips", f"{width[0]} mouth" if width else None)
    add("facial_hair", ", ".join(_FACIAL_HAIR[v] for v in _beard(a)))
    if a.get("ears"):
        add("ears", " ".join(a["ears"]) + " ears")
    if a.get("glasses") in ("glasses", "sunglasses"):
        add("glasses", f"wearing {a['glasses']}")
    add("wrinkles", a.get("wrinkles"))
    for mark in a.get("marks") or []:
        if mark["position"] or mark["type"] == "freckles":  # nobody knows where the others belong
            add("marks", describe_mark(mark))
    return out


def _avoid(a: dict[str, Any]) -> list[str]:
    """Image models read "no glasses" as "glasses", so absences go in the negative prompt."""
    words: list[str] = []
    beard = _beard(a)
    if beard == ["clean-shaven"] or (not beard and a.get("gender") == "female"):
        words += ["beard", "moustache", "stubble"]
    elif beard == ["moustache"]:
        words.append("beard")
    if a.get("gender") == "male" and beard == ["clean-shaven"]:
        words += ["woman", "feminine", "earrings"]  # without a beard, men tend to come out female
    if a.get("hair_length") == "bald":
        words.append("hair on head")
    if a.get("glasses") == "no glasses":
        words.append("glasses")
    if a.get("age_range") in ("40-50", "50+"):
        words += ["young", "teenager", "child"]  # image models like to draw everybody young
    return words


def build_prompt(attributes: dict[str, Any]) -> Prompt:
    features = ", ".join(words for _, words in feature_phrases(attributes))
    negative = ", ".join([NEGATIVE, *_avoid(attributes)])
    return Prompt(f"{STYLE}, {features}", negative)
