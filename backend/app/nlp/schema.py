"""The fixed facial attribute schema (SRS section 5.5).

This module is the single source of truth for which facial features exist and
which values each one may take. The NLP extractor fills it, the guided form and
the attribute review screen are drawn from it (via GET /api/attribute-schema),
and the prompt builder only ever reads values that are listed here. Free text
typed by a user therefore never reaches the image model directly.

Three kinds of field exist:

* ``single``  one value or None               e.g. face_shape = "oval"
* ``multi``   a list of compatible values     e.g. nose = ["broad", "flat"]
* ``marks``   a list of {type, position}      e.g. scar on the left cheek

A ``multi`` field is split into groups. Values in the same group contradict each
other (a nose cannot be both thin and broad), so at most one per group is kept.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Group:
    """Values that exclude each other, shown as one dropdown."""

    label: str
    values: tuple[str, ...]


@dataclass(frozen=True)
class Feature:
    key: str
    label: str
    kind: str  # "single" | "multi" | "marks"
    section: str
    groups: tuple[Group, ...]
    # Core features are the ones a sketch really needs. Extras are still reported
    # when empty, but as an optional question rather than a gap.
    core: bool
    # The question an investigator can put to the witness when this is missing.
    question: str

    @property
    def values(self) -> tuple[str, ...]:
        return tuple(v for g in self.groups for v in g.values)

    def group_of(self, value: str) -> Group | None:
        return next((g for g in self.groups if value in g.values), None)


def _single(key, label, section, values, core, question) -> Feature:
    return Feature(key, label, "single", section, (Group(label, tuple(values)),), core, question)


FEATURES: tuple[Feature, ...] = (
    _single("gender", "Gender", "Person", ["male", "female"], True,
            "Was it a man or a woman?"),
    _single("age_range", "Age range", "Person",
            ["under 20", "20-30", "30-40", "40-50", "50+"], True,
            "Roughly how old did they look?"),
    _single("face_shape", "Face shape", "Face",
            ["oval", "round", "square", "long", "heart"], True,
            "What was the overall shape of the face: oval, round, square, long or heart-shaped?"),
    _single("hair_length", "Hair length", "Hair",
            ["bald", "short", "medium", "long"], True,
            "How long was the hair, or were they bald?"),
    _single("hair_type", "Hair type", "Hair",
            ["straight", "wavy", "curly"], True,
            "Was the hair straight, wavy or curly?"),
    _single("hair_colour", "Hair colour", "Hair",
            ["black", "brown", "blonde", "red", "grey", "white"], True,
            "What colour was the hair?"),
    _single("hair_style", "Hair style", "Hair",
            ["side part", "centre part", "back-combed", "crew cut", "fringe",
             "receding", "spiky", "messy", "ponytail", "bun"], False,
            "How was the hair worn: parted, combed back, tied up?"),
    Feature("eyebrows", "Eyebrows", "multi", "Eyes",
            (Group("Thickness", ("thin", "thick")),
             Group("Shape", ("arched", "straight")),
             Group("Spacing", ("joined",))), True,
            "Were the eyebrows thin or thick, arched, straight or joined?"),
    Feature("eyes", "Eyes", "multi", "Eyes",
            (Group("Size", ("small", "large")),
             Group("Opening", ("narrow", "droopy")),
             Group("Depth", ("deep-set",))), True,
            "Were the eyes small or large, narrow, deep-set or droopy?"),
    Feature("nose", "Nose", "multi", "Nose and mouth",
            (Group("Width", ("thin", "broad")),
             Group("Length", ("short", "long")),
             Group("Shape", ("hooked", "flat"))), True,
            "Was the nose thin or broad, long or short, hooked or flat?"),
    Feature("lips", "Lips", "multi", "Nose and mouth",
            (Group("Fullness", ("thin", "full")),
             Group("Width", ("small", "wide"))), True,
            "Were the lips thin or full, and was the mouth small or wide?"),
    Feature("facial_hair", "Facial hair", "multi", "Nose and mouth",
            (Group("Beard", ("clean-shaven", "stubble", "goatee", "short beard", "full beard")),
             Group("Moustache", ("moustache",))), True,
            "Was there a beard, a moustache or stubble, or was the face clean-shaven?"),
    Feature("ears", "Ears", "multi", "Extras",
            (Group("Size", ("small", "large")),
             Group("Shape", ("protruding", "pointed"))), False,
            "Was there anything noticeable about the ears?"),
    _single("glasses", "Glasses", "Extras", ["no glasses", "glasses", "sunglasses"], False,
            "Were they wearing glasses?"),
    _single("wrinkles", "Wrinkles", "Extras", ["light wrinkles", "deep wrinkles"], False,
            "Was the skin lined or wrinkled?"),
    Feature("marks", "Scars and marks", "marks", "Extras", (), False,
            "Were there any scars, moles or other marks, and where?"),
)

FEATURE_BY_KEY: dict[str, Feature] = {f.key: f for f in FEATURES}

MARK_TYPES: tuple[str, ...] = ("scar", "mole", "birthmark", "freckles")
MARK_POSITIONS: tuple[str, ...] = (
    "forehead", "left eyebrow", "right eyebrow", "near left eye", "near right eye",
    "nose", "left cheek", "right cheek", "cheeks", "upper lip", "chin", "jaw", "neck",
)

# A witness often gives a number ("about 35"). It is kept next to the range so the
# prompt can say "about 35 years old", as in the example in SRS 5.6.
MIN_AGE, MAX_AGE = 15, 95


def age_to_range(age: int) -> str:
    if age < 20:
        return "under 20"
    if age < 30:
        return "20-30"
    if age < 40:
        return "30-40"
    if age < 50:
        return "40-50"
    return "50+"


def empty_attributes() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for f in FEATURES:
        out[f.key] = None if f.kind == "single" else []
    out["age"] = None
    return out


def is_empty(value: Any) -> bool:
    return value is None or value == "" or value == []


def not_applicable(attributes: dict[str, Any]) -> set[str]:
    """Features this face cannot have. Values for them are removed."""
    return {"hair_type", "hair_colour", "hair_style"} if attributes.get("hair_length") == "bald" else set()


def not_expected(attributes: dict[str, Any]) -> set[str]:
    """Features nobody has to ask about, so they are never reported as missing."""
    skip = not_applicable(attributes)
    if attributes.get("gender") == "female" and is_empty(attributes.get("facial_hair")):
        skip.add("facial_hair")
    return skip


def missing_fields(attributes: dict[str, Any]) -> list[str]:
    """Every schema field that is still empty (FR-DESC-03), core features first."""
    skip = not_expected(attributes)
    empty = [f for f in FEATURES if f.key not in skip and is_empty(attributes.get(f.key))]
    return [f.key for f in empty if f.core] + [f.key for f in empty if not f.core]


class AttributeError_(ValueError):
    """A value outside the schema was supplied."""


def clean_attributes(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate an attribute set coming from the user and return a canonical copy.

    Raises AttributeError_ for any key or value that the schema does not know.
    """
    unknown = set(raw) - set(FEATURE_BY_KEY) - {"age"}
    if unknown:
        raise AttributeError_(f"Unknown attribute: {', '.join(sorted(unknown))}")

    out = empty_attributes()
    for f in FEATURES:
        value = raw.get(f.key)
        if is_empty(value):
            continue
        if f.kind == "single":
            if value not in f.values:
                raise AttributeError_(f"{f.label}: '{value}' is not an allowed value")
            out[f.key] = value
        elif f.kind == "multi":
            if not isinstance(value, list):
                raise AttributeError_(f"{f.label}: expected a list of values")
            out[f.key] = normalise_multi(f, value)
        else:
            out[f.key] = _clean_marks(value)

    age = raw.get("age")
    if not is_empty(age):
        if isinstance(age, bool) or not isinstance(age, int) or not MIN_AGE <= age <= MAX_AGE:
            raise AttributeError_(f"Age: expected a whole number from {MIN_AGE} to {MAX_AGE}")
        # The range is what the user sees in the dropdown. If they changed it, the
        # old number no longer applies and is dropped.
        if out["age_range"] is None:
            out["age_range"] = age_to_range(age)
        if out["age_range"] == age_to_range(age):
            out["age"] = age

    for key in not_applicable(out):
        out[key] = None if FEATURE_BY_KEY[key].kind == "single" else []
    return out


