"""Definition lookup: for clear definition questions, find the Art. 3 definition of the term asked
about. Terms come from the quoted start of each Art. 3 point (‘provider’ / „Anbieter“, with
alternatives such as ‘SME’); question and term are compared as Snowball-stemmed token sequences,
so inflected and plural forms match. A question that only mentions a term while asking about
something else (obligations, dates) gets no definition.
"""

import re

import Stemmer

STEMMERS = {"en": Stemmer.Stemmer("english"), "de": Stemmer.Stemmer("german")}
MAX_DEFINITIONS = 2

DEFINITION_QUESTION = re.compile(
    r"\b(was (ist|sind|bedeutet|bedeuten|heißt|versteht man unter)"
    r"|wer (ist|sind|gilt als|gelten als)|definition|begriff"
    r"|what (is|are)|what does .{1,80} mean|who (is|are|counts? as)|define|meaning of)\b",
    re.IGNORECASE)
_QUOTED = r"[‘„\"']([^’“\"']+)[’“\"']"
_TERMS = re.compile(rf"^\s*{_QUOTED}((?:\s*(?:,|or|oder)\s*{_QUOTED})*)")

Terms = dict[str, list[tuple[tuple[str, ...], str]]]


def _stems(text: str, lang: str) -> tuple[str, ...]:
    return tuple(STEMMERS[lang].stemWords(re.findall(r"[a-zäöüß0-9]+", text.lower())))


def is_definition_question(question: str) -> bool:
    return bool(DEFINITION_QUESTION.search(question))


def build_terms(corpus) -> Terms:
    """lang -> [(stemmed term tokens, unit id)] for every defined term in Art. 3."""
    out: Terms = {"en": [], "de": []}
    for uid in corpus.ids:
        if not uid.startswith("art-3-pt-"):
            continue
        for lang in out:
            m = _TERMS.match(corpus.get(uid, lang).text)
            if not m:
                continue
            names = [m.group(1)] + re.findall(_QUOTED, m.group(2) or "")
            for name in names:
                toks = _stems(name, lang)
                if toks:
                    out[lang].append((toks, uid))
    return out


def lookup(question: str, terms: Terms) -> list[str]:
    """Definition units for the terms a definition question asks about; longest match first."""
    if not is_definition_question(question):
        return []
    found: list[tuple[int, str, str, int, int]] = []  # (length, uid, lang, start, end)
    for lang, entries in terms.items():
        q = _stems(question, lang)
        for toks, uid in entries:
            n = len(toks)
            for start in range(len(q) - n + 1):
                if q[start:start + n] == toks:
                    found.append((n, uid, lang, start, start + n))
                    break
    found.sort(key=lambda f: -f[0])
    taken: list[tuple[str, int, int]] = []
    out: list[str] = []
    for _n, uid, lang, start, end in found:
        if any(lg == lang and start < e and s < end for lg, s, e in taken) or uid in out:
            continue
        taken.append((lang, start, end))
        out.append(uid)
    return out[:MAX_DEFINITIONS]
