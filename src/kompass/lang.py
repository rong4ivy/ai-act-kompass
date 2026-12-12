"""Tiny function-word language detector for DE vs EN questions (German-first on ties)."""

import re
from typing import Literal

DE = {"der", "die", "das", "und", "ist", "nicht", "ein", "eine", "für", "wann", "welche", "was",
      "wie", "muss", "müssen", "gilt", "ich", "wir", "mein", "unser", "darf", "bei", "mit", "von",
      "zu", "auf", "im", "den", "dem", "des", "sind", "wer", "kann", "oder", "als"}
EN = {"the", "is", "and", "of", "what", "when", "which", "does", "do", "how", "must", "my", "our",
      "we", "i", "a", "an", "to", "for", "with", "are", "who", "can", "or", "apply", "if", "it"}


def detect_lang(text: str) -> Literal["de", "en"]:
    words = re.findall(r"[a-zäöüß]+", text.lower())
    de = sum(w in DE for w in words) + sum(c in "äöüß" for c in text.lower())
    en = sum(w in EN for w in words)
    return "en" if en > de else "de"