def normalise_multi(feature: Feature, values: list[str]) -> list[str]:
    """Keep at most one value per group, in schema order. Later values win."""
    chosen: dict[str, str] = {}
    for v in values:
        group = feature.group_of(v)
        if group is None:
            raise AttributeError_(f"{feature.label}: '{v}' is not an allowed value")
        chosen[group.label] = v
    if feature.key == "facial_hair" and "clean-shaven" in chosen.values():
        return ["clean-shaven"]
    return [v for v in feature.values if v in chosen.values()]


def _clean_marks(value: Any) -> list[dict[str, str | None]]:
    if not isinstance(value, list):
        raise AttributeError_("Scars and marks: expected a list")
    out: list[dict[str, str | None]] = []
    for item in value:
        if not isinstance(item, dict) or item.get("type") not in MARK_TYPES:
            raise AttributeError_("Scars and marks: unknown type of mark")
        position = item.get("position") or None
        if position is not None and position not in MARK_POSITIONS:
            raise AttributeError_(f"Scars and marks: '{position}' is not an allowed position")
        mark = {"type": item["type"], "position": position}
        if mark not in out:
            out.append(mark)
    return out


def describe_mark(mark: dict[str, str | None]) -> str:
    position = mark.get("position")
    if not position:
        return str(mark["type"])
    if position.startswith("near "):
        return f"{mark['type']} {position.replace('near ', 'near the ')}"
    return f"{mark['type']} on the {position}"


def describe_value(key: str, value: Any) -> str:
    """Short human-readable text for one attribute value."""
    if is_empty(value):
        return "Not described"
    if key == "marks":
        return ", ".join(describe_mark(m) for m in value)
    if isinstance(value, list):
        return ", ".join(value)
    return str(value)


def diff_attributes(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    """Keys whose values differ between two attribute sets."""
    keys = [f.key for f in FEATURES] + ["age"]
    return [k for k in keys if (a.get(k) or None) != (b.get(k) or None)]


def schema_as_dict() -> dict[str, Any]:
    """The schema in the form the frontend uses to draw its forms."""
    return {
        "features": [
            {
                "key": f.key,
                "label": f.label,
                "kind": f.kind,
                "section": f.section,
                "core": f.core,
                "question": f.question,
                "groups": [{"label": g.label, "values": list(g.values)} for g in f.groups],
            }
            for f in FEATURES
        ],
        "mark_types": list(MARK_TYPES),
        "mark_positions": list(MARK_POSITIONS),
        "age": {"min": MIN_AGE, "max": MAX_AGE},
    }
