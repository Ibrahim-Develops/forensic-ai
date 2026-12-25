"""Reads a refinement such as "make the nose thinner" (FR-REF-01).

The user picks one feature and writes what should change. The instruction is turned into
a new value for that feature only; every other attribute stays exactly as it was. That is
what allows the sketch to be redrawn with the same seed and a nearly identical prompt.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from typing import Any

from . import lexicon as lx
from .extractor import _normalise, _Reading, find_age, get_extractor
from .schema import (
    FEATURE_BY_KEY, MAX_AGE, MIN_AGE, age_to_range, clean_attributes, describe_value,
    diff_attributes, not_applicable,
)


@dataclass(frozen=True)
class RefineFeature:
    key: str
    label: str
    fields: tuple[str, ...]
    slots: tuple[str, ...]
    example: str


REFINE_FEATURES: tuple[RefineFeature, ...] = (
    RefineFeature("nose", "Nose", ("nose",), ("nose",), "make the nose thinner"),
    RefineFeature("eyes", "Eyes", ("eyes",), ("eyes",), "make the eyes smaller"),
    RefineFeature("eyebrows", "Eyebrows", ("eyebrows",), ("eyebrows",), "make the eyebrows thicker"),
    RefineFeature("lips", "Lips and mouth", ("lips",), ("lips", "mouth"), "make the lips fuller"),
    RefineFeature("hair", "Hair", ("hair_length", "hair_type", "hair_colour", "hair_style"),
                  ("hair",), "make the hair longer and wavy"),
    RefineFeature("facial_hair", "Facial hair", ("facial_hair",), ("beard",), "remove the beard"),
    RefineFeature("face_shape", "Face shape", ("face_shape",), ("face", "jaw"),
                  "make the face rounder"),
    RefineFeature("age", "Age", ("age_range", "age"), ("person",), "make him look ten years older"),
    RefineFeature("ears", "Ears", ("ears",), ("ears",), "make the ears bigger"),
    RefineFeature("glasses", "Glasses", ("glasses",), (), "add glasses"),
    RefineFeature("marks", "Scars and marks", ("marks",), (), "add a scar on the left cheek"),
    RefineFeature("wrinkles", "Wrinkles", ("wrinkles",), (), "add light wrinkles"),
)
REFINE_BY_KEY = {f.key: f for f in REFINE_FEATURES}


class InstructionError(ValueError):
    """The instruction cannot be applied. The message is shown to the user."""


@dataclass
class Change:
    attributes: dict[str, Any]
    changed: list[str]
    summary: str


_REMOVE = re.compile(r"\b(remove|no|without|delete|erase|get rid of|take off|take away|shave off|"
                     r"shave|lose)\b", re.I)
_LESS = re.compile(r"\b(?:less|not so|not as|not too|not)\s+(\w+)", re.I)
_YEARS = re.compile(r"\b(\w+)\s+years?\s+(older|younger)\b", re.I)

_HAIR_LENGTHS = ["short", "medium", "long"]
_BEARDS = ["clean-shaven", "stubble", "short beard", "full beard"]
_COLOURS = ["blonde", "brown", "black"]
_AGES = list(FEATURE_BY_KEY["age_range"].values)
_SMALL_NUMBERS = {"five": 5, "ten": 10, "fifteen": 15, "twenty": 20, "few": 5}


def apply_instruction(feature_key: str, instruction: str, attributes: dict[str, Any]) -> Change:
    """Return a copy of the attributes with the instruction applied to one feature."""
    feature = REFINE_BY_KEY.get(feature_key)
    if feature is None:
        raise InstructionError("Choose one of the listed features.")
    text = _normalise(instruction.strip())
    if not text:
        raise InstructionError(f"Write what should change, for example “{feature.example}”.")

    reader = _Instruction(feature, text, attributes)
    reader.check_other_features()
    new = clean_attributes(reader.apply())
    changed = diff_attributes(attributes, new)
    if not reader.understood:
        raise InstructionError(_not_understood(feature, instruction))
    if not changed:
        raise InstructionError(f"{feature.label}: the sketch already has "
                               f"“{_current(feature, attributes)}”. Describe something different.")
    return Change(new, changed, summarise(attributes, new))


def summarise(old: dict[str, Any], new: dict[str, Any]) -> str:
    """For example "Nose: broad → thin"."""
    parts = []
    hidden = not_applicable(new)  # a bald head has no hair colour to mention
    for key in diff_attributes(old, new):
        if key in hidden:
            continue
        if key == "age":
            if "age_range" not in diff_attributes(old, new):
                parts.append(f"Age: {old.get('age') or 'not given'} → {new.get('age') or 'not given'}")
            continue
        parts.append(f"{FEATURE_BY_KEY[key].label}: {describe_value(key, old.get(key)).lower()} → "
                     f"{describe_value(key, new.get(key)).lower()}")
    return "; ".join(parts)


def _current(feature: RefineFeature, attributes: dict[str, Any]) -> str:
    values = [describe_value(k, attributes.get(k)) for k in feature.fields
              if attributes.get(k) not in (None, [])]
    return ", ".join(values) or "no value"


def _not_understood(feature: RefineFeature, instruction: str) -> str:
    if feature.key == "marks":
        options = "a scar, mole, birthmark or freckles, and where it is"
    elif feature.key == "age":
        options = "an age such as “about 45”, or “older” or “younger”"
    else:
        values = [v for k in feature.fields for v in FEATURE_BY_KEY[k].values]
        options = ", ".join(values)
    return (f"“{instruction.strip()}” was not understood for {feature.label.lower()}. "
            f"You can use: {options}.")


class _Instruction:
    def __init__(self, feature: RefineFeature, text: str, attributes: dict[str, Any]) -> None:
        self.feature = feature
        self.attributes = copy.deepcopy(attributes)
        self.understood = False
        # "thinner" is matched as "thin", but remembered as a comparative
        self.comparatives: set[str] = set()

        def base(match: re.Match) -> str:
            word = match.group(0).lower()
            if word in lx.COMPARATIVES:
                self.comparatives.add(lx.COMPARATIVES[word])
                return lx.COMPARATIVES[word]
            return match.group(0)

        self.raw = text
        self.text = re.sub(r"[A-Za-z]+", base, text)
        self.units = get_extractor().units(self.text)
        self.less = {m.group(1).lower() for m in _LESS.finditer(self.text)}

    # ------------------------------------------------------------------
    def check_other_features(self) -> None:
        """Catch "make the nose thinner" while another feature is selected."""
        mentioned = []
        for u in self.units:
            if u.kind != "slot" or u.entry.slot in {"person", "skin"}:
                continue
            mentioned.append(u.entry.slot)
        if not mentioned or not self.feature.slots:
            return
        if any(slot in self.feature.slots for slot in mentioned):
            return
        if self.feature.key in {"age", "marks", "wrinkles"}:
            return
        other = next((f for f in REFINE_FEATURES if mentioned[0] in f.slots), None)
        if other:
            raise InstructionError(
                f"This is about the {other.label.lower()}, but {self.feature.label.lower()} is "
                f"selected. Select {other.label} and try again.")

    # ------------------------------------------------------------------
    def apply(self) -> dict[str, Any]:
        key = self.feature.key
        removing = bool(_REMOVE.search(self.text))
        if key == "age":
            self.change_age()
        elif key == "marks":
            self.change_marks(removing)
        elif key == "glasses":
            self.change_glasses(removing)
        elif key == "wrinkles":
            self.change_wrinkles(removing)
        elif key == "facial_hair" and removing:
            self.remove_facial_hair()
        elif key == "hair" and removing and self.remove_hair():
            pass
        else:
            self.change_values()
        return self.attributes

    def set(self, field: str, value: str) -> None:
        self.understood = True
        feature = FEATURE_BY_KEY[field]
        if feature.kind == "single":
            self.attributes[field] = value
            return
        group = feature.group_of(value)
        kept = [v for v in self.attributes.get(field) or [] if v not in group.values]
        if field == "facial_hair":
            kept = [v for v in kept if v != "clean-shaven"]
            if value == "clean-shaven":
                kept = []
        if field == "eyes":  # eyes that become narrow are not large any more
            kept = [v for v in kept if {v, value} != {"narrow", "large"}]
        self.attributes[field] = kept + [value]

    def unset(self, field: str, value: str) -> None:
        self.understood = True
        feature = FEATURE_BY_KEY[field]
        if feature.kind == "single":
            self.attributes[field] = None
        else:
            self.attributes[field] = [v for v in self.attributes.get(field) or [] if v != value]

    # -- words such as thin, broad, curly ---------------------------------
    def change_values(self) -> None:
        if self.feature.key == "hair" and "light" in self.comparatives:
            self.step("hair_colour", "light")
        if self.feature.key == "eyebrows" and re.search(r"\bjoin\b", self.text, re.I):
            self.set("eyebrows", "joined")
        for u in self.units:
            if u.entry is None:
                continue
            word = u.text.lower()
            if u.entry.direct:
                for field, value in u.entry.direct.items():
                    if field in self.feature.fields:
                        self.unset(field, value) if word in self.less else self.set(field, value)
                continue
            slot = next((s for s in self.feature.slots if s in u.entry.words), None)
            if slot is None:
                continue
            field, value = u.entry.words[slot]
            if word in self.less:
                self.opposite(field, value)
            elif word in self.comparatives and self.step(field, word):
                self.understood = True
            else:
                self.set(field, value)

    def opposite(self, field: str, value: str) -> None:
        """ "less thick" means thin. Without a clear opposite the value is dropped."""
        others = [v for v in FEATURE_BY_KEY[field].group_of(value).values if v != value]
        if len(others) == 1 and FEATURE_BY_KEY[field].kind == "multi":
            self.set(field, others[0])
        else:
            self.unset(field, value)

    def step(self, field: str, word: str) -> bool:
        """ "longer" hair moves one step up from the present length."""
        def move(scale: list[str], current: str | None, by: int) -> str | None:
            if current not in scale:
                return None
            return scale[max(0, min(len(scale) - 1, scale.index(current) + by))]

        if field == "hair_length":
            by = {"long": 1, "short": -1}.get(word)
            current = self.attributes.get("hair_length")
            if current == "bald":
                new = "short" if by == 1 else None
            else:
                new = move(_HAIR_LENGTHS, current, by) if by else None
        elif field == "hair_colour":
            by = {"dark": 1, "light": -1}.get(word)
            new = move(_COLOURS, self.attributes.get("hair_colour"), by) if by else None
        elif field == "facial_hair":
            by = 1 if word in {"long", "full", "thick", "heavy", "big", "bushy", "large", "dense"} else -1
            beard = next((v for v in self.attributes.get("facial_hair") or [] if v in _BEARDS), None)
            new = move(_BEARDS, beard, by)
            if new == "clean-shaven":
                new = "stubble"  # "shorter" never means "gone"
        else:
            return False
        if new is None:
            return False
        self.set(field, new)
        return True

    # -- features with their own wording ------------------------------------
    def remove_facial_hair(self) -> None:
        self.understood = True
        text = self.text.lower()
        current = self.attributes.get("facial_hair") or []
        only_moustache = re.search(r"m[ou]+stach", text) and not re.search(r"beard|stubble|goatee|facial", text)
        only_beard = re.search(r"beard|stubble|goatee", text) and not re.search(r"m[ou]+stach|facial", text)
        if only_moustache:
            left = [v for v in current if v != "moustache"]
        elif only_beard:
            left = [v for v in current if v == "moustache"]
        else:
            left = []
        self.attributes["facial_hair"] = left or ["clean-shaven"]

    def remove_hair(self) -> bool:
        """ "remove the fringe" drops the style, "remove the hair" means bald."""
        for u in self.units:
            if u.entry and u.entry.direct and "hair_style" in u.entry.direct:
                self.unset("hair_style", u.entry.direct["hair_style"])
                return True
        if any(u.kind == "slot" and u.entry.slot == "hair" for u in self.units):
            self.set("hair_length", "bald")
            return True
        return False

    def change_glasses(self, removing: bool) -> None:
        if removing:
            self.set("glasses", "no glasses")
        elif re.search(r"\b(sun\s?glasses|shades|dark glasses)\b", self.text, re.I):
            self.set("glasses", "sunglasses")
        elif re.search(r"\b(glasses|spectacles|specs)\b", self.text, re.I):
            self.set("glasses", "glasses")

    def change_wrinkles(self, removing: bool) -> None:
        low = self.raw.lower()
        if removing or re.search(r"\b(smooth|fewer|less)\b", low):
            self.understood = True
            deep = self.attributes.get("wrinkles") == "deep wrinkles"
            self.attributes["wrinkles"] = "light wrinkles" if deep and not removing else None
        elif re.search(r"\b(deep|deeper|heavy|heavier|more|many|strong|stronger)\b", low):
            self.set("wrinkles", "deep wrinkles")
        elif re.search(r"\b(light|lighter|fine|some|few|slight|wrinkl\w*|lines?)\b", low):
            self.set("wrinkles", "light wrinkles")

    def change_marks(self, removing: bool) -> None:
        reading = _Reading(self.text, self.units)
        if not removing:
            reading.read_marks(self.text)
            for mark, _, _ in reading.marks:
                if mark["position"] is None and mark["type"] != "freckles":
                    raise InstructionError(
                        f"Say where the {mark['type']} is, for example “{mark['type']} on the left cheek”.")
                self.understood = True
                if mark not in self.attributes["marks"]:
                    self.attributes["marks"] = [*self.attributes["marks"], mark]
            return
        # Read "remove the scar on the chin" as the mark that has to go
        for u in self.units:
            if u.kind == "neg":
                u.kind = "neutral"
        reading.read_marks(self.text)
        before = self.attributes.get("marks") or []
        if not reading.marks:
            self.understood = bool(before)
            self.attributes["marks"] = []
            return
        for mark, _, _ in reading.marks:
            before = [m for m in before if m["type"] != mark["type"]
                      or (mark["position"] and m["position"] != mark["position"])]
        self.understood = True
        self.attributes["marks"] = before

    def change_age(self) -> None:
        low = self.raw.lower()
        direction = 1 if re.search(r"\bolder\b", low) else -1 if re.search(r"\byounger\b", low) else 0
        if direction:
            amount = 10
            match = _YEARS.search(low)
            if match:
                word = match.group(1)
                amount = int(word) if word.isdigit() else _SMALL_NUMBERS.get(word, 10)
            elif re.search(r"\b(bit|little|slightly)\b", low):
                amount = 5
            start = self.attributes.get("age") or {
                "under 20": 18, "20-30": 25, "30-40": 35, "40-50": 45, "50+": 60,
            }.get(self.attributes.get("age_range") or "", 35)
            age = max(MIN_AGE, min(MAX_AGE, start + direction * amount))
            self.attributes["age"], self.attributes["age_range"] = age, age_to_range(age)
            self.understood = True
            return
        found = find_age(self.text)
        if found:
            self.attributes["age_range"], self.attributes["age"] = found[0], found[1]
            self.understood = True
            return
        for u in self.units:
            value = (u.entry.direct or {}).get("age_range") if u.entry else None
            if value is None and u.entry and "person" in u.entry.words:
                field, word_value = u.entry.words["person"]
                value = word_value if field == "age_range" else None
            if value:
                self.attributes["age_range"], self.attributes["age"] = value, None
                self.understood = True
                return


def refine_features_as_dict() -> list[dict[str, Any]]:
    """Feature list for the refinement editor."""
    out = []
    for f in REFINE_FEATURES:
        values = [] if f.key in {"marks", "age"} else [
            v for k in f.fields for v in FEATURE_BY_KEY[k].values]
        out.append({"key": f.key, "label": f.label, "fields": list(f.fields),
                    "example": f.example, "values": values})
    return out
