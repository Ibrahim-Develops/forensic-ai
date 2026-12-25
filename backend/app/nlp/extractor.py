"""Facial attribute extraction with spaCy (FR-NLP-01, FR-NLP-02, FR-DESC-03).

How it works
------------
1. spaCy splits the text into tokens and tags parts of speech.
2. A PhraseMatcher finds every word or phrase from the lexicon.
3. Each descriptive word is attached to the feature it belongs to. This is the
   important step: in "thick moustache and thin lips" the word "thick" must not
   end up on the lips, and in "brown eyes" the hair must not turn brown.
4. Negation ("no beard"), ages, and scars with their positions are read.
5. Contradictions and words that say nothing useful are reported, so the
   investigator can ask the witness again before a sketch is generated.

The result also records which words produced which value, so the interface can show
where every attribute came from.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Iterable

import spacy
from spacy.matcher import PhraseMatcher
from spacy.util import filter_spans

from . import lexicon as lx
from .schema import (
    FEATURE_BY_KEY,
    MAX_AGE,
    MIN_AGE,
    age_to_range,
    clean_attributes,
    empty_attributes,
    missing_fields,
)

SPACY_MODEL = "en_core_web_sm"


# --------------------------------------------------------------------------
# Result
# --------------------------------------------------------------------------
@dataclass
class Extraction:
    attributes: dict[str, Any]
    missing: list[str]
    unclear: list[dict[str, Any]]
    unused: list[str]
    evidence: list[dict[str, Any]]

    def as_dict(self) -> dict[str, Any]:
        return {
            "attributes": self.attributes,
            "missing": self.missing,
            "unclear": self.unclear,
            "unused": self.unused,
            "evidence": self.evidence,
        }


# --------------------------------------------------------------------------
# Lexicon lookup
# --------------------------------------------------------------------------
@dataclass
class Entry:
    """Everything the lexicon knows about one phrase."""

    slot: str | None = None
    words: dict[str, tuple[str, str]] = field(default_factory=dict)  # slot -> (field, value)
    direct: dict[str, str] | None = None
    direct_is_noun: bool = False
    mark: str | None = None
    vague: bool = False
    unsupported: set[str] = field(default_factory=set)
    outside: bool = False
    not_facial: bool = False
    neutral: bool = False


SUBJECTS = {"he", "she", "they"}
NEGATIONS = {"no", "not", "n't", "without", "never", "none", "nil", "neither", "cannot"}
LINKS = {
    "is", "was", "were", "are", "be", "been", "being", "'s", "'re", "look", "looks", "looked",
    "seem", "seems", "seemed", "appear", "appears", "appeared", ":", "=",
}
BUT = {"but", "though", "although", "however", "except", "yet", "while"}
IGNORED_ADJECTIVES = {
    "own", "other", "same", "whole", "entire", "much", "many", "few", "certain", "upper", "lower",
    "left", "right", "overall", "general", "first", "last", "only", "such", "able", "sure",
    "particular", "main", "visible", "clear", "human",
}


def _expand(phrase: str) -> Iterable[str]:
    if "{poss}" not in phrase:
        yield phrase
        return
    for word in ("his", "her", "their", "the"):
        yield phrase.replace("{poss}", word)
    yield re.sub(r"\s*\{poss\}\s*", " ", phrase)


def _ish(word: str) -> str:
    """longish, roundish, biggish"""
    if re.search(r"[^aeiou][aeiou][bdgnt]$", word) and len(word) <= 4:
        word += word[-1]
    return word + "ish"


def _build_entries(tokenise) -> dict[str, Entry]:
    entries: dict[str, Entry] = {}

    def get(phrase: str) -> list[Entry]:
        keys = [" ".join(t.lower_ for t in tokenise(p)) for p in _expand(phrase)]
        return [entries.setdefault(k, Entry()) for k in keys]

    for slot, nouns in lx.SLOT_NOUNS.items():
        for noun in nouns:
            for e in get(noun):
                e.slot = slot
    for slot, fields_ in lx.SLOT_WORDS.items():
        for field_name, values in fields_.items():
            for value, words in values.items():
                for word in words:
                    for e in get(word):
                        e.words[slot] = (field_name, value)
                    if " " not in word and not word.endswith("ish"):
                        for e in get(_ish(word)):
                            e.words[slot] = (field_name, value)
    for kind, values, phrases in lx.DIRECT:
        for phrase in phrases:
            for e in get(phrase):
                e.direct = values
                e.direct_is_noun = kind == "noun"
    for mark, words in lx.MARK_WORDS.items():
        for word in words:
            for e in get(word):
                e.mark = mark
    for word in lx.VAGUE_WORDS:
        for e in get(word):
            e.vague = True
    for slot, words in lx.UNSUPPORTED_WORDS.items():
        for word in words:
            for e in get(word):
                e.unsupported.add(slot)
    for word in lx.OUTSIDE_SCHEMA_NOUNS:
        for e in get(word):
            e.outside = True
    for word in lx.NOT_FACIAL:
        for e in get(word):
            e.not_facial = True
    for word in lx.NEUTRAL_WORDS:
        for e in get(word):
            e.neutral = True
    return entries


# --------------------------------------------------------------------------
# Units: the text as a list of classified pieces
# --------------------------------------------------------------------------
@dataclass
class Unit:
    kind: str
    text: str
    start: int
    end: int
    entry: Entry | None = None

    @property
    def slot(self) -> str | None:
        if self.entry is None:
            return None
        if self.entry.slot:
            return self.entry.slot
        # "moustache" and "stubble" behave like nouns but take no adjectives
        return None


# Kinds that end the search for the noun an adjective belongs to.
NOUN_KINDS = {"slot", "direct_noun", "mark", "noun", "outside"}
SKIP_KINDS = {"word", "vague", "adj", "neutral", "num", "direct_phrase", "used"}


def _normalise(text: str) -> str:
    """Make the text easier to match without changing its length.

    Keeping the length the same means character positions found here can be used to
    highlight words in the original text.
    """
    table = {0x2019: "'", 0x2018: "'", 0x201C: '"', 0x201D: '"', 0x2013: "-", 0x2014: "-",
             0x2011: "-", 0x00A0: " ", 0x0009: " "}
    text = text.translate(table)
    return re.sub(r"(?<=[A-Za-z])-(?=[A-Za-z])", " ", text)


class AttributeExtractor:
    def __init__(self) -> None:
        self.nlp = spacy.load(SPACY_MODEL, disable=["parser", "ner", "lemmatizer"])
        self.entries = _build_entries(self.nlp.make_doc)
        self.matcher = PhraseMatcher(self.nlp.vocab, attr="LOWER")
        self.matcher.add("LEXICON", [self.nlp.make_doc(key) for key in self.entries])

    # -- public ------------------------------------------------------------
    def extract(self, text: str) -> Extraction:
        clean = _normalise(text)
        reading = _Reading(text, self.units(clean))
        reading.run(clean)
        return reading.result()

    def units(self, clean: str) -> list[Unit]:
        doc = self.nlp(clean)
        spans = filter_spans([doc[s:e] for _, s, e in self.matcher(doc)])
        by_start = {s.start: s for s in spans}
        units: list[Unit] = []
        i = 0
        while i < len(doc):
            span = by_start.get(i)
            if span is not None:
                entry = self.entries.get(" ".join(t.lower_ for t in span))
                if entry is not None:
                    units.append(Unit(_kind_of_entry(entry, span.text), span.text,
                                      span.start_char, span.end_char, entry))
                    i = span.end
                    continue
            token = doc[i]
            following = doc[i + 1] if i + 1 < len(doc) else None
            if token.lower_ in {"cut", "cuts"} and token.pos_ == "NOUN" and following is not None \
                    and following.pos_ == "ADP":
                units.append(Unit("mark", token.text, token.idx, token.idx + len(token.text),
                                  Entry(mark="scar")))
                i += 1
                continue
            kind = _kind_of_token(token)
            if kind == "verb" and following is not None and following.lower_ == "been":
                kind = "neutral"  # "his nose had been broken"
            if kind:
                units.append(Unit(kind, token.text, token.idx, token.idx + len(token.text)))
            i += 1
        return units


def _kind_of_entry(entry: Entry, text: str) -> str:
    if entry.not_facial:
        return "noun"
    if entry.mark:
        return "mark"
    if entry.direct:
        return "direct_noun" if entry.direct_is_noun else "direct_phrase"
    if entry.slot:
        return "subject" if text.lower() in SUBJECTS else "slot"
    if entry.outside:
        return "outside"
    if entry.neutral:
        return "neutral"
    if entry.words or entry.unsupported:
        return "word"
    return "vague"


def _kind_of_token(token) -> str | None:
    low = token.lower_
    if token.is_space:
        return "stop" if "\n" in token.text else None
    if low in NEGATIONS:
        return "neg"
    if low in LINKS and not (low == "'s" and token.pos_ == "PART"):
        return "link"
    if low in {"and", "&", "plus", "with"}:
        # "with" starts a new phrase, so it separates like a full clause break
        return "prep" if low == "with" else "and"
    if low in {"or", "nor", "/"}:
        return "or"
    if low in BUT:
        return "but"
    if low in {".", ";", "!", "?", "..."}:
        return "stop"
    if token.is_punct or low in {"-", "(", ")"}:
        return "comma" if low in {",", "-", "(", ")"} else "neutral"
    pos = token.pos_
    if pos in {"DET", "PRON"}:
        return "det"
    if pos == "NUM" or token.like_num:
        return "num"
    if pos in {"NOUN", "PROPN"}:
        return "noun"
    if pos == "ADJ":
        return "adj"
    if pos in {"VERB", "AUX"}:
        return "verb"
    if pos in {"ADP", "SCONJ"}:
        return "prep"
    return "neutral"


# --------------------------------------------------------------------------
# Reading one description
# --------------------------------------------------------------------------
class _Reading:
    def __init__(self, original: str, units: list[Unit]) -> None:
        self.original = original
        self.units = units
        self.negated: set[int] = set()
        # field -> list of (value, unit index or None, weak, start, end)
        self.found: dict[str, list[tuple[str, bool, int, int]]] = {}
        self.marks: list[tuple[dict[str, str | None], int, int]] = []
        self.age: int | None = None
        self.unclear: list[dict[str, Any]] = []
        self.vague: list[tuple[str, str, str]] = []
        self.unused: list[str] = []
        self.no_beard = False
        self.no_moustache = False
        self.described_slots: set[int] = set()
        self.only_negated: list[tuple[str, str, str]] = []

    # -- small helpers -----------------------------------------------------
    def add(self, field_name: str, value: str, start: int, end: int, weak: bool = False) -> None:
        self.found.setdefault(field_name, []).append((value, weak, start, end))

    def flag(self, feature: str | None, words: str, message: str) -> None:
        item = {"feature": feature, "words": words.strip(), "message": message}
        if item not in self.unclear:
            self.unclear.append(item)

    def phrase(self, i: int, j: int) -> str:
        a, b = min(i, j), max(i, j)
        return self.original[self.units[a].start:self.units[b].end]

    # -- main --------------------------------------------------------------
    def run(self, clean: str) -> None:
        self.read_marks(clean)
        self.read_negation()
        self.read_age(clean)
        self.read_words()
        self.read_direct()
        self.read_bare_nouns()
        self.read_gender(clean)
        self.read_outside()

    # -- scars, moles ------------------------------------------------------
    _POSITION = re.compile(
        r"^[^.;]{0,30}?\b(?P<prep>on|above|over|below|under|beneath|near|beside|by|next to|across|"
        r"at|in|around|between|down|through|from)\s+(?:the\s+|his\s+|her\s+|their\s+|a\s+)?"
        r"(?:(?P<side1>left|right)\s+(?:hand\s+)?(?:side\s+)?(?:of\s+)?(?:the\s+|his\s+|her\s+|their\s+)?)?"
        r"(?:(?:side|middle|top|end|tip|bridge|corner|edge|centre|center)\s+of\s+"
        r"(?:the\s+|his\s+|her\s+|their\s+)?)?"
        r"(?P<which>both|upper|lower|left|right)?\s*"
        r"(?P<place>cheekbones?|cheeks?|eyebrows?|brows?|eyes?|eyelids?|forehead|temple|nose|lips?|"
        r"mouth|chin|jaw(?:line)?|neck|throat|face|head)\b",
        re.IGNORECASE,
    )

    def read_marks(self, clean: str) -> None:
        for i, u in enumerate(self.units):
            if u.kind != "mark" or self.is_denied(i) or self.is_form_label(i):
                continue
            mark = {"type": u.entry.mark, "position": None}
            end = u.end
            match = self._POSITION.match(clean[u.end:])
            # Do not read a position across another mark or across a comma list
            if match and "," not in match.group(0) and not self._other_mark_within(i, u.end + match.end()):
                end = u.end + match.end()
                mark["position"], question = _mark_position(match)
                for other in self.units:
                    if u.end <= other.start < end:
                        other.kind = "used"
                if question:
                    self.flag("marks", self.original[u.start:end], question)
            else:
                # "left cheek scar"
                before = re.search(r"\b(left|right)\s+(cheek|eyebrow)\s*$", clean[:u.start], re.I)
                if before:
                    mark["position"] = f"{before.group(1)} {before.group(2)}".lower()
                    for other in self.units:
                        if before.start() <= other.start < u.start:
                            other.kind = "used"
                elif mark["type"] != "freckles":
                    self.flag("marks", u.text, f"Where on the face was the {mark['type']}?")
            self.marks.append((mark, u.start, end))

    def _other_mark_within(self, i: int, end: int) -> bool:
        return any(o.kind == "mark" and self.units[i].end <= o.start < end for o in self.units)

    def is_form_label(self, i: int) -> bool:
        """ "Scars and marks: none" or "Scars: a cut on the chin". Here "scars" only names the field."""
        for j in range(i + 1, min(i + 5, len(self.units))):
            if self.units[j].text == ":":
                for u in self.units[j + 1:]:
                    if u.kind in {"mark", "neg"}:
                        return True
                    if u.kind == "stop":
                        break
                return False
            if self.units[j].kind not in {"and", "or", "comma", "noun", "mark", "adj", "neutral"}:
                return False
        return False

    def is_denied(self, i: int) -> bool:
        """True when unit i is inside a negation, looking at the words just before it."""
        for j in range(i - 1, -1, -1):
            kind = self.units[j].kind
            if kind == "neg":
                return True
            if kind in {"stop", "comma", "but", "and", "subject"}:
                return False
        return False

    # -- negation ----------------------------------------------------------
    def read_negation(self) -> None:
        n = len(self.units)
        for i, u in enumerate(self.units):
            if u.kind != "neg":
                continue
            following = self.units[i + 1].kind if i + 1 < n else "stop"
            if following in {"stop", "comma"} or u.text.lower() in {"none", "nil"}:
                # "beard: none", "hair: no"
                for j in range(i - 1, -1, -1):
                    if self.units[j].kind in {"slot", "direct_noun", "mark"}:
                        self.negated.add(j)
                        break
                    if self.units[j].kind not in {"link", "neutral", "det"}:
                        break
                continue
            if self.is_unknown(i):
                for j in range(i + 1, n):
                    if self.units[j].kind in {"stop", "but", "and", "comma"}:
                        break
                    self.units[j].kind = "used"
                continue
            for j in range(i + 1, n):
                kind = self.units[j].kind
                if kind in {"stop", "but", "and", "subject"}:
                    break
                if kind == "comma" and not (j + 1 < n and self.units[j + 1].kind == "or"):
                    break
                self.negated.add(j)

    def is_unknown(self, i: int) -> bool:
        """Does the negation at i say "couldn't see" / "don't remember" / "not sure"?"""
        could = i > 0 and self.units[i - 1].text.lower() in {"could", "can", "ca"}
        for u in self.units[i + 1:i + 4]:
            if u.kind in {"stop", "comma", "but", "and"}:
                return False
            word = u.text.lower()
            if word in lx.UNKNOWN_WORDS or (could and word in lx.UNKNOWN_AFTER_COULD):
                return True
        return False

    # -- age ---------------------------------------------------------------
    def read_age(self, clean: str) -> None:
        hit = find_age(clean)
        if hit is None:
            return
        age_range, age, start, end = hit
        self.age = age
        # A number beats words such as "young", so anything else on age is ignored.
        self.add("age_range", age_range, start, end)

    # -- adjectives --------------------------------------------------------
    def look_right(self, i: int) -> tuple[int, bool] | None:
        """The noun that follows, and whether a comma or "and" had to be crossed."""
        crossed = False
        for j in range(i + 1, len(self.units)):
            kind = self.units[j].kind
            if kind in NOUN_KINDS:
                return j, crossed
            if kind in {"comma", "and", "or"}:
                crossed = True
            elif kind == "but" and self.units[j + 1:j + 2] and self.units[j + 1].kind == "neg":
                crossed = True
            elif kind not in SKIP_KINDS and not (kind == "neg" and crossed):
                return None
        return None

    def look_left(self, i: int) -> tuple[int, bool] | None:
        """The noun that comes before, and whether it is firmly connected.

        Firm means joined by "was", a colon, or standing right next to the word.
        """
        linked = crossed = False
        for j in range(i - 1, -1, -1):
            kind = self.units[j].kind
            if kind in NOUN_KINDS or kind == "subject":
                return j, linked or not crossed
            if kind == "link":
                if j > 0 and self.units[j - 1].kind in {"and", "comma"}:
                    subject = self.subject_before(j)
                    return (subject, True) if subject is not None else None
                linked = True
            elif kind in {"comma", "and", "or"}:
                crossed = True
            elif kind not in SKIP_KINDS | {"neg", "det"}:
                return None
        return None

    def subject_before(self, i: int) -> int | None:
        """Who or what is the subject of a verb whose subject was left out?"""
        seen_verb = False
        for j in range(i - 1, -1, -1):
            kind = self.units[j].kind
            if kind == "stop":
                return None
            if kind in {"link", "verb"}:
                seen_verb = True
            elif seen_verb and (kind in NOUN_KINDS or kind == "subject"):
                return j
        return None

    def slot_at(self, j: int) -> str | None:
        unit = self.units[j]
        return unit.entry.slot if unit.entry and unit.kind in {"slot", "subject"} else None

    def accepts(self, j: int, entry: Entry) -> bool:
        slot = self.slot_at(j)
        return slot is not None and slot in entry.words

    def choose_target(self, i: int) -> tuple[int | None, bool]:
        """Which noun does the word at i describe? Returns (index, is_certain)."""
        entry = self.units[i].entry or Entry()
        right, left = self.look_right(i), self.look_left(i)

        if right and not right[1]:
            return right[0], True
        if left and left[1]:
            if not self.accepts(left[0], entry) and right and self.accepts(right[0], entry):
                return right[0], True
            return left[0], True
        if right and self.accepts(right[0], entry):
            return right[0], True
        if left and self.accepts(left[0], entry):
            return left[0], True
        return None, False

    def read_words(self) -> None:
        last_slot: int | None = None
        for i, u in enumerate(self.units):
            if u.kind == "slot" and self.slot_at(i) != "person":
                last_slot = i
            if u.kind not in {"word", "vague", "adj"}:
                continue

            target, certain = self.choose_target(i)
            entry = u.entry or Entry()

            if target is None and last_slot is not None and self.accepts(last_slot, entry):
                target = last_slot  # "His hair was grey. Short and curly."
            if target is None:
                slots = [s for s in entry.words if s not in {"person", "jaw"}]
                if len(slots) == 1 and i not in self.negated:
                    self.assign(i, slots[0], entry)  # only hair can be "curly"
                continue

            slot = self.slot_at(target)
            if slot is None or slot == "skin":
                continue
            if i in self.negated or target in self.negated:
                if slot != "person" and slot in entry.words:
                    self.described_slots.add(target)
                    key = entry.words[slot][0]
                    self.only_negated.append((key, f"not {u.text}",
                                              f"“Not {u.text.lower()}” only says what it was not. "
                                              f"{FEATURE_BY_KEY[key].question}"))
                continue
            if slot in entry.words:
                self.described_slots.add(target)
                self.assign(i, slot, entry)
            elif slot != "person" and certain:
                self.not_understood(i, target, slot)

    def assign(self, i: int, slot: str, entry: Entry) -> None:
        key, value = entry.words[slot]
        u = self.units[i]
        weak = u.text.lower() in lx.WEAK_WORDS.get(slot, set())
        self.add(key, value, u.start, u.end, weak)

    def not_understood(self, i: int, target: int, slot: str) -> None:
        """A word clearly describes a feature but has no value in the schema."""
        u = self.units[i]
        word = u.text.lower()
        key = SLOT_TO_FEATURE.get(slot)
        if key is None or word in IGNORED_ADJECTIVES:
            return
        noun = self.units[target].text.lower()
        if u.kind == "vague":
            self.vague.append((key, f"{word} {noun}",
                               f"“{u.text}” does not describe the {noun}. {FEATURE_BY_KEY[key].question}"))
        elif u.entry and slot in u.entry.unsupported:
            self.unused.append(f"{word} {noun}")
        elif u.kind == "adj":
            self.flag(key, f"{word} {noun}",
                      f"“{u.text}” was not recognised for the {noun}. {FEATURE_BY_KEY[key].question}")

    # -- self-contained expressions ---------------------------------------
    def read_direct(self) -> None:
        for i, u in enumerate(self.units):
            if u.kind not in {"direct_noun", "direct_phrase"}:
                continue
            values = u.entry.direct
            if i in self.negated:
                if "glasses" in values:
                    self.add("glasses", "no glasses", u.start, u.end)
                elif values.get("facial_hair") == "moustache":
                    self.no_moustache = True
                elif values.get("facial_hair") in {"stubble", "goatee"}:
                    self.no_beard = True
                continue
            for key, value in values.items():
                self.add(key, value, u.start, u.end)

        # "one thick eyebrow going all the way across"
        text = " ".join(u.text.lower() for u in self.units)
        if re.search(r"\b(one|single|continuous)\b(?:\s+\w+){0,2}\s+eyebrow\b", text):
            for u in self.units:
                if u.kind == "slot" and u.entry.slot == "eyebrows":
                    self.add("eyebrows", "joined", u.start, u.end)
                    break

    def read_bare_nouns(self) -> None:
        """Nouns that mean something even without an adjective: "a beard", "no hair"."""
        for i, u in enumerate(self.units):
            slot = self.slot_at(i) if u.kind == "slot" else None
            if slot == "beard":
                if i in self.negated:
                    # "no beard", but not "he did not have a long beard"
                    self.no_beard = self.no_beard or i not in self.described_slots
                elif i not in self.described_slots and u.text.lower() == "beard":
                    self.add("facial_hair", "full beard", u.start, u.end)
                    self.flag("facial_hair", u.text,
                              "Was the beard light stubble, short, or full? “Full beard” is assumed.")
            elif slot == "hair" and i in self.negated and u.text.lower() in {"hair", "hairs"}:
                has_words = any(v for k, v in self.found.items() if k.startswith("hair_"))
                denied_word = any(self.units[j].kind == "word" for j in self.negated if abs(j - i) < 4)
                if not has_words and not denied_word:
                    self.add("hair_length", "bald", u.start, u.end)

    # -- gender ------------------------------------------------------------
    def read_gender(self, clean: str) -> None:
        for table in (lx.GENDER_NOUNS, lx.GENDER_PRONOUNS):
            hits: dict[str, tuple[int, int]] = {}
            for i, u in enumerate(self.units):
                if i in self.negated:
                    continue
                for word in re.finditer(r"[A-Za-z]+", clean[u.start:u.end]):
                    for gender, words in table.items():
                        if word.group(0).lower() in words:
                            hits.setdefault(gender, (u.start + word.start(), u.start + word.end()))
            if len(hits) == 1:
                gender, (start, end) = next(iter(hits.items()))
                self.add("gender", gender, start, end)
                return
            if len(hits) > 1:
                first = min(hits, key=lambda g: hits[g][0])
                self.add("gender", first, *hits[first])
                self.flag("gender", "man and woman",
                          "The text mentions both a man and a woman. Which one is the sketch of?")
                return

    # -- outside the schema ------------------------------------------------
    def read_outside(self) -> None:
        for i, u in enumerate(self.units):
            if u.kind != "outside" and not (u.kind == "slot" and u.entry.slot == "skin"):
                continue
            if i in self.negated:
                continue
            j = i
            while j > 0 and self.units[j - 1].kind in {"word", "vague", "adj"}:
                j -= 1
            if j == i and u.text.lower() in PLAIN_BODY_PARTS:
                continue  # "a tattoo on his neck" says nothing about the neck itself
            self.unused.append(self.phrase(j, i).lower())

    # -- putting it together ----------------------------------------------
    def result(self) -> Extraction:
        attributes = empty_attributes()
        evidence: list[dict[str, Any]] = []

        def note(key: str, value: str, start: int, end: int) -> None:
            evidence.append({"feature": key, "value": value, "start": start, "end": end,
                             "text": self.original[start:end]})

        if self.no_moustache:
            self.found["facial_hair"] = [
                h for h in self.found.get("facial_hair", []) if h[0] != "moustache"]
        if self.no_beard and not any(h[0] != "moustache" for h in self.found.get("facial_hair", [])):
            if not self.found.get("facial_hair"):
                at = next((u for i, u in enumerate(self.units) if i in self.negated
                           and (u.slot == "beard" or (u.entry and u.entry.direct
                                                     and "facial_hair" in u.entry.direct))), None)
                self.add("facial_hair", "clean-shaven", at.start if at else 0, at.end if at else 0)

        for key, hits in self.found.items():
            if not hits:
                continue
            feature = FEATURE_BY_KEY[key]
            if key == "age_range":
                hits = hits[:1]  # read_age runs first, so a number always wins
            if feature.kind == "single":
                groups = {feature.label: hits}
            else:
                groups = {}
                for hit in hits:
                    group = feature.group_of(hit[0])
                    groups.setdefault(group.label, []).append(hit)

            chosen: list[str] = []
            for group_hits in groups.values():
                strong = [h for h in group_hits if not h[1]] or group_hits
                if key == "hair_length" and any(h[0] == "bald" for h in strong):
                    strong = [h for h in strong if h[0] == "bald"]
                value = strong[0][0]
                for hit in strong:
                    if hit[0] == value:
                        note(key, value, hit[2], hit[3])
                others = list(dict.fromkeys(h[0] for h in strong if h[0] != value))
                if others:
                    both = " and ".join([value, *others])
                    self.flag(key, both,
                              f"The text gives more than one answer for {feature.label.lower()}: "
                              f"{both}. “{value}” is used unless you change it.")
                chosen.append(value)
            attributes[key] = chosen[0] if feature.kind == "single" else chosen

        attributes["age"] = self.age
        for mark, start, end in self.marks:
            attributes["marks"].append(mark)
            note("marks", mark["type"], start, end)

        attributes = clean_attributes(attributes)
        lost = [e["text"].lower() for e in evidence if attributes[e["feature"]] in (None, [])]
        if lost:  # only a bald head removes values: it has no hair type, colour or style
            words = ", ".join(dict.fromkeys(lost))
            self.flag("hair_length", words, f"The text says bald but also “{words}”. Only “bald” is used "
                                            "unless you change it.")
        # "A normal nose" and "not a big nose" are no longer open once the nose is described
        for key, words, message in [*self.vague, *self.only_negated]:
            if attributes[key] in (None, []):
                self.flag(key, words, message)
        kept = {k for k, v in attributes.items() if v not in (None, [])}
        evidence = [e for e in evidence if e["feature"] in kept]
        evidence.sort(key=lambda e: e["start"])
        return Extraction(attributes, missing_fields(attributes), self.unclear,
                          list(dict.fromkeys(self.unused)), evidence)


PLAIN_BODY_PARTS = {"skin", "chin", "cheek", "cheeks", "forehead", "neck", "teeth", "tooth"}

SLOT_TO_FEATURE = {
    "face": "face_shape", "hair": "hair_type", "eyebrows": "eyebrows", "eyes": "eyes",
    "nose": "nose", "lips": "lips", "mouth": "lips", "beard": "facial_hair", "ears": "ears",
}


def _mark_position(match: re.Match) -> tuple[str | None, str | None]:
    """Turn the words after "scar ..." into a position from the schema.

    Returns (position, follow-up question).
    """
    place = match.group("place").lower()
    which = (match.group("which") or "").lower()
    side = (match.group("side1") or "").lower() or (which if which in {"left", "right"} else "")

    if place.startswith("cheek"):
        if side:
            return f"{side} cheek", None
        if which == "both" or place.endswith("s"):
            return "cheeks", None
        return None, "Was it on the left or the right cheek?"
    if place.startswith(("eyebrow", "brow")):
        return (f"{side} eyebrow", None) if side else (None, "Which eyebrow: left or right?")
    if place.startswith("eye"):
        return (f"near {side} eye", None) if side else (None, "Near which eye: left or right?")
    if place in {"forehead", "temple"}:
        return "forehead", None
    if place in {"lip", "lips", "mouth"}:
        return ("chin" if which == "lower" else "upper lip"), None
    if place.startswith("jaw"):
        return "jaw", None
    if place in {"neck", "throat"}:
        return "neck", None
    if place in {"face", "head"}:
        return (f"{side} cheek", None) if side else (None, "Where on the face was it?")
    return place, None  # nose, chin


# --------------------------------------------------------------------------
# Age
# --------------------------------------------------------------------------
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60,
         "seventy": 70, "eighty": 80, "ninety": 90}
_UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
          "eight": 8, "nine": 9}
_TEENS = {"fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19}
_DECADES = {"teens": 10, "twenties": 20, "thirties": 30, "forties": 40, "fourties": 40,
            "fifties": 50, "sixties": 60, "seventies": 70, "eighties": 80, "nineties": 90}

_NUM = (r"(?:\d{2}|(?:" + "|".join(_TENS) + r")(?:[\s-](?:" + "|".join(_UNITS) + r"))?|"
        + "|".join(_TEENS) + r")")
# Numbers that are heights, weights, distances or times, not ages
_NOT_AGE = (r"(?!\s*(?:feet|foot|ft|inch|inches|cm|mm|kg|kgs|kilos?|pounds?|lbs|metres?|meters?|"
            r"yards?|km|miles?|minutes?|hours?|days?|weeks?|months?|am\b|pm\b|o'clock|percent|"
            r"people|times|['\"%]|[:.]\d))")
_CUE = (r"(?:around|about|approximately|approx\.?|roughly|nearly|almost|maybe|perhaps|probably|"
        r"possibly|aged?\s*[:=]?|say|was|is|were|looked|looks|like|of|over|under|above|below)")

_RANGE_RE = re.compile(rf"\b({_NUM})\s*(?:-|to|or|and)\s*({_NUM})\b{_NOT_AGE}", re.I)
_DECADE_RE = re.compile(
    r"\b(?:(early|mid|middle|late)(?:\s*(?:to|-)\s*(?:mid|late))?[\s-]*)?"
    r"(teens|twenties|thirties|forties|fourties|fifties|sixties|seventies|eighties|nineties|"
    r"[2-9]0'?s)\b", re.I)
_AGE_RES = [
    re.compile(rf"\b({_NUM})[\s-]*(?:years?|yrs?|y/?o)\b", re.I),
    re.compile(rf"\b{_CUE}\s+(?:about\s+|around\s+|roughly\s+)?({_NUM})\b{_NOT_AGE}", re.I),
    re.compile(rf"\b({_NUM})\s*(?:or so|ish)\b", re.I),
    re.compile(rf"(?:^|[,.;:])\s*({_NUM})\s*(?=$|[,.;])", re.I),
]


def _to_number(text: str) -> int:
    text = text.lower().strip()
    if text.isdigit():
        return int(text)
    if text in _TEENS:
        return _TEENS[text]
    parts = re.split(r"[\s-]+", text)
    return _TENS[parts[0]] + (_UNITS[parts[1]] if len(parts) > 1 else 0)


def find_age(text: str) -> tuple[str, int | None, int, int] | None:
    """Find an age. Returns (schema range, approximate age or None, start, end)."""
    for m in _RANGE_RE.finditer(text):
        low, high = _to_number(m.group(1)), _to_number(m.group(2))
        if MIN_AGE <= low < high <= MAX_AGE:
            label = f"{low}-{high}"
            if label in FEATURE_BY_KEY["age_range"].values:
                return label, None, m.start(), m.end()
            middle = (low + high) // 2
            return age_to_range(middle), middle, m.start(), m.end()

    for pattern in _AGE_RES:
        for m in pattern.finditer(text):
            age = _to_number(m.group(1))
            if MIN_AGE <= age <= MAX_AGE:
                return age_to_range(age), age, m.start(), m.end()

    m = _DECADE_RE.search(text)
    if m:
        part, word = (m.group(1) or "").lower(), m.group(2).lower()
        base = _DECADES.get(word) or int(word[:2])
        offset = {"early": 2, "mid": 5, "middle": 5, "late": 8}.get(part)
        if offset is None and base >= 50:
            offset = 5  # the schema has one range for 50+, so keep the decade
        age = base + offset if offset is not None else None
        if base == 10:
            age = max(MIN_AGE, age or 17)
        return age_to_range(age if age is not None else base), age, m.start(), m.end()
    return None


@lru_cache(maxsize=1)
def get_extractor() -> AttributeExtractor:
    """The spaCy model is loaded once per process."""
    return AttributeExtractor()


def extract(text: str) -> Extraction:
    return get_extractor().extract(text)
