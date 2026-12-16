import pytest

from kompass.retrieve import Retriever, rrf


class FixedBM25:
    def __init__(self, ids):
        self.ids = ids

    def search(self, query, k):
        return [(i, 1.0 / (n + 1)) for n, i in enumerate(self.ids[:k])]


class FixedDense:
    def __init__(self, keys):
        self.keys = keys

    def search(self, query, k):
        return [(i, lang, 0.9) for i, lang in self.keys[:k]]


class ReverseReranker:
    """Scores later passages higher, so a reranked order is visibly different."""

    def __init__(self):
        self.calls = []

    def score(self, query, passages):
        self.calls.append(passages)
        return [float(n) for n in range(len(passages))]


def test_rrf_order_and_score():
    out = rrf([["a", "b"], ["b", "c"]])
    assert out[0][0] == "b"
    assert out[0][1] == pytest.approx(1 / 61 + 1 / 62)
    assert [i for i, _ in out] == ["b", "a", "c"]


def make(corpus, reranker=None):
    bm25 = {"en": FixedBM25(["art-50-4", "art-6-1"]), "de": FixedBM25(["art-6-1", "art-4"])}
    dense = FixedDense([("art-6-2", "de"), ("art-6-2", "en"), ("art-50-4", "de")])
    return Retriever(corpus, bm25, dense, reranker)


def test_rrf_order_without_reranker(fixture_corpus):
    hits = make(fixture_corpus).search("q", "en", k=3)
    search_ids = [h.id for h in hits if h.via == "search"]
    # art-6-1: ranks 2 (en) + 1 (de); art-50-4: 1 (en) + 2 (dense, after collapsing langs)
    assert search_ids[:2] == ["art-6-1", "art-50-4"] or search_ids[:2] == ["art-50-4", "art-6-1"]
    assert len(search_ids) == 3


def test_reranker_reorders_in_user_language(fixture_corpus):
    plain = [h.id for h in make(fixture_corpus).search("q", "de", k=30) if h.via == "search"]
    rr = ReverseReranker()
    hits = make(fixture_corpus, rr).search("frage", "de", k=2)
    assert rr.calls[0] == [fixture_corpus.index_text(i, "de") for i in plain]
    assert [h.id for h in hits if h.via == "search"] == plain[::-1][:2]


def test_ref_expansion(fixture_corpus):
    hits = make(fixture_corpus).search("q", "en", k=4)
    by_id = {h.id: h for h in hits}
    assert by_id["annex-iii"].via == "ref"  # art-6-2 refers to Annex III
    assert len([h for h in hits if h.via == "ref"]) <= 6
    assert len({h.id for h in hits}) == len(hits)


def test_all_ids_exist(fixture_corpus):
    for h in make(fixture_corpus).search("q", "en", k=8):
        assert fixture_corpus.exists(h.id)


def test_sibling_expansion_adds_rest_of_article(fixture_corpus):
    # art-50-4 is a top search hit; the model should also see art-50-1 (chatbots)
    hits = make(fixture_corpus).search("q", "en", k=3)
    by_id = {h.id: h for h in hits}
    assert by_id["art-50-1"].via == "sibling"
    siblings = [h.id for h in hits if h.via == "sibling"]
    assert len(siblings) <= 6
    assert all(fixture_corpus.get(s, "en").parent_id is not None for s in siblings)
    assert len({h.id for h in hits}) == len(hits)


def _dates_corpus():
    from kompass.corpus import Corpus
    from kompass.models import Unit

    def units(lg):
        return [Unit(id="art-6-2", lang=lg, kind="paragraph", label="2.", text="high-risk"),
                Unit(id="art-111", lang=lg, kind="article", label="Article 111", text=""),
                Unit(id="art-111-4", lang=lg, kind="paragraph", label="4.", parent_id="art-111",
                     text="by 2 Dec 2026"),
                Unit(id="art-113", lang=lg, kind="article", label="Article 113", text="apply"),
                Unit(id="art-113-pt-c", lang=lg, kind="point", label="(c)", parent_id="art-113",
                     text="Chapter III shall apply from:"),
                Unit(id="art-113-pt-c-i", lang=lg, kind="point", label="(i)",
                     parent_id="art-113-pt-c", text="2 December 2027 as regards Annex III")]
    return Corpus.from_units({"en": units("en"), "de": units("de")})


@pytest.mark.parametrize("q,lang", [
    ("Ab wann gelten die Pflichten für Hochrisiko-KI-Systeme?", "de"),
    ("Bis wann muss ich das umsetzen?", "de"),
    ("Welche Fristen gelten?", "de"),
    ("From when do the high-risk obligations apply?", "en"),
    ("What is the deadline for marking?", "en"),
])
def test_date_questions_get_the_application_provisions(q, lang):
    c = _dates_corpus()
    r = Retriever(c, {"en": FixedBM25(["art-6-2"]), "de": FixedBM25(["art-6-2"])},
                  FixedDense([("art-6-2", "en")]))
    hits = {h.id: h.via for h in r.search(q, lang, k=8)}
    assert hits["art-113-pt-c-i"] == "rule" and hits["art-111-4"] == "rule"


