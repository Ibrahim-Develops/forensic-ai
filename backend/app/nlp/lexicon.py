"""Word lists used by the extractor (FR-NLP-02).

Everything a witness might say is mapped here onto the fixed values of the schema,
so "fat nose" becomes nose = broad and "no hair" becomes hair_length = bald. To
teach the system a new word, add it to the right list below; no code changes.

Write phrases in lower case and without hyphens: the extractor turns "deep-set"
into "deep set" before matching. ``{poss}`` expands to his / her / their / the.
"""

from __future__ import annotations

# --------------------------------------------------------------------------
# Nouns that name a part of the face. The key is a "slot": the thing that an
# adjective such as "thick" can attach itself to.
# --------------------------------------------------------------------------
SLOT_NOUNS: dict[str, list[str]] = {
    "person": [
        "man", "male", "guy", "boy", "gentleman", "gent", "fellow", "bloke", "lad", "chap",
        "dude", "woman", "female", "lady", "girl", "person", "suspect", "individual",
        "he", "she", "they",
    ],
    "face": ["face", "face shape", "shape of {poss} face", "facial shape"],
    "jaw": ["jaw", "jawline", "jaw line"],
    "skin": ["skin"],
    "hair": ["hair", "hairs", "haircut", "hair cut", "hairstyle", "hair style", "hairline"],
    "eyebrows": ["eyebrow", "eyebrows", "eye brows", "eye brow", "brow", "brows"],
    "eyes": ["eye", "eyes", "eyelid", "eyelids"],
    "nose": ["nose"],
    "lips": ["lip", "lips", "upper lip", "lower lip"],
    "mouth": ["mouth"],
    "beard": ["beard", "facial hair"],
    "ears": ["ear", "ears"],
}

# --------------------------------------------------------------------------
# Adjectives, per slot: {slot: {field: {value: [words]}}}
# The same word can mean different things on different features: "thick" eyebrows
# stay thick, while "thick" lips are full and a "thick" beard is a full beard.
# --------------------------------------------------------------------------
_FACE_SHAPES = {
    "oval": ["oval", "oval shaped", "egg shaped"],
    "round": ["round", "round shaped", "rounded", "circular", "chubby", "plump", "fat", "puffy"],
    "square": ["square", "square shaped", "squarish", "boxy"],
    "long": ["long", "narrow", "thin", "slim", "skinny", "lean", "gaunt", "oblong",
             "elongated", "rectangular", "long shaped"],
    "heart": ["heart", "heart shaped", "triangular", "v shaped", "inverted triangle"],
}

