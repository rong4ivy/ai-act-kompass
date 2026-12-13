"""Human-readable citation labels in German and English legal style, and EUR-Lex links.

    art-50-4        -> "Art. 50 Abs. 4"            / "Art. 50(4)"
    art-6-1-a       -> "Art. 6 Abs. 1 lit. a"      / "Art. 6(1)(a)"
    annex-iii-4-a   -> "Anhang III Nr. 4 lit. a"   / "Annex III, point 4(a)"
    recital-27      -> "ErwG 27"                   / "Recital 27"
"""

import re
from typing import Literal

Lang = Literal["de", "en"]
ORDINAL = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth"}
ROMAN = re.compile(r"^[ivxl]+$")
LETTER = re.compile(r"^[a-z]{1,2}$")
NUMBER = re.compile(r"^\d+(?:\.\d+)*$")


def _sub(seg: str, lang: Lang) -> str:
    n = int(seg[3:])
    return f" UAbs. {n}" if lang == "de" else f", {ORDINAL.get(n, f'{n}th')} subparagraph,"


def _points(segs: list[str], lang: Lang, prev_letter: bool = False) -> str:
    """Letter points and roman sub-points: DE " lit. a Ziff. iii", EN "(a)(iii)"."""
    out = ""
    for seg in segs:
        if seg.startswith("sub") and seg[3:].isdigit():
            out += _sub(seg, lang)
            prev_letter = False
        elif prev_letter and ROMAN.match(seg):
            out += f" Ziff. {seg}" if lang == "de" else f"({seg})"
        else:
            out += f" lit. {seg}" if lang == "de" else f"({seg})"
            prev_letter = bool(LETTER.match(seg))
    if lang == "en":
        out = out.replace(",(", ", (")
    return out


def _article(n: str, segs: list[str], lang: Lang) -> str:
    head = f"Art. {n}"
    if not segs:
        return head
    if segs[0] == "pt":  # points directly under an article (Art. 3 definitions, Art. 113)
        first, rest = segs[1], segs[2:]
        if NUMBER.match(first):
            head += f" Nr. {first}" if lang == "de" else f"({first})"
            return head + _points(rest, lang)
        return head + _points([first, *rest], lang)
    head += f" Abs. {segs[0]}" if lang == "de" else f"({segs[0]})"
    return head + _points(segs[1:], lang)


def _annex(roman: str, segs: list[str], lang: Lang) -> str:
    out = f"{'Anhang' if lang == 'de' else 'Annex'} {roman.upper()}"
    if len(segs) >= 2 and LETTER.match(segs[0]) and NUMBER.match(segs[1]):  # section
        out += f" Abschnitt {segs[0].upper()}" if lang == "de" else f", Section {segs[0].upper()}"
        segs = segs[1:]
    if segs and NUMBER.match(segs[0]):
        out += f" Nr. {segs[0]}" if lang == "de" else f", point {segs[0]}"
        return out + _points(segs[1:], lang)
    if segs and lang == "en" and not segs[0].startswith("sub"):
        out += ", point "
        return out + _points(segs, lang).lstrip()
    return out + _points(segs, lang)


def display_label(uid: str, lang: Lang) -> str:
    kind, rest = uid.split("-", 1)
    segs = rest.split("-")
    if kind == "recital":
        return f"ErwG {segs[0]}" if lang == "de" else f"Recital {segs[0]}"
    if kind == "art":
        return _article(segs[0], segs[1:], lang)
    if kind == "annex":
        return _annex(segs[0], segs[1:], lang)
    raise ValueError(f"unknown unit id {uid!r}")


CONSOLIDATED_CELEX = "02024R1689-20260727"  # the served version (Digital Omnibus included)


def eurlex_url(uid: str, lang: Lang) -> str:
    kind, rest = uid.split("-", 1)
    top = rest.split("-")[0]
    anchor = {"art": f"art_{top}", "annex": f"anx_{top.upper()}", "recital": f"rct_{top}"}[kind]
    celex = "32024R1689" if kind == "recital" else CONSOLIDATED_CELEX
    return (f"https://eur-lex.europa.eu/legal-content/{lang.upper()}/TXT/"
            f"?uri=CELEX:{celex}#{anchor}")
