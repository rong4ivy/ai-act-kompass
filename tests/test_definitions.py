"""Definition lookup: only for definition questions, stemmed DE/EN term match, longest wins."""

from pathlib import Path

import pytest

from kompass.definitions import build_terms, is_definition_question, lookup

ROOT = Path(__file__).resolve().parents[1]
BUILT = (ROOT / "data/corpus/units.en.jsonl").exists()


def _corpus():
    from kompass.corpus import Corpus
    from kompass.models import Unit

    texts = {
        "art-3-pt-3": ("‘provider’ means a natural or legal person that develops an AI system",
                       "„Anbieter“ eine natürliche oder juristische Person, die ein KI-System entwickelt"),
        "art-3-pt-68": ("‘downstream provider’ means a provider of an AI system that integrates a model",
                        "„nachgelagerter Anbieter“ einen Anbieter eines KI-Systems, der ein Modell integriert"),
        "art-3-pt-14a": ("‘micro, small and medium-sized enterprise’ or ‘SME’ means an enterprise",
                         "„Kleinst-, kleines oder mittleres Unternehmen“ oder „KMU“ ein Unternehmen"),
        "art-3-pt-63": ("‘general-purpose AI model’ means an AI model that displays generality",
                        "„KI-Modell mit allgemeinem Verwendungszweck“ ein KI-Modell mit Allgemeinheit"),
    }

    def units(lg):
        out = [Unit(id="art-3", lang=lg, kind="article", label="Article 3", text="")]
        for uid, (en, de) in texts.items():
            out.append(Unit(id=uid, lang=lg, kind="point", label="(x)", parent_id="art-3",
                            text=en if lg == "en" else de))
        return out
    return Corpus.from_units({"en": units("en"), "de": units("de")})


@pytest.mark.parametrize("q,yes", [
    ("Wer gilt als Anbieter?", True), ("Was ist ein KMU?", True),
    ("Was versteht man unter einem Anbieter?", True), ("What is an SME?", True),
    ("Who counts as a provider?", True), ("Define provider.", True),
    ("What does downstream provider mean?", True),
    ("Welche Pflichten hat ein Anbieter?", False), ("What must a provider do?", False),
    ("Ab wann gilt die Verordnung?", False),
])
def test_definition_question_trigger(q, yes):
    assert is_definition_question(q) is yes


@pytest.mark.parametrize("q,expected", [
    ("Wer gilt als Anbieter?", ["art-3-pt-3"]),
    ("Who counts as a provider?", ["art-3-pt-3"]),
    ("What is an SME?", ["art-3-pt-14a"]),
    ("Was sind KI-Modelle mit allgemeinem Verwendungszweck?", ["art-3-pt-63"]),  # plural
    ("Wer ist ein nachgelagerter Anbieter?", ["art-3-pt-68"]),  # longest match wins
    ("Welche Pflichten hat ein Anbieter?", []),  # mentions the term, asks about obligations
    ("Was ist ein Quantencomputer?", []),
])
def test_lookup(q, expected):
    assert lookup(q, build_terms(_corpus())) == expected


@pytest.mark.skipif(not BUILT, reason="corpus not built")
def test_real_corpus_terms():
    from kompass.corpus import Corpus

    terms = build_terms(Corpus.load(ROOT / "data/corpus"))
    assert lookup("Wer gilt als Einführer?", terms) == ["art-3-pt-6"]
    assert lookup("What are biometric data?", terms) == ["art-3-pt-34"]
    assert lookup("Was ist ein KI-System?", terms) == ["art-3-pt-1"]


def test_retriever_adds_definition_only_for_definition_questions():
    from kompass.retrieve import Retriever
    from tests.test_retrieve import FixedBM25, FixedDense

    c = _corpus()
    r = Retriever(c, {"en": FixedBM25(["art-3-pt-68"]), "de": FixedBM25([])}, FixedDense([]))
    hits = {h.id: h.via for h in r.search("Who counts as a provider?", "en", k=1)}
    assert hits.get("art-3-pt-3") == "definition"
    hits = {h.id: h.via for h in r.search("What must a provider do?", "en", k=1)}
    assert "definition" not in hits.values()