SLOT_WORDS: dict[str, dict[str, dict[str, list[str]]]] = {
    "person": {
        "age_range": {
            "20-30": ["young"],
            "50+": ["old", "older", "aged"],
        },
        "hair_colour": {"blonde": ["blonde", "blond"], "brown": ["brunette"]},
    },
    "face": {"face_shape": _FACE_SHAPES},
    "jaw": {"face_shape": {"square": ["square", "square shaped"]}},
    "hair": {
        "hair_length": {
            "short": ["short", "cropped", "close cropped", "short cut"],
            "medium": ["medium", "medium length", "mid length", "shoulder length",
                       "collar length", "chin length"],
            "long": ["long", "waist length", "lengthy"],
        },
        "hair_type": {
            "straight": ["straight", "silky straight", "poker straight"],
            "wavy": ["wavy", "waved"],
            "curly": ["curly", "curley", "frizzy", "kinky", "coily", "permed", "afro"],
        },
        "hair_colour": {
            "black": ["black", "jet black", "dark", "dark black"],
            "brown": ["brown", "dark brown", "light brown", "brownish", "chestnut", "brunette"],
            "blonde": ["blonde", "blond", "golden", "fair", "dirty blonde", "dirty blond"],
            "red": ["red", "reddish", "ginger", "auburn", "hennaed", "orange"],
            "grey": ["grey", "gray", "greying", "graying", "greyish", "silver",
                     "salt and pepper", "black and grey", "black and gray"],
            "white": ["white", "snow white"],
        },
        "hair_style": {
            "receding": ["receding", "thinning"],
            "spiky": ["spiky", "spikey", "spiked"],
            "messy": ["messy", "untidy", "unkempt", "scruffy", "tousled", "dishevelled", "uncombed"],
        },
    },
    "eyebrows": {
        "eyebrows": {
            "thin": ["thin", "fine", "sparse", "light", "narrow", "plucked", "skinny"],
            "thick": ["thick", "bushy", "heavy", "dense", "full", "big"],
            "arched": ["arched", "curved", "high arched", "arching"],
            "straight": ["straight", "flat"],
            "joined": ["joined", "connected", "touching", "joint"],
        },
    },
    "eyes": {
        "eyes": {
            "small": ["small", "little", "tiny", "beady"],
            "large": ["large", "big", "wide", "huge", "massive", "bulging", "wide open"],
            "narrow": ["narrow", "squinty", "squinting", "half closed", "slit like"],
            "droopy": ["droopy", "drooping", "hooded", "sleepy", "saggy", "sagging"],
            "deep-set": ["deep set", "deepset", "sunken", "deep", "hollow"],
        },
    },
    "nose": {
        "nose": {
            "thin": ["thin", "narrow", "slim", "sharp", "slender", "pointed", "pointy", "skinny"],
            "broad": ["broad", "wide", "fat", "big", "large", "thick", "bulbous", "huge"],
            "short": ["short", "small", "little", "tiny", "button", "stubby", "snub"],
            "long": ["long", "lengthy"],
            "hooked": ["hooked", "hook", "aquiline", "roman", "beaked", "curved", "hawk like"],
            "flat": ["flat", "flattened", "flattish"],
        },
    },
    "lips": {
        "lips": {
            "thin": ["thin", "narrow", "fine"],
            "full": ["full", "thick", "plump", "fat", "fleshy", "big", "large", "puffy"],
            "small": ["small", "little", "tiny"],
            "wide": ["wide", "broad"],
        },
    },
    "mouth": {
        "lips": {
            "small": ["small", "little", "tiny", "narrow"],
            "wide": ["wide", "broad", "big", "large"],
        },
    },
    "beard": {
        "facial_hair": {
            "stubble": ["light", "slight", "faint", "patchy"],
            "short beard": ["short", "small", "trimmed", "neatly trimmed", "neat", "thin", "medium"],
            "full beard": ["full", "long", "thick", "big", "bushy", "heavy", "dense", "large", "huge"],
        },
    },
    "ears": {
        "ears": {
            "small": ["small", "little", "tiny"],
            "large": ["large", "big", "huge"],
            "protruding": ["protruding", "prominent", "sticking out"],
            "pointed": ["pointed", "pointy"],
        },
    },
}

# When two words give different values for the same feature, these give way to the
# more specific one: a "thin oval face" is an oval face.
WEAK_WORDS: dict[str, set[str]] = {
    "face": {"thin", "narrow", "slim", "skinny", "lean", "gaunt", "fat", "plump", "puffy",
             "chubby"},
    "hair": {"dark", "fair"},
}

