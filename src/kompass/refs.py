"""Extract internal cross-references ("Article 6(2)", "Anhang III Nummer 4") as unit IDs.

References to other acts ("Article 35 of Regulation (EU) 2016/679", "Artikel 4 der Richtlinie …")
are ignored. Candidates may be more specific than what exists; `Corpus.resolve` trims them.
"""

import re
from collections.abc import Callable

PT = r"\(([a-z]{1,2})\)"
SUBPAR = r"(?:\s*,\s*(?:first|second|third|fourth|fifth|sixth)\s+subparagraph)?"
NUM = r"(\d+(?:\.\d+)*)"

EXTERNAL = {
    "en": re.compile(
        r"^\s*,?\s*(?:(?:of|to|in)\s+(?:the\s+)?(?:Regulation|Directive|Decision|Treaty|Charter)\b"
        r"|(?:TFEU|TEU)\b)"),
    "de": re.compile(
        r"^\s*,?\s*(?:(?:der|des|zur|zum)\s+(?:Verordnung|Richtlinie|Beschluss|Beschlusses|"
        r"Vertrags|Vertrag|Charta)\b|(?:AEUV|EUV)\b)"),
}


def _art(n, par=None, pt=None) -> str:
    return "-".join(x for x in (f"art-{n}", par, pt) if x)


def _anx(roman, sec=None, num=None, pt=None) -> str:
    return "-".join(x.lower() for x in (f"annex-{roman}", sec, num, pt) if x)


Rule = tuple[re.Pattern, Callable[[re.Match], list[str]]]

ABSOLUTE: dict[str, list[Rule]] = {
    "en": [
        (re.compile(rf"\bpoints?\s+{PT}\s+of\s+Article\s+(\d+)(?:\((\d+)\))?"),
         lambda m: [_art(m[2], m[3], m[1])]),
        (re.compile(r"\bparagraphs?\s+(\d+)\s+of\s+Article\s+(\d+)"),
         lambda m: [_art(m[2], m[1])]),
        (re.compile(rf"\bpoints?\s+{NUM}(?:{PT})?\s+of\s+Annex\s+([IVX]+)"),
         lambda m: [_anx(m[3], None, m[1], m[2])]),
        (re.compile(rf"\bArticles?\s+(\d+)(?:\s?\((\d+)\))?{SUBPAR}(?:\s*,\s*points?\s+{PT})?"
                    r"(?:\s+(?:to|and|or)\s+(\d+))?"),
         lambda m: [_art(m[1], m[2], m[3])] + ([_art(m[4])] if m[4] else [])),
        (re.compile(rf"\bAnnex(?:es)?\s+([IVX]+)\b(?:,?\s*Section\s+([A-Z])\b)?"
                    rf"(?:,?\s*points?\s+{NUM}(?:{PT})?)?"),
         lambda m: [_anx(m[1], m[2], m[3], m[4])]),
    ],
    "de": [
        (re.compile(r"\bArtikel[sn]?\s+(\d+)(?:\s+Abs(?:atz|ätze|ätzen)\s+(\d+))?"
                    r"(?:\s+Unterabsatz\s+\d+)?(?:\s+Buchstaben?\s+([a-z]{1,2})\b)?"
                    r"(?:\s+(?:bis|und|oder)\s+(\d+))?"),
         # "Artikel 5 Absätze 2 bis 7": the range is over paragraphs, not articles
         lambda m: [_art(m[1], m[2], m[3])]
         + ([_art(m[1], m[4]) if m[2] else _art(m[4])] if m[4] else [])),
        (re.compile(rf"\bAnh(?:ang|änge|anges|angs)\s+([IVX]+)\b(?:\s+Abschnitt\s+([A-Z])\b)?"
                    rf"(?:\s+Nummer\s+{NUM})?(?:\s+Buchstabe\s+([a-z]{{1,2}}))?"),
         lambda m: [_anx(m[1], m[2], m[3], m[4])]),
    ],
}

RELATIVE = {
    "en": re.compile(rf"\bparagraphs?\s+(\d+)(?:\s*,\s*points?\s+{PT})?"
                     r"(?:\s+(?:to|and|or)\s+(\d+))?"),
    "de": re.compile(r"\bAbs(?:atz|ätze|ätzen|atzes)\s+(\d+)(?:\s+Buchstaben?\s+([a-z]{1,2})\b)?"
                     r"(?:\s+(?:bis|und|oder)\s+(\d+))?"),
}


def extract_refs(text: str, lang: str, article: int | str | None) -> list[str]:
    """Return candidate unit IDs referenced in `text`, in order of appearance, de-duplicated.

    `article` is the number of the article containing `text`, used for relative references
    ("paragraph 1" -> art-<article>-1); without it, relative references are ignored.
    """
    work = text.replace("\xa0", " ")
    found: list[tuple[int, list[str]]] = []

    def blank(m: re.Match) -> None:
        nonlocal work
        work = work[: m.start()] + " " * (m.end() - m.start()) + work[m.end():]

    for pattern, to_ids in ABSOLUTE[lang]:
        for m in list(pattern.finditer(work)):
            if not EXTERNAL[lang].match(work[m.end(): m.end() + 60]):
                found.append((m.start(), to_ids(m)))
            blank(m)
    if article is not None:
        for m in RELATIVE[lang].finditer(work):
            ids = [_art(article, m[1], m[2])] + ([_art(article, m[3])] if m[3] else [])
            found.append((m.start(), ids))

    out: list[str] = []
    for _, ids in sorted(found, key=lambda x: x[0]):
        out.extend(i for i in ids if i not in out)
    return out