def test_other_questions_get_no_date_provisions():
    c = _dates_corpus()
    r = Retriever(c, {"en": FixedBM25(["art-6-2"]), "de": FixedBM25(["art-6-2"])},
                  FixedDense([("art-6-2", "en")]))
    assert "art-113" not in {h.id for h in r.search("Is a chatbot high-risk?", "en", k=8)}


@pytest.mark.parametrize("q,hit", [
    ("Ab welchem Datum gilt Art. 50?", True),
    ("Wann tritt die Verordnung in Kraft?", True),
    ("Seit wann ist die KI-Verordnung in Kraft?", True),
    ("By when must providers comply?", True),
    ("When does it take effect?", True),
    ("Is it already in force?", True),
    ("Gilt die Pflicht schon jetzt?", True),
    ("Is a chatbot high-risk?", False),
    ("Was ist ein KI-System?", False),
    ("How do providers ensure effective human oversight?", False),  # "effective" is not a date
])
def test_date_query_covers_common_phrasings(q, hit):
    from kompass.retrieve import DATE_QUERY

    assert bool(DATE_QUERY.search(q)) is hit


def _art5_corpus():
    from kompass.corpus import Corpus
    from kompass.models import Unit

    def units(lg):
        return [Unit(id="art-4", lang=lg, kind="article", label="Article 4", text="literacy"),
                Unit(id="art-5", lang=lg, kind="article", label="Article 5", text=""),
                Unit(id="art-5-1", lang=lg, kind="paragraph", label="1.", parent_id="art-5",
                     text="The following practices shall be prohibited:"),
                Unit(id="art-5-1-f", lang=lg, kind="point", label="(f)", parent_id="art-5-1",
                     text="emotion recognition in the workplace")]
    return Corpus.from_units({"en": units("en"), "de": units("de")})


@pytest.mark.parametrize("q,lang", [("Was verlangt Art. 5 Abs. 1 lit. f?", "de"),
                                    ("Was verlangt Artikel 5 Absatz 1 Buchstabe f?", "de"),
                                    ("What does Article 5(1)(f) prohibit?", "en")])
def test_explicit_reference_is_retrieved(q, lang):
    c = _art5_corpus()
    r = Retriever(c, {"en": FixedBM25(["art-4"]), "de": FixedBM25(["art-4"])},
                  FixedDense([("art-4", "en")]))
    hits = {h.id: h.via for h in r.search(q, lang, k=8)}
    assert hits.get("art-5-1-f") == "explicit", hits


def test_dense_candidates_are_unique_units():
    from kompass.retrieve import CANDIDATES

    c = _art5_corpus()
    seen = {}

    class Recording(FixedDense):
        def search(self, query, k):
            seen["k"] = k
            return super().search(query, k)

    keys = [(uid, lg) for uid in ("art-4", "art-5-1", "art-5-1-f") for lg in ("en", "de")]
    r = Retriever(c, {"en": FixedBM25([]), "de": FixedBM25([])}, Recording(keys))
    r.search("x", "en", k=8)
    assert seen["k"] >= 2 * CANDIDATES


def test_explicit_reference_does_not_add_its_ancestors():
    from kompass.retrieve import explicit_refs

    assert explicit_refs("Was verlangt Art. 5 Abs. 1 lit. f?", _art5_corpus()) == ["art-5-1-f"]


def test_recital_weight_demotes_recitals():
    from kompass.retrieve import rrf

    rankings = [["recital-12", "art-3-pt-1"], ["recital-12", "art-3-pt-1"]]
    assert rrf(rankings)[0][0] == "recital-12"
    w = rrf(rankings, weight=lambda uid: 0.5 if uid.startswith("recital-") else 1.0)
    assert w[0][0] == "art-3-pt-1"


def test_routing_own_uses_question_language_bm25_only():
    from kompass.retrieve import RetrievalConfig

    class Exploding(FixedBM25):
        def search(self, query, k):
            raise AssertionError("EN index must not be used for a DE question")

    r = Retriever(_art5_corpus(), {"en": Exploding([]), "de": FixedBM25(["art-4"])},
                  FixedDense([("art-4", "de")]), config=RetrievalConfig(routing="own"))
    assert [h.id for h in r.search("Literacy", "de", k=1)] == ["art-4"]


def test_expansions_can_be_switched_off():
    from kompass.retrieve import RetrievalConfig

    r = Retriever(_art5_corpus(), {"en": FixedBM25(["art-5-1-f"]), "de": FixedBM25([])},
                  FixedDense([]), config=RetrievalConfig(expansions=frozenset()))
    hits = r.search("Ab wann gilt Art. 4?", "en", k=8)
    assert hits and all(h.via == "search" for h in hits)


def test_budget_keeps_order_and_cuts_at_chars():
    from kompass.models import Hit
    from kompass.retrieve import budget

    c = _art5_corpus()
    hits = [Hit(id=u, score=0.0, via=v) for u, v in
            [("art-5-1-f", "search"), ("art-4", "search"), ("art-5-1", "sibling")]]
    sizes = [len(c.index_text(h.id, "en")) for h in hits]
    kept = budget(hits, c, "en", sizes[0] + sizes[1])
    assert [h.id for h in kept] == ["art-5-1-f", "art-4"]
    assert [h.id for h in budget(hits, c, "en", 1)] == ["art-5-1-f"]  # never empty
