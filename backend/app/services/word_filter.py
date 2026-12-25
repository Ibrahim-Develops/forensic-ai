"""Rejects descriptions that abuse a protected group (SRS 4.5).

Two checks are made:

* known slurs. They are stored as hashes so the words themselves do not sit in the
  source code. To add one, run ``python -m app.services.word_filter`` and type it in.
* an insult aimed at a group ("filthy <group>", "<group> are vermin").

Ordinary descriptions must pass: "Black man", "dirty black hair" and "ugly scar" are not
abuse. The insult therefore has to be attached to the group, not just appear nearby.
"""

import hashlib
import re

MESSAGE = (
    "This description contains abusive language about a group of people. "
    "Describe only what the face looked like."
)

_SLUR_HASHES = {
    "08a841e996781e9e77d30a4e",
    "120f6e5b4ea32f65bda68452",
    "158869a97379229b7681efae",
    "16ea09fc78ca83ca502cbcf2",
    "22fc75e65a0e9d34324092a7",
    "27a62b68179c96f50c673276",
    "27eb0c4ad7072067f2155890",
    "325c687181b4f5161792837b",
    "333f7618092958c75b8c5af6",
    "3b1e0d7c5dd45583867e8979",
    "886d51e97ad7931d0d2af843",
    "8f5083e3e5c7dc8932f2bf58",
    "98b52c4b6b7d1f48e7477a5c",
    "9915ba2d822280f22c283df4",
    "b3cec2f6ece2cef2abef927e",
    "bd331fb1d24298f52943034a",
    "c3de533e9b7fe63b79f64868",
    "cc02032349c833ac5e97bac0",
    "dc675e448132fd2a4fed47c1",
    "e7b98c6aa5b944e0b315d350",
    "eef3bd091670c3447022d619",
    "f9d0d9b18ae9033a5ea36df1",
}

_INSULTS = (
    r"(?:dirty|filthy|stinking|smelly|scum|vermin|subhumans?|inferior|savages?|barbarians?|"
    r"barbaric|primitive|disgusting|worthless|evil|lying|thieving|cockroach(?:es)?|parasites?|"
    r"rats?|pigs?|dogs?|animals?|monkeys?|apes?|terrorists?|degenerates?|freaks?|trash|garbage|"
    r"stupid|ugly|bloody|damn)"
)
_PEOPLE = r"(?:people|persons?|man|men|woman|women|guys?|boys?|girls?|lad(?:y|ies)|folks?)"
_GROUPS = (
    r"(?:muslims?|christians?|hindus?|sikhs?|jews?|jewish|ahmadis?|shias?|shiites?|sunnis?|"
    r"atheists?|buddhists?|parsis?|blacks|whites|(?:black|white|brown)\s+" + _PEOPLE + r"|"
    r"africans?|asians?|arabs?|pakistanis?|indians?|afghans?|bengalis?|punjabis?|sindhis?|"
    r"pashtuns?|pathans?|baloch(?:is?)?|saraikis?|muhajirs?|hazaras?|kashmiris?|chinese|"
    r"gyps(?:y|ies)|immigrants?|refugees?|foreigners?|women|females|gays?|lesbians?|"
    r"homosexuals?|transgenders?|trans\s+" + _PEOPLE + r"|hijras?|khwaja\s+siras?|"
    r"disabled(?:\s+" + _PEOPLE + r")?|cripples?)"
)
_FILLER = r"(?:(?:all|just|such|a|an|the|these|those|old|little|typical|nothing|but)\s+)*"

_PATTERNS = [
    re.compile(rf"\b{_INSULTS}\s+{_FILLER}{_GROUPS}\b", re.I),
    re.compile(rf"\b{_GROUPS}\s+(?:are|is|were|was)\s+{_FILLER}{_INSULTS}\b", re.I),
    re.compile(rf"\b{_GROUPS}\s+(?:scum|vermin|terrorists?|dogs?|pigs?|rats?|savages?|animals?|"
               r"trash|garbage|parasites?)\b", re.I),
    re.compile(rf"\b(?:hate|kill|exterminate|get\s+rid\s+of)\s+{_FILLER}{_GROUPS}\b", re.I),
]


def _hash(word: str) -> str:
    return hashlib.sha256(word.lower().encode()).hexdigest()[:24]


def is_abusive(text: str) -> bool:
    words = re.findall(r"[a-z]+", text.lower())
    for word in words:
        if any(_hash(form) in _SLUR_HASHES for form in {word, word.removesuffix("s")}):
            return True
    return any(p.search(text) for p in _PATTERNS)


if __name__ == "__main__":
    print(_hash(input("Word to add (copy the printed code into _SLUR_HASHES): ").strip()))