# --------------------------------------------------------------------------
# Expressions that carry a feature and its value on their own.
# kind "noun" ones absorb adjectives in front of them ("thick moustache" must
# not make the eyebrows thick); kind "phrase" ones do not.
# --------------------------------------------------------------------------
DIRECT: list[tuple[str, dict[str, str], list[str]]] = [
    # age
    ("phrase", {"age_range": "under 20"}, ["teenage", "teenager", "teen", "adolescent"]),
    ("phrase", {"age_range": "40-50"}, ["middle aged", "middle age"]),
    ("phrase", {"age_range": "50+"}, ["elderly", "senior", "senior citizen"]),
    # hair length
    ("phrase", {"hair_length": "bald"},
     ["bald", "bald headed", "bald head", "hairless", "no hair", "shaved head", "shaven head",
      "shaved bald", "completely shaved", "hardly any hair", "almost no hair", "barely any hair"]),
    ("phrase", {"hair_length": "medium"},
     ["to {poss} shoulders", "to {poss} shoulder", "down to {poss} shoulders",
      "to {poss} collar", "down to {poss} collar", "bob cut"]),
    ("phrase", {"hair_length": "long"},
     ["to {poss} waist", "down to {poss} waist", "past {poss} shoulders", "down {poss} back",
      "below {poss} shoulders"]),
    ("phrase", {"hair_length": "short"}, ["cut very short", "cut short", "fade", "faded sides"]),
    # hair type
    ("noun", {"hair_type": "curly"}, ["curls", "ringlets"]),
    # hair style
    ("noun", {"hair_style": "side part"}, ["side part", "side parting"]),
    ("phrase", {"hair_style": "side part"},
     ["side parted", "parted on {poss} side", "parted on {poss} left", "parted on {poss} right",
      "parted to {poss} side", "parted at {poss} side", "parted to {poss} left",
      "parted to {poss} right"]),
    ("noun", {"hair_style": "centre part"},
     ["centre part", "center part", "centre parting", "center parting", "middle part",
      "middle parting"]),
    ("phrase", {"hair_style": "centre part"},
     ["parted in the middle", "parted in the centre", "parted in the center",
      "parted down the middle", "centre parted", "center parted"]),
    ("phrase", {"hair_style": "back-combed"},
     ["back combed", "combed back", "combed backwards", "combed backward", "slicked back",
      "swept back", "brushed back", "slick back", "pushed back"]),
    ("noun", {"hair_style": "crew cut", "hair_length": "short"},
     ["crew cut", "crewcut", "buzz cut", "buzzcut", "military cut", "army cut", "soldier cut"]),
    ("noun", {"hair_style": "fringe"}, ["fringe", "bangs"]),
    ("phrase", {"hair_style": "receding"}, ["balding", "going bald", "receding hairline",
                                            "losing {poss} hair"]),
    ("noun", {"hair_style": "receding"}, ["bald patch", "bald spot"]),
    ("noun", {"hair_style": "ponytail"}, ["ponytail", "pony tail"]),
    ("phrase", {"hair_style": "ponytail"}, ["tied back"]),
    ("noun", {"hair_style": "bun"}, ["bun", "top knot", "topknot"]),
    # eyebrows
    ("noun", {"eyebrows": "joined"}, ["unibrow", "monobrow", "uni brow", "mono brow"]),
    ("phrase", {"eyebrows": "joined"},
     ["meet in the middle", "met in the middle", "joined in the middle", "join in the middle",
      "grown together", "that join", "that meet"]),
    # eyes
    ("phrase", {"eyes": "deep-set"}, ["set deep", "set back deep"]),
    # facial hair
    ("phrase", {"facial_hair": "clean-shaven"},
     ["clean shaven", "clean shaved", "clean shave", "cleanshaven", "smooth shaven",
      "freshly shaved", "beardless"]),
    ("noun", {"facial_hair": "stubble"},
     ["stubble", "five o'clock shadow", "5 o'clock shadow", "designer stubble"]),
    ("phrase", {"facial_hair": "stubble"}, ["unshaven", "unshaved"]),
    ("noun", {"facial_hair": "goatee"}, ["goatee", "chin beard", "french beard", "french cut"]),
    ("noun", {"facial_hair": "moustache"},
     ["moustache", "mustache", "moustaches", "mustaches", "moustach", "mustach", "tache"]),
    # ears
    ("phrase", {"ears": "protruding"},
     ["stick out", "sticking out", "stuck out", "sticks out", "stand out"]),
    # glasses
    ("noun", {"glasses": "glasses"},
     ["glasses", "spectacles", "specs", "eyeglasses", "eye glasses", "reading glasses"]),
    ("noun", {"glasses": "sunglasses"}, ["sunglasses", "sun glasses", "dark glasses", "shades"]),
    # wrinkles
    ("noun", {"wrinkles": "deep wrinkles"},
     ["deep wrinkles", "heavy wrinkles", "many wrinkles", "lots of wrinkles", "deep lines",
      "heavily wrinkled", "very wrinkled", "deeply lined", "deep creases", "wrinkles: deep",
      "wrinkles: heavy", "wrinkles: many", "wrinkles were deep", "wrinkles are deep"]),
    ("noun", {"wrinkles": "light wrinkles"},
     ["wrinkles", "wrinkle", "wrinkled", "wrinkly", "light wrinkles", "fine lines",
      "some wrinkles", "few wrinkles", "slightly wrinkled", "crow's feet"]),
]

# Words that decide the gender. Nouns are trusted over pronouns, because a witness
# may also use "he" or "she" for somebody else in the story.
GENDER_NOUNS = {
    "male": {"man", "male", "guy", "boy", "gentleman", "gent", "fellow", "bloke", "lad",
             "chap", "dude"},
    "female": {"woman", "female", "lady", "girl"},
}
GENDER_PRONOUNS = {
    "male": {"he", "him", "his", "himself"},
    "female": {"she", "her", "hers", "herself"},
}

# --------------------------------------------------------------------------
# Scars and marks
# --------------------------------------------------------------------------
MARK_WORDS: dict[str, list[str]] = {
    "scar": ["scar", "scars", "cut mark", "slash mark"],
    "mole": ["mole", "moles", "beauty spot", "beauty mark"],
    "birthmark": ["birthmark", "birth mark", "birthmarks"],
    "freckles": ["freckles", "freckle", "freckled"],
}

# --------------------------------------------------------------------------
# Words that say nothing a sketch can use. They trigger a follow-up question.
# --------------------------------------------------------------------------
VAGUE_WORDS = [
    "normal", "average", "ordinary", "regular", "typical", "common", "usual", "standard",
    "nice", "good", "bad", "strange", "weird", "odd", "unusual", "funny", "different", "okay",
    "fine looking", "medium sized", "normal sized", "average sized", "moderate", "distinctive",
    "noticeable",
]

# Adjectives that do describe a feature but have no value in the schema. The user
# is told, instead of the word being silently dropped.
UNSUPPORTED_WORDS: dict[str, list[str]] = {
    "nose": ["straight", "crooked", "broken", "bent", "upturned", "turned up"],
    "eyes": ["black", "brown", "dark", "dark brown", "light brown", "blue", "green", "hazel",
             "grey", "gray", "amber", "round", "almond", "slanted", "close together",
             "far apart", "wide apart"],
    "eyebrows": ["black", "brown", "dark", "grey", "gray", "white"],
    "beard": ["black", "brown", "dark", "grey", "gray", "white", "red", "ginger", "hennaed"],
    "face": ["broad", "wide", "small", "big", "large"],
    "hair": ["thick", "oily", "greasy", "braided", "dreadlocks"],
}

# Things a witness mentions that the attribute schema does not cover.
OUTSIDE_SCHEMA_NOUNS = [
    "complexion", "skin", "skin tone", "chin", "cheek", "cheeks", "cheekbone", "cheekbones",
    "forehead", "teeth", "tooth", "neck", "dimple", "dimples", "tattoo", "earring", "earrings",
    "cap", "hat", "turban", "hijab", "headscarf", "scarf", "hood", "hoodie", "mask", "dreadlocks",
    "braids", "sideburns", "acne", "pimples",
]

# Common expressions that contain a face word but describe something else.
NOT_FACIAL = [
    "heavy set", "thick set", "medium build", "average build", "medium height", "average height",
    "broad shouldered", "well built", "child like", "childlike", "dark skinned", "fair skinned",
    "light skinned", "long sleeved", "short sleeved", "good looking",
]

# Words that only strengthen or soften what follows.
NEUTRAL_WORDS = [
    "very", "quite", "really", "so", "too", "rather", "fairly", "pretty", "slightly", "somewhat",
    "extremely", "almost", "nearly", "bit", "little bit", "kind of", "sort of", "a lot",
    "mostly", "mainly", "also", "always", "both", "just", "neatly", "naturally", "more", "less",
    "dyed", "coloured", "colored", "kept", "worn", "turning", "going", "turned", "gone",
    "styled", "combed", "coloring", "colouring", "shaped", "looking", "which", "that", "who",
    "set", "size", "type", "shape", "colour", "color", "length", "style", "texture",
]

# "I couldn't see ..." and "I don't remember ..." mean the witness does not know. That is
# not the same as "no hair", so whatever follows is left for the missing-details list.
UNKNOWN_WORDS = {"remember", "recall", "know", "tell", "sure", "idea", "clue", "certain",
                 "describe", "say"}
UNKNOWN_AFTER_COULD = {"see", "make", "notice", "get"}

# --------------------------------------------------------------------------
# Comparatives, used when reading a refinement such as "make the nose thinner"
# --------------------------------------------------------------------------
COMPARATIVES: dict[str, str] = {
    "thinner": "thin", "narrower": "narrow", "slimmer": "slim", "sharper": "sharp",
    "wider": "wide", "broader": "broad", "bigger": "big", "larger": "large", "fatter": "fat",
    "smaller": "small", "tinier": "tiny", "longer": "long", "shorter": "short",
    "fuller": "full", "thicker": "thick", "bushier": "bushy", "heavier": "heavy",
    "denser": "dense", "flatter": "flat", "curlier": "curly", "wavier": "wavy",
    "straighter": "straight", "darker": "dark", "lighter": "light", "rounder": "round",
    "squarer": "square", "messier": "messy", "spikier": "spiky", "deeper": "deep",
    "droopier": "droopy", "pointier": "pointy", "neater": "neat", "leaner": "lean",
    "chubbier": "chubby", "plumper": "plump", "greyer": "grey", "grayer": "gray",
}
